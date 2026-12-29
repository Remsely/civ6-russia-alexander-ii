"""Build portable drawings from reference plates and two verified Blender captures."""
import argparse
import base64
import hashlib
import io
import json
import re
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

import cv2
import numpy as np
from PIL import Image, ImageDraw

from comparison_sheets import REF, font, registered
import portrait_feature_plates


HERE = Path(__file__).resolve().parent
HEADS = {"front": ("Анфас", "front"), "three-quarter": ("Три четверти справа", "three-quarter"),
         "three-quarter-left": ("Три четверти слева", None), "right": ("Правый профиль", "profile-nose-right"),
         "left": ("Левый профиль", "profile-nose-left"), "back": ("Затылок", "back"),
         "above": ("Сверху", None), "below": ("Снизу", None)}
FIGURE = {"front": "Анфас", "right": "Правый профиль", "left": "Левый профиль", "back": "Со спины"}
EYE_WINDOWS = {"front": [137, 210, 241, 100], "three-quarter": [183, 207, 237, 106],
               "right": [296, 202, 136, 111], "left": [70, 207, 133, 106]}
EYE_OFFSETS = {"front": [0, 0], "three-quarter": [4, 0], "right": [2, 8], "left": [14, 8]}
COLORS = {"ref": "#a34516", "before": "#476d93", "after": "#006b8c"}
FACE_AREAS = {
    "front": {"nose": [(202,271,303,366)], "lips": [(210,387,298,430)],
              "ear": [(74,264,134,380),(376,264,436,380)]},
    "three-quarter": {"nose": [(301,268,408,369)], "lips": [(311,383,405,433)],
                      "ear": [(79,251,171,378)]},
    "right": {"nose": [(368,263,462,375)], "lips": [(383,383,450,435)], "ear": [(145,257,242,382)]},
    "left": {"nose": [(34,259,137,375)], "lips": [(35,378,126,435)], "ear": [(253,250,351,383)]},
}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def photo(image):
    base = Image.new("RGBA", image.size, "#666666")
    base.alpha_composite(image)
    buffer = io.BytesIO()
    base.convert("RGB").save(buffer, format="JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def strokes(mask, length, closed=False):
    """Vectorize a boundary or a Canny chain in image-space pixels."""
    curves, _ = cv2.findContours(mask.astype('uint8'), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    result = []
    for curve in curves:
        if cv2.arcLength(curve, True) < length:
            continue
        simplified = cv2.approxPolyDP(curve, .8 if closed else .7, True)[:, 0].tolist()
        if len(simplified) < 3:
            continue
        if closed:
            simplified.append(simplified[0])
        result.append(simplified)
    return result


def trace(image, is_ref, head):
    rgba = np.asarray(image).astype(np.int16)
    if is_ref:
        if head:
            fg = rgba[:, :, 0] - rgba[:, :, 2] >= 13
        else:
            background = np.median(rgba[:, :10, :3], axis=1)
            fg = np.max(np.abs(rgba[:, :, :3] - background[:, None, :]), axis=2) > 24
        fg = cv2.morphologyEx(fg.astype('uint8'), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        ctr = max(cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], key=cv2.contourArea)
        fg[:] = 0
        cv2.drawContours(fg, [ctr], -1, 1, cv2.FILLED)
    else:
        fg = (rgba[:, :, 3] >= 128).astype('uint8')
    gray = cv2.cvtColor(rgba[:, :, :3].astype('uint8'), cv2.COLOR_RGB2GRAY)
    gray = cv2.GaussianBlur(gray, (0, 0), 1.35)
    interior = cv2.erode(fg, np.ones((5, 5), np.uint8))
    lines = cv2.Canny(gray, 16, 37, L2gradient=True)
    return {"silhouette": strokes(cv2.medianBlur(fg, 5), 55, True),
            "ink": strokes(lines * interior, 25 if head else 17)}


def normalize(paths):
    if paths and isinstance(paths[0][0], (float, int)):
        return [paths]
    return paths


def face_lines(image, side):
    """Pick the visible tonal boundaries inside the named feature windows."""
    gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGBA2GRAY)
    gray = cv2.GaussianBlur(gray, (0, 0), 1.55)
    edge = cv2.Canny(gray, 9, 23, L2gradient=True)
    result = {}
    for name, areas in FACE_AREAS.get(side, {}).items():
        lines = []
        for x, y, right, bottom in areas:
            for line in strokes(edge[y:bottom, x:right], 18):
                lines.append([[px+x, py+y] for px, py in line])
        result[name] = lines
    return result


def label_mask(path):
    pixels = np.asarray(Image.open(path).convert("RGB"), dtype=np.int16)
    result = {}
    for i, name in enumerate(("scalp", "chops", "moustache")):
        mask = pixels[:, :, i] - np.max(np.delete(pixels, i, axis=2), axis=2) > 45
        result[name] = strokes(cv2.medianBlur(mask.astype('uint8'), 5), 34, True)
    return result


def centreline(paths):
    """Middle of the visible upper and lower envelopes in each occupied column."""
    stations = {}
    for path in paths:
        for (x1, y1), (x2, y2) in zip(path, path[1:]):
            if x1 == x2:
                stations.setdefault(round(x1), []).extend([y1, y2])
                continue
            for x in range(int(np.ceil(min(x1,x2))), int(np.floor(max(x1,x2)))+1):
                stations.setdefault(x, []).append(y1 + (y2-y1) * (x-x1)/(x2-x1))
    return {k: .5*(min(ys)+max(ys)) for k,ys in stations.items()}


def orbital_errors(atlas):
    metrics = {}
    for side in EYE_WINDOWS:
        record = atlas["views"]["head-"+side]
        dx,dy = record["offset"]
        metrics[side] = {}
        for part in ("brow","aperture"):
            curves = {case: centreline(record[case]["paths"][part]) for case in ("ref","before","after")}
            xs = [x for x in curves["ref"] if all(x+dx in curves[m] for m in ("before","after"))]
            if not xs:
                raise ValueError(f"No common visible columns for {side} {part}")
            data = {"matched_columns":len(xs),"reference_columns":len(curves["ref"])}
            for m in ("before","after"):
                error = [abs(curves["ref"][x] - (curves[m][x+dx]-dy)) for x in xs]
                data[m] = round(float(np.mean(error)),2)
                record.setdefault("displacements", {}).setdefault(m, {})[part] = {
                    "mean": data[m], "count": len(xs),
                    "points": [[x, round(curves["ref"][x], 2), round(curves[m][x+dx]-dy, 2)]
                               for x in xs if x % 7 == 0]}
            metrics[side][part] = data
    return {"sources":atlas["sources"], "metric":"Mean absolute vertical difference of the midpoint between upper and lower contours over columns shared by all three drawings; fixed local translations; pixel units.","views":metrics}


def source_entry(image, layers):
    return {"photo": photo(image), "paths": {k: normalize(v) for k, v in layers.items() if v}}


def trace_locks(previous, current, lines):
    """Track marked crests between registered renders; drop ambiguous sections."""
    def gray(entry):
        raw = base64.b64decode(entry["photo"].split(",")[1])
        return cv2.imdecode(np.frombuffer(raw,np.uint8), cv2.IMREAD_GRAYSCALE)
    a,b = gray(previous),gray(current)
    traced = []
    for line in lines:
        pts = np.float32(line).reshape(-1,1,2)
        options = {"winSize":(19,19),"maxLevel":2}
        forward,found,ferr = cv2.calcOpticalFlowPyrLK(a,b,pts,None,**options)
        backward,again,_ = cv2.calcOpticalFlowPyrLK(b,a,forward,None,**options)
        valid = (found.ravel()>0)&(again.ravel()>0)&(ferr.ravel()<17)
        valid &= np.linalg.norm((backward-pts)[:,0],axis=1)<1
        valid &= np.linalg.norm((forward-pts)[:,0],axis=1)<15
        traced.extend(portrait_feature_plates.runs([p.round(2).tolist() if ok else None
                      for p,ok in zip(forward[:,0],valid)]))
    return traced


def draw_lines(draw, data, keys, box, pos, scale, color):
    for key in keys:
        for line in data["paths"].get(key, []):
            points = [((x-box[0])*scale+pos[0], (y-box[1])*scale+pos[1]) for x, y in line]
            draw.line(points, fill=color, width=2 if key != "ink" else 1, joint="curve")


def eye_sheet(atlas, out):
    keys = ("brow", "rim", "aperture", "iris", "pupil", "fold", "lower_lid", "tear")
    sheet = Image.new("RGB", (1210, 803), "#f8f6ef")
    pen = ImageDraw.Draw(sheet)
    for ix, title in enumerate(("Референс", "Предыдущая модель", "Текущая модель", "Наложение")):
        pen.text((12 + 300*ix, 6), title, font=font(19), fill="#2a302c")
    for iy, side in enumerate(EYE_WINDOWS):
        view = atlas["views"]["head-"+side]
        box = view["eye"]
        y = 45 + iy*181
        pen.text((12, y), view["title"], font=font(15), fill="#30342e")
        for ix, versions in enumerate((("ref",), ("before",), ("after",), ("ref", "after"))):
            panel = Image.new("RGB", (289, 150), "#fffdf7")
            scale = min(279 / box[2], 144 / box[3])
            for case in versions:
                dx, dy = (0, 0) if case == "ref" else view["offset"]
                draw_lines(ImageDraw.Draw(panel), view[case], keys, (box[0]+dx, box[1]+dy),
                           ((289-box[2]*scale)/2, (150-box[3]*scale)/2), scale, COLORS[case])
            sheet.paste(panel, (12+ix*300, y+23))
    pen.text((12, 776), "Терракота — ориентиры рисунка. Синий — видимая геометрия модели. Сравнение в трёх четвертях приблизительное.",
             font=font(15), fill="#33382e")
    sheet.save(out / "eye-blueprints.png")


def anatomy_sheet(atlas,out):
    groups = (("Надбровная кость и бровь", ("rim","brow")),
              ("Разрез глаз и радужка", ("aperture","iris","pupil")),
              ("Складки век и переход к щеке", ("fold","lower_lid","tear")))
    board = Image.new("RGB",(1134, 860),"#f7f5ee")
    pen = ImageDraw.Draw(board)
    for i,label in enumerate(("Референс", "Модель", "Совмещение")):
        pen.text((12+374*i, 8), label, font=font(21), fill="#273033")
    for side,shift in (("front",0),("right",396)):
        view = atlas["views"]["head-"+side]
        x,y,w,h = view["eye"]
        # Front shows both eyes; the second group isolates the right profile.
        box = (x,y,w,h)
        pen.text((12,42+shift), view["title"],font=font(17),fill="#243b42")
        for idx,(label,keys) in enumerate(groups):
            top = 68+shift+idx*119
            pen.text((12,top),label,font=font(14),fill="#556269")
            for col,versions in enumerate((("ref",),("after",),("ref","after"))):
                panel = Image.new("RGB",(715,180),"#fffdf7")
                scale = min(706/w, 174/h)
                pos = ((715-scale*w)/2, (180-scale*h)/2)
                for case in versions:
                    dx,dy = (0,0) if case=="ref" else view["offset"]
                    if col<2:
                        raw=base64.b64decode(view[case]["photo"].split(",",1)[1])
                        with Image.open(io.BytesIO(raw)) as photo_img:
                            crop=photo_img.crop((x+dx,y+dy,x+w+dx,y+h+dy)).resize((round(w*scale),round(h*scale)),Image.Resampling.LANCZOS)
                        panel.paste(Image.blend(Image.new("RGB",crop.size,"#fffdf7"),crop,.32),(round(pos[0]),round(pos[1])))
                    draw_lines(ImageDraw.Draw(panel),view[case],keys,(x+dx,y+dy),pos,scale,COLORS[case])
                board.paste(panel.resize((358,90),Image.Resampling.LANCZOS),(12+374*col,top+22))
    pen.text((12,838),"Надбровный гребень определён по сечению поверхности. Подложки в профиль смещены на одну фиксированную величину по глазу.",font=font(14),fill="#4f5d60")
    board.save(out/"eye-anatomy.png")


def overview(atlas, out):
    views = [v for n, v in atlas["views"].items() if n.startswith("head-")]
    sheet = Image.new("RGB", (1272, 778), "#f8f6ef")
    pen = ImageDraw.Draw(sheet)
    for i, view in enumerate(views):
        x, y = 9 + i%4 * 316, 13 + i//4 * 366
        pen.text((x, y), view["title"], font=font(17), fill="#292e29")
        panel = Image.new("RGB", (304, 327), "#fffdf7")
        for case in (("ref", "after") if "ref" in view else ("after",)):
            keys = ("silhouette", "locks", "hairline", "brow", "aperture", "iris", "rim",
                    "nose", "ear", "lips", "tear", "lower_lid", "cheek")
            if "ref" not in view:
                keys += ("ink", "scalp", "chops", "moustache")
            else:
                keys += ("moustache", "chops")
            draw_lines(ImageDraw.Draw(panel), view[case], keys, (0, 9), (0, 0), 304/512, COLORS[case])
        sheet.paste(panel, (x, y+27))
    pen.text((11, 745), "Терракота — референс, синий — модель. Вид в три четверти приблизительный. Слева в три четверти, сверху и снизу показан только Blender.",
             font=font(16), fill="#343a32")
    sheet.save(out / "head-blueprints.png")


def figure_sheet(atlas,out):
    n = 5
    sheet = Image.new("RGB",(n*211+8, 520),"#f8f6ef")
    pen = ImageDraw.Draw(sheet)
    for i,(name,view) in enumerate((k,v) for k,v in atlas["views"].items() if v["family"]=="Фигура"):
        x = 6+211*i
        pen.text((x,10),view["title"],font=font(16),fill="#303832")
        panel = Image.new("RGB",(206,438),"#fffdf7")
        scale = 206/view["size"][0]
        for case in (("ref","after") if "ref" in view else ("after",)):
            draw_lines(ImageDraw.Draw(panel),view[case],("silhouette","ink"),(0,0),(0,37),scale,COLORS[case])
        sheet.paste(panel,(x,44))
    pen.text((9,491),"Четыре разворота мундира совмещены с моделью. В три четверти показана модель в этой же позе.",
             font=font(15),fill="#303832")
    sheet.save(out/"figure-blueprints.png")


def vector_plates(atlas, out):
    inkscape = "http://www.inkscape.org/namespaces/inkscape"
    ET.register_namespace("inkscape", inkscape)
    def layer(parent, label, **style):
        return ET.SubElement(parent,"g",{f"{{{inkscape}}}groupmode":"layer",
                                          f"{{{inkscape}}}label":label,**style})
    with ZipFile(out/"contour-drawings.zip","w",ZIP_DEFLATED) as archive:
        for name,view in atlas["views"].items():
            w,h = view["size"]
            svg = ET.Element("svg",{"xmlns":"http://www.w3.org/2000/svg","viewBox":f"0 0 {w} {h}",
                "width":str(w),"height":str(h),"stroke-linejoin":"round","stroke-linecap":"round"})
            ET.SubElement(svg,"title").text = view["family"]+" · "+view["title"]
            ET.SubElement(svg,"metadata").text = json.dumps({"source_sha256":atlas["sources"],
                "registration":"native camera pixels; no local eye alignment","camera":view["camera"]})
            ET.SubElement(svg,"rect",width=str(w),height=str(h),fill="#fffdf7")
            grid = layer(svg,"Сетка 25 px",style="display:none",fill="none",stroke="#babfb8")
            lines = [f"M{x} 0v{h}" for x in range(0,w,25)]+[f"M0 {y}h{w}" for y in range(0,h,25)]
            ET.SubElement(grid,"path",d="".join(lines),attrib={"stroke-width":".35"})
            for case,title in (("ref","Референс"),("before","Предыдущая модель"),("after","Текущая модель")):
                if case not in view:
                    continue
                root = layer(svg,title,id=case,fill="none",stroke=COLORS[case],
                             style="display:none" if case=="before" else "display:inline")
                transparent = Image.new("RGBA",(2*w,2*h))
                ink = ImageDraw.Draw(transparent)
                for key, paths in view[case]["paths"].items():
                    muted = key=="ink" and view["family"]=="Голова" and "ref" in view
                    group = layer(root,key,id=f"{case}-{key}",style="display:none" if muted else "display:inline")
                    d = "".join("M"+"L".join(f"{x},{y}" for x,y in p) for p in paths if len(p)>1)
                    style = {"stroke-width":".65" if key=="ink" else ".95"}
                    if key == "cheek":
                        style["stroke-dasharray"] = "3 2"
                    ET.SubElement(group,"path",d=d,attrib=style)
                    if not muted:
                        for points in paths:
                            if len(points)>1:
                                ink.line([(2*x,2*y) for x,y in points],fill=COLORS[case],
                                         width=1 if key=="ink" else 3,joint="curve")
                stream = io.BytesIO()
                transparent.resize((w,h),Image.Resampling.LANCZOS).save(stream,format="PNG")
                archive.writestr(f"transparent/{case}/{name}.png",stream.getvalue())
            archive.writestr(name+".svg",ET.tostring(svg,encoding="utf-8",xml_declaration=True))


def assemble(args):
    sides = {f"head-{k}": ("Голова", v[0], REF/"heads"/(v[1]+".png") if v[1] else None)
             for k, v in HEADS.items()}
    sides.update({f"uniform-{s}": ("Фигура", name, REF/"uniform"/(s+".png")) for s, name in FIGURE.items()})
    sides["body-three-quarter"] = ("Фигура", "Три четверти", None)
    audits = {k: read(v/"audit.json") for k, v in (("before", args.before), ("after", args.after))}
    references = read(HERE/"portrait_orbit_traces.json")
    lock_refs = read(HERE/"portrait_lock_traces.json")
    groom_refs = read(HERE/"portrait_groom_landmarks.json")["views"]
    model_locks = read(args.model_locks) if args.model_locks else {}
    previous_locks = read(args.before_locks) if args.before_locks else {}
    face_refs = read(HERE/"portrait_face_traces.json")
    cheeks = read(HERE/"portrait_cheek_traces.json")
    cheek_images = cheeks["metadata"]["images"]
    cheek_versions = {sha: key for key, sha in cheeks["metadata"]["scene_sha256"].items()}
    face_models = {s: read(path) if path else {} for s, path in
                   (("before",args.before_face),("after",args.after_face))}
    if model_locks:
        original = read(args.lock_source)
        proof = read(args.lock_evaluation)
        if (digest(args.model_locks) != original["trace_sha256"]
            or original["source_sha256"] != audits["before"]["input_sha256"]
            or proof["study_sha256"] != original["candidate_sha256"]
            or proof["after_sha256"] != audits["after"]["input_sha256"]
            or max(o["max_px"] for o in proof["objects"].values()) > .02):
            raise ValueError("Measured scalp does not match the traced strands")
    atlas = {"sources": {k: a["input_sha256"] for k, a in audits.items()}, "views": {}}
    prior = None
    if args.previous_atlas:
        source = args.previous_atlas.read_text(encoding="utf8")
        embedded = re.search(r'<script type="application/json" id="data">(.*?)</script>',source,re.S)
        prior = json.loads(embedded[1])
        if prior["sources"]["after"] != atlas["sources"]["before"]:
            raise ValueError("The prior drawings belong to another baseline")
    for name, (family, title, refpath) in sides.items():
        head = family == "Голова"
        side = name.removeprefix("head-")
        info = atlas["views"][name] = {"family": family, "title": title, "eye": EYE_WINDOWS.get(side),
            "offset": EYE_OFFSETS.get(side, [0, 0]), "approx": side == "three-quarter"}
        for case, folder, masks, orbits in (("before",args.before,args.before_ids,args.before_orbits),
                                            ("after",args.after,args.after_ids,args.after_orbits)):
            audit = audits[case]
            if name not in audit["views"] and case == "before":
                folder = args.before_extra
                audit = read(folder/"audit.json")
            if audit["input_sha256"] != atlas["sources"][case]:
                raise ValueError(f"Wrong source for {name} {case}")
            registered(audit, audits["after"], name)
            info["camera"] = {k:audit["views"][name][k] for k in ("camera_world","ortho_height_H")}
            path = folder/(name+".png")
            if digest(path) != audit["views"][name]["image_sha256"]:
                raise ValueError(f"Changed image {path}")
            img = Image.open(path).convert("RGBA")
            layers = trace(img, False, head)
            if head:
                cm = read(masks/"capture.json")
                ids = masks/(name+".png")
                if cm["input_sha256"] != atlas["sources"][case] or digest(ids) != cm["views"][name]["image_sha256"]:
                    raise ValueError(f"Wrong material IDs for {case} {name}")
                registered(cm, audit, name)
                layers.update(label_mask(ids))
                layers.update(face_lines(img, side))
                layers.update(face_models[case].get(name, {}))
                traced = cheek_versions.get(atlas["sources"][case])
                plate = cheek_images.get(traced, {}).get(name)
                if plate and plate["sha256"] == audit["views"][name]["image_sha256"]:
                    layers["cheek"] = cheeks[traced][name]
                orbit = read(orbits)
                if orbit["input_sha256"] != atlas["sources"][case]:
                    raise ValueError("Orbital capture belongs to another model")
                layers.update(orbit["views"].get(name, {}))
                if case == "after" and not info["eye"] and layers.get("aperture"):
                    points = np.concatenate(layers["aperture"] + layers["brow"])
                    x0,y0 = np.floor(points.min(axis=0) - (18,21)).astype(int)
                    x1,y1 = np.ceil(points.max(axis=0) + (18,21)).astype(int)
                    info["eye"] = [int(x0),int(y0),int(x1-x0),int(y1-y0)]
                if case == "after":
                    layers.update(model_locks.get(name, {}))
                else:
                    layers.update(previous_locks.get(name, {}))
            info[case] = source_entry(img, layers)
            info["size"] = img.size
        if prior and name in prior["views"]:
            old = prior["views"][name]["after"]
            if old["photo"] != info["before"]["photo"]:
                raise ValueError("Prior plate differs from the registered baseline: "+name)
            if "locks" in old["paths"]:
                info["before"]["paths"]["locks"] = old["paths"]["locks"]
                info["after"]["paths"]["locks"] = trace_locks(old,info["after"],old["paths"]["locks"])
        if refpath:
            ref = Image.open(refpath).convert("RGBA").resize(info["size"],Image.Resampling.LANCZOS)
            layers = trace(ref, True, head)
            layers.update(references.get(name, {}))
            if name in references:
                layers["iris"], layers["pupil"] = layers["iris"][::2], layers["iris"][1::2]
                layers["fold"], layers["lower_lid"] = layers["fold"][::2], layers["fold"][1::2]
            layers.update(face_lines(ref, side))
            layers.update(face_refs.get(name, {}))
            plate = cheek_images["reference"].get(name)
            if plate and plate["sha256"] == digest(refpath):
                layers["cheek"] = cheeks["reference"][name]
            layers.update(lock_refs.get(name, {}))
            for label, paths in groom_refs.get(side, {}).get("features", {}).items():
                group = "moustache" if label.startswith("Moustache") else "chops" if label.startswith("Chop") else None
                if group:
                    layers.setdefault(group, []).append(paths["target"])
            info["ref"] = source_entry(ref, layers)
    args.out.mkdir(exist_ok=True,parents=True)
    errors = orbital_errors(atlas)
    html = (HERE/"portrait_contour_atlas.html").read_text(encoding="utf-8")
    (args.out/"contours.html").write_text(html.replace("__ATLAS_DATA__",json.dumps(atlas,separators=(",",":"),
        ensure_ascii=False)),encoding="utf-8")
    eye_sheet(atlas,args.out)
    anatomy_sheet(atlas,args.out)
    overview(atlas,args.out)
    figure_sheet(atlas,args.out)
    vector_plates(atlas,args.out)
    portrait_feature_plates.build(atlas, args.out, args.detail_overrides, args.before_midface, args.after_midface)
    (args.out/"orbital-contour-errors.json").write_text(json.dumps(errors,indent=2),encoding="utf-8")


def from_blend(blender, source, output, samples):
    """Render in isolated background processes. Save only images and measurements."""
    expected = digest(source)
    prefix = [blender, "-b", str(source.resolve()), "--python-exit-code", "1", "--python"]
    jobs = (("review_foundation.py", "views/audit.json", "input_sha256", ["views", "--samples", str(samples)]),
            ("portrait_groom_ids.py","ids/capture.json","input_sha256",["ids","--all-head-views"]),
            ("portrait_orbit_capture.py","orbits.json","input_sha256",["orbits.json","--all-head-views"]),
            ("portrait_midface_capture.py","midface.json","input_sha256",["midface.json"]))
    output.mkdir(parents=True,exist_ok=True)
    for tool, manifest, field, options in jobs:
        record = output/manifest
        stamp = output/(tool+".capture.json")
        inputs = {p.name:digest(p) for p in {HERE/tool,HERE/"review_foundation.py",HERE/"portrait_upper_fold.py"} if p.exists()}
        signature = {"input":expected, "scripts":inputs, "options":options}
        if record.exists() and stamp.exists() and read(stamp) == signature:
            data = read(record)
            if data.get(field) == expected and all(
                (record.parent/(name+".png")).is_file() and digest(record.parent/(name+".png")) == v["image_sha256"]
                for name,v in data["views"].items() if "image_sha256" in v):
                continue
        options = [str(output/options[0]), *options[1:]]
        subprocess.run([*prefix,str(HERE/tool),"--",*options],check=True)
        stamp.write_text(json.dumps(signature,indent=2),encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("before","after","before-extra","before-ids","after-ids","before-orbits","after-orbits",
                "before-blend","after-blend","before-face","after-face","before-midface","after-midface"):
        parser.add_argument("--"+key,type=Path)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--detail-overrides",type=Path,help="Independently traced facial features for this scene pair")
    parser.add_argument("--previous-atlas",type=Path,help="Track hand-marked scalp crests from the verified baseline plate")
    parser.add_argument("--blender",default="blender")
    parser.add_argument("--samples",type=int,default=32)
    parser.add_argument("--model-locks",type=Path)
    parser.add_argument("--before-locks",type=Path)
    for key in ("lock-source", "lock-evaluation"):
        parser.add_argument("--"+key,type=Path)
    args = parser.parse_args()
    if args.before_blend or args.after_blend:
        if not (args.before_blend and args.after_blend):
            parser.error("Both --before-blend and --after-blend are required")
        for case in ("before","after"):
            folder = args.out.resolve()/"captures"/case
            from_blend(args.blender,getattr(args,case+"_blend"),folder,args.samples)
            setattr(args,case,folder/"views")
            setattr(args,case+"_ids",folder/"ids")
            setattr(args,case+"_orbits",folder/"orbits.json")
            setattr(args,case+"_midface",folder/"midface.json")
    elif not all((args.before,args.after,args.before_ids,args.after_ids,args.before_orbits,args.after_orbits)):
        parser.error("Provide a .blend pair or the views, IDs and orbital captures for both versions")
    args.before_extra = args.before_extra or args.before
    assemble(args)
