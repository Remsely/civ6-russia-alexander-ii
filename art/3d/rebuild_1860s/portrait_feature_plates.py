"""One registered comparison plate for each visible facial feature."""
import base64
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import cv2
import numpy as np
from PIL import Image, ImageDraw

from comparison_sheets import font


HERE = Path(__file__).resolve().parent
CASES = ("ref", "before", "after")
COLORS = dict(ref="#a34516",before="#496690",after="#006b82")
# Each key names a single boundary or a single anatomical structure.
ELEMENTS = {
    "rim":"Надбровная дуга", "brow":"Бровь", "upper_margin":"Край верхнего века",
    "lower_margin":"Край нижнего века","fold":"Складка верхнего века","outer_canthus":"Переход от наружного угла глаза к виску",
    "lower_lid":"Валик нижнего века","tear":"Борозда под глазом",
    "iris":"Радужка","pupil":"Зрачок","forehead":"Наклон лба",
    "forehead_folds":"Поперечные складки лба","glabella":"Межбровье","nose_profile":"Профиль носа",
    "nose_sidewall":"Спинка носа","ala":"Крылья носа","nostril":"Ноздри",
    "philtrum":"Губной желобок","upper_lip":"Верхняя губа","lip_seam":"Линия смыкания губ",
    "vermilion_upper_border":"Верхняя граница красной каймы губ","vermilion_lower_border":"Нижняя граница красной каймы губ",
    "lower_lip":"Нижняя губа","chin_fold":"Складка под нижней губой","chin":"Подбородок","cheek":"Скуловой переход",
    "nasolabial":"Носогубная складка",
    "ear_outer":"Наружный завиток уха","ear_antihelix":"Противозавиток уха",
    "ear_concha_tragus":"Граница ушной чаши","ear_canal":"Вход в слуховой проход",
    "ear_tragus":"Козелок","whisker_top":"Верхняя граница усов",
    "whisker_bottom":"Нижняя граница усов","whisker_turn":"Концы усов","left_curl":"Левый завиток усов",
    "whisker_projection":"Выступание усов в профиль","preauricular":"Граница бакенбард перед ухом",
    "chop":"Бакенбарды","forelock":"Передняя линия роста волос",
    "temple_R":"Правая височная выемка","temple_L":"Левая височная выемка",
    "crest":"Верхняя волна волос","locks":"Изгибы крупных прядей"}
HEAD_VIEWS = ("head-front","head-three-quarter","head-right","head-left","head-back",
              "head-three-quarter-left","head-above","head-below")
EYES = {"rim","brow","upper_margin","lower_margin","fold","outer_canthus","lower_lid","tear","iris","pupil"}
ORBIT_NOTE = "Граница модели измерена по геометрии. На рисунке ориентир обведён вручную."
NOTES = {
    "outer_canthus":"Ориентир проходит по складке снаружи от глазной щели. Плавность перехода видна на чистых снимках при выключенной обводке.",
    "left_curl":"Левая сторона Александра. Анфас завиток находится справа на изображении.",
    "preauricular":"Линия проходит по заднему краю видимой массы волос перед ухом. Редкие отдельные волоски выходят за эту границу.",
    "whisker_projection":"Передняя граница обеих половин усов в профиль. Просвет до кончика носа виден на чистых фотографиях.",
    "cheek":"Линия проходит через мягкий светотеневой переход. Его положение зависит от освещения.",
    "forehead_folds":"На рендере показаны только видимые борозды. Их читаемость зависит от освещения.",
    "philtrum":"Волосы закрывают губной желобок в портрете. Видимость открытой кожи зависит от ракурса.",
    "whisker_turn":"Изогнутый конец и место его перекрытия с бакенбардой сравниваются отдельно от корпуса усов.",
}
MOUSTACHE = {"upper":"whisker_top","lower":"whisker_bottom","turn":"whisker_turn"}


def runs(points):
    result, current = [], []
    for pt in points + [None]:
        if pt is None:
            if len(current) >= 3:
                result.append(current)
            current = []
        else:
            current.append(pt)
    return result


def edge(mask, interval, band, direction, outer):
    """Extreme of a solid, visible material band in individual rows or columns."""
    start,end = interval
    a,b = band
    result = []
    strip = mask if direction=="row" else mask.T
    for k in range(start,end+1):
        ids = np.flatnonzero(strip[k,a:b+1])
        if len(ids)<2:
            result.append(None)
            continue
        v = int((ids[-1] if outer=="max" else ids[0])+a)
        result.append([v,k] if direction=="row" else [k,v])
    return runs(result)


def envelope(lines, lower):
    banks = {}
    for line in lines:
        for (x,y),(xx,yy) in zip(line,line[1:]):
            if x>xx:
                x,xx,y,yy = xx,x,yy,y
            if xx-x < .01:
                continue
            for u in range(int(np.ceil(x)),int(xx)+1):
                banks.setdefault(u,[]).append(y+(u-x)*(yy-y)/(xx-x))
    if not banks:
        return []
    return runs([[x,round((max if lower else min)(banks[x]),2)] if x in banks else None
                 for x in range(min(banks),max(banks)+1)])


def material_borders(paths):
    mask = np.zeros((724,512),np.uint8)
    outlines = [np.int32(line) for line in paths if len(line)>=3]
    if outlines:
        cv2.fillPoly(mask,outlines,1)
    return cv2.medianBlur(mask,3)


def visible_paths(paths, obstruction):
    """Clip the sampled skin line where a strand mass lies between skin and camera."""
    visible = []
    for path in paths:
        points = []
        for a,b in zip(path,path[1:]):
            n = max(1,int(np.ceil(np.linalg.norm(np.subtract(a,b)))))
            points.extend(np.linspace(a,b,n,endpoint=False).tolist())
        if path:
            points.append(path[-1])
        visible.extend(runs([p if not obstruction[int(round(p[1])),int(round(p[0]))] else None for p in points]))
    return visible


def hair_layers(view, paths, side, case, targets, groom):
    if case=="ref":
        for layer, lines in targets.get(side,{}).items():
            paths[MOUSTACHE[layer]] = lines
        for label, data in groom.get(side,{}).get("features",{}).items():
            k = {"Forelock skin edge":"forelock","Forelock crest":"crest",
                 "Right temple":"temple_R","Left temple":"temple_L"}.get(label)
            if label.startswith("Chop edge"):
                k = "chop"
            if k:
                paths.setdefault(k,[]).append(data["target"])
        return
    scalp = material_borders(paths.get("scalp",[]))
    lip = material_borders(paths.get("moustache",[]))
    chops = material_borders(paths.get("chops",[]))
    # Scan the outer rear and lower edge of the sideburn, avoiding the front
    # overlap with the moustache. Use the same spatial windows for both models.
    if side=="front":
        paths["chop"] = (edge(chops,(309,424),(94,190),"row","min")
                         +edge(chops,(309,424),(315,417),"row","max")
                         +edge(chops,(120,195),(420,480),"col","max")
                         +edge(chops,(306,388),(420,480),"col","max"))
        paths["forelock"] = edge(scalp,(156,339),(62,140),"col","max")
        paths["crest"] = edge(scalp,(170,330),(23,103),"col","min")
        paths["temple_R"] = edge(scalp,(135,258),(65,171),"row","max")
        paths["temple_L"] = edge(scalp,(130,255),(327,451),"row","min")
    elif side in ("left","right"):
        right = side=="right"
        paths["chop"] = (edge(chops,(287,414),(220,315) if right else (207,297),"row","min" if right else "max")
                         +edge(chops,(250,359) if right else (145,255),(417,486),"col","max"))
        paths["temple_R" if right else "temple_L"] = edge(scalp,(131,254),(181,291) if right else (195,303),
                                                           "row","max" if right else "min")
    # The reference determines the visible span, never the height of a model hair.
    for key, lines in targets.get(side,{}).items():
        features = []
        for i,line in enumerate(lines):
            xs = np.asarray(line)[:,0]
            lo,hi = int(xs.min()),int(xs.max())
            if key=="turn":
                if side=="front" or side=="three-quarter":
                    if i<2:
                        lo-=12
                    else:
                        hi+=12
                elif side=="right":
                    lo-=10
                else:
                    hi+=10
            bank = "max" if key=="lower" or (key=="turn" and i%2) else "min"
            features.extend(edge(lip,(lo,hi),(335,470),"col",bank))
        paths[MOUSTACHE[key]] = features


def wrinkle_lines(image, targets):
    gray = cv2.GaussianBlur(np.float32(image.convert("L")),(0,0),.8)
    response = cv2.GaussianBlur(gray,(0,0),2.1) - gray
    result = []
    for line in targets:
        xs,ys = np.asarray(line).T
        previous = None
        pts = []
        for x in range(xs.min()+1,xs.max(),2):
            center = int(round(np.interp(x,xs,ys)))
            values = np.mean(response[center-5:center+6,x-1:x+2],axis=1)
            j = int(np.argmax(values))
            y = center-5+j
            if .55 < values[j] and 0<j<10 and (previous is None or abs(y-previous)<=3):
                pts.append([x,y])
                previous = y
            else:
                pts.append(None)
                previous = None
        for part in runs(pts):
            if part[-1][0]-part[0][0]>=12:
                result.append(part)
    return result


def parts(atlas, overrides):
    targets = json.loads((HERE/"portrait_moustache_traces.json").read_bytes())
    groom = json.loads((HERE/"portrait_groom_landmarks.json").read_bytes())["views"]
    forehead = json.loads((HERE/"portrait_age_landmarks.json").read_bytes())["frontalis"]
    views = {}
    for view_id in HEAD_VIEWS:
        view = atlas["views"][view_id]
        side = view_id.removeprefix("head-")
        v = views[view_id] = {"title":view["title"],"size":view["size"],
                              "eyeShift":[-n for n in view["offset"]]}
        for case in CASES:
            if case not in view:
                continue
            raw = view[case]
            paths = dict(raw["paths"])
            paths["upper_margin"] = envelope(paths.get("aperture",[]),False)
            paths["lower_margin"] = envelope(paths.get("aperture",[]),True)
            if side in ("right","left"):
                silhouette = material_borders(paths["silhouette"])
                paths["forehead"] = edge(silhouette,(144,227),(51,146) if side=="left" else (340,458),"row",
                                         "min" if side=="left" else "max")
            if side=="front":
                if case=="ref":
                    paths["forehead_folds"] = forehead
                else:
                    im = Image.open(io.BytesIO(base64.b64decode(raw["photo"].split(",")[1])))
                    paths["forehead_folds"] = wrinkle_lines(im,forehead)
            hair_layers(view, paths, side, case, targets, groom)
            paths.update(overrides.get(view_id,{}).get(case,{}))
            if case != "ref":
                obstruction = material_borders(raw["paths"].get("moustache",[])) | material_borders(raw["paths"].get("chops",[]))
                for key in ("upper_lip","lower_lip","lip_seam","philtrum","chin_fold","vermilion_upper_border","vermilion_lower_border"):
                    if key in paths:
                        paths[key] = visible_paths(paths[key],obstruction)
            v[case] = {"photo":raw["photo"],"paths":{k:p for k,p in paths.items() if k in ELEMENTS and p}}
    return views


def images_for(view):
    return {case: Image.open(io.BytesIO(base64.b64decode(view[case]["photo"].split(",")[1]))).convert("RGB")
            for case in CASES if case in view}


def crop_box(view,key):
    points = [pt for case in CASES for p in view.get(case,{}).get("paths",{}).get(key,[]) for pt in p]
    if not points:
        return None
    coords = np.array(points)
    a = coords.min(axis=0)
    b = coords.max(axis=0)
    margin = np.maximum((10,9),(b-a)*(.12,.36))
    return [max(0,int(np.floor(a[0]-margin[0]))),max(0,int(np.floor(a[1]-margin[1]))),
            min(view["size"][0],int(np.ceil(b[0]+margin[0]+1))),
            min(view["size"][1],int(np.ceil(b[1]+margin[1]+1)))]


def registration_shift(view_id, view, key):
    if key in EYES:
        return view.get("eyeShift", (0, 0))
    if view_id == "head-left" and (key.startswith("ear_") or key in
            {"nose_profile", "chin", "forehead", "whisker_projection", "preauricular"}):
        return -16, 0
    return 0, 0


def panel(view_id, view, key, box, photos, cases, photo_case=None):
    size = (300,142)
    border = (box[2]-box[0],box[3]-box[1])
    scale = min(size[0]/border[0],size[1]/border[1])
    w,h = max(1,round(border[0]*scale)),max(1,round(border[1]*scale))
    pos=((size[0]-w)//2,(size[1]-h)//2)
    tile=Image.new("RGB",size,"#faf8f3")
    if photo_case and photo_case not in photos:
        draw = ImageDraw.Draw(tile)
        draw.text((size[0]//2,size[1]//2),"Ракурс только у модели",anchor="mm",font=font(15),fill="#58676b")
        return tile
    if photo_case:
        photo=photos[photo_case].crop(box).resize((w,h),Image.Resampling.LANCZOS)
        tile.paste(photo,pos)
    draw=ImageDraw.Draw(tile)
    for case in cases:
        dx, dy = registration_shift(view_id, view, key) if not photo_case and case != "ref" and "ref" in view else (0, 0)
        for line in view.get(case,{}).get("paths",{}).get(key,[]):
            seq=[(pos[0]+(x+dx-box[0])*scale,pos[1]+(y+dy-box[1])*scale) for x,y in line]
            if len(seq)>=2:
                if photo_case:
                    draw.line(seq,fill="#f5ede0",width=3)
                draw.line(seq,fill=COLORS[case],width=1 if photo_case else 2,joint="curve")
    return tile



def featured_sheet(views, images, output):
    """Compare representative details at the same crop and scale in all four columns."""
    rows = (
        ("Борозда под глазом", "Анфас", "head-front", "tear", (142, 229, 246, 302)),
        ("Скуловой переход", "Три четверти", "head-three-quarter", "cheek", (160, 274, 309, 360)),
        ("Профиль носа", "Нос вправо", "head-right", "nose_profile", (325, 237, 466, 367)),
        ("Кайма верхней губы", "Анфас без усов", "head-underhair-front", "vermilion_upper_border", (188, 361, 327, 424)),
        ("Слуховой проход", "Нос вправо", "head-right", "ear_canal", (170, 265, 259, 363)),
        ("Верхний край усов", "Анфас", "head-front", "whisker_top", (104, 328, 408, 448)),
    )
    summary_board(views, images, output/"featured-face-details.jpg", "Александр II · черты лица", rows)
    if views["head-right"].get("ref",{}).get("paths",{}).get("preauricular"):
        summary_board(views, images, output/"brows-temples-profile.jpg", "Брови, межбровье, усы и бакенбарды", (
            ("Правая бровь", "Анфас", "head-front", "brow", (137,208,244,279)),
            ("Левая бровь", "Анфас", "head-front", "brow", (266,208,373,279)),
            ("Правая бровь", "Три четверти", "head-three-quarter", "brow", (202,210,326,279)),
            ("Правая бровь", "Правый профиль", "head-right", "brow", (312,211,408,280)),
            ("Межбровье", "Три четверти", "head-three-quarter", "glabella", (281,201,365,271)),
            ("Глубина усов", "Правый профиль", "head-right", "whisker_projection", (388,325,473,419)),
            ("Глубина усов", "Левый · линии −16 px", "head-left", "whisker_projection", (34,325,124,419)),
            ("Перед ухом", "Правый профиль", "head-right", "preauricular", (166,242,279,382)),
            ("Перед ухом", "Левый · линии −16 px", "head-left", "preauricular", (228,242,345,382)),
        ))
    if any(v.get("ref",{}).get("paths",{}).get("outer_canthus") for v in views.values()):
        summary_board(views, images, output/"three-details.jpg", "Наружный угол глаза, ушная чаша и левый завиток", (
            ("Наружный угол глаза", "Анфас", "head-front", "outer_canthus", (139,238,218,296)),
            ("Ушная чаша", "Правый профиль", "head-right", "ear_concha_tragus", (169,268,248,354)),
            ("Ушная чаша", "Левый профиль", "head-left", "ear_concha_tragus", (254,265,347,356)),
            ("Левый завиток", "Анфас", "head-front", "left_curl", (320,357,411,446)),
            ("Левый завиток", "Левый профиль", "head-left", "left_curl", (97,360,178,446)),
        ))


def summary_board(views, images, output, title, rows):
    rows = [row for row in rows if row[2] in views and all(
        case in views[row[2]] and views[row[2]][case]["paths"].get(row[3]) for case in CASES)]
    if not rows:
        return
    paper, ink, muted = "#f4f2ec", "#23363a", "#526267"
    gutter, cell, gap, height = 178, 230, 7, 136
    width = gutter + 4 * (cell + gap) + 12
    board = Image.new("RGB", (width, 85 + len(rows) * (height + 9) + 13), paper)
    pen = ImageDraw.Draw(board)
    pen.text((16, 9), title, font=font(27), fill=ink)
    headers = (("Референс", "ref"), ("До правки", "before"), ("После правки", "after"), ("Контуры", None))
    for i, (label, case) in enumerate(headers):
        x = gutter + i * (cell + gap)
        if case:
            spans = ((0, 6), (10, 16), (20, 26)) if case == "before" else ((0, 26),)
            for a, b in spans:
                pen.line((x+a, 65, x+b, 65), fill=COLORS[case], width=3)
            x += 34
        pen.text((x, 51), label, font=font(18), fill=ink)
    for i, (label, angle, view_name, key, box) in enumerate(rows):
        y = 81 + i * (height + 9)
        pen.text((16, y + height // 2 - 20), label, font=font(16), fill=ink)
        pen.text((16, y + height // 2 + 4), angle, font=font(14), fill=muted)
        pen.line((16, y + height + 4, width-16, y + height + 4), fill="#d8dbd5")
        # Give every case the same contextual field of view. Expand the fixed box
        # symmetrically to the panel aspect so all four images fill their frames.
        left, top, right, bottom = box
        scale = min(cell / (right-left), height / (bottom-top))
        cx, cy = (left+right)/2, (top+bottom)/2
        view = views[view_name]
        w, h = view["size"]
        x0 = np.clip(cx-cell/(2*scale), 0, w-cell/scale)
        y0 = np.clip(cy-height/(2*scale), 0, h-height/scale)
        region = (x0, y0, x0+cell/scale, y0+height/scale)
        for j, case in enumerate(CASES):
            raw = images[view_name][case]
            tile = raw.resize((cell, height), Image.Resampling.LANCZOS, box=region)
            board.paste(tile, (gutter+j*(cell+gap), y))
        reference_crop = images[view_name]["ref"].resize((cell, height), Image.Resampling.LANCZOS, box=region)
        overlay = Image.blend(Image.new("RGB", reference_crop.size, "#fcfbf6"),
                              reference_crop.convert("L").convert("RGB"), .14)
        # A broken stroke keeps coincident old and new boundaries distinguishable.
        draw = ImageDraw.Draw(overlay)
        for case in ("ref", "after", "before"):
            for line in view[case]["paths"][key]:
                shift = registration_shift(view_name, view, key) if case != "ref" else (0, 0)
                points = (np.array(line) + shift - (x0,y0)) * scale
                if len(points) < 2:
                    continue
                if case != "before":
                    draw.line([tuple(pt) for pt in points], fill=COLORS[case], width=2)
                    continue
                distances = np.r_[0., np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
                for start in np.arange(0, distances[-1], 7):
                    ends = [start, min(start+3, distances[-1])]
                    segment = np.column_stack([np.interp(ends, distances, axis) for axis in points.T])
                    draw.line([tuple(pt) for pt in segment], fill=COLORS[case], width=1)
        board.paste(overlay, (gutter+3*(cell+gap), y))
    board.save(output, quality=94, subsampling=0)


def build(atlas, output, overrides_path=None, before_midface=None, after_midface=None):
    extra = json.loads(overrides_path.read_bytes()) if overrides_path else {"views":{}}
    if overrides_path and extra["sources"] != atlas["sources"]:
        raise ValueError("Facial landmark sheets belong to different Blender scenes")
    annotations = extra["views"]
    for view, paths in json.loads((HERE/"portrait_midface_targets.json").read_bytes())["views"].items():
        annotations.setdefault(view,{}).setdefault("ref",{}).update(paths)
    for case,path in (("before",before_midface),("after",after_midface)):
        if path is None:
            continue
        measured = json.loads(path.read_bytes())
        if measured["input_sha256"] != atlas["sources"][case]:
            raise ValueError("Midface capture belongs to a different scene")
        for view, paths in measured["views"].items():
            annotations.setdefault(view,{}).setdefault(case,{}).update(paths)
    views = parts(atlas,annotations)
    if "under_hair" in extra:
        unmasked = {"title":"Анфас без усов · вспомогательная реконструкция","size":[512,724]}
        for case in CASES:
            plate = extra["under_hair"][case]
            raw = (overrides_path.parent/plate["file"]).read_bytes()
            if sha256(raw).hexdigest() != plate["sha256"]:
                raise ValueError("Changed under-hair reference or render: " + plate["file"])
            with Image.open(io.BytesIO(raw)) as image:
                if image.size != (512,724):
                    raise ValueError("Unregistered under-hair plate")
                rgb = Image.new("RGB",image.size,"#777777")
                rgba = image.convert("RGBA")
                rgb.paste(rgba,mask=rgba.getchannel("A"))
                buffer = io.BytesIO()
                rgb.save(buffer,format="JPEG",quality=94)
                photo = "data:image/jpeg;base64,"+base64.b64encode(buffer.getvalue()).decode()
            unmasked[case] = {"photo":photo,"paths":plate["paths"]}
        views["head-underhair-front"] = unmasked
    images = {key:images_for(view) for key,view in views.items()}
    featured_sheet(views, images, output)
    groups = {}
    folder = output/"features"
    folder.mkdir(exist_ok=True)
    for part,title in ELEMENTS.items():
        rows=[]
        for name,v in views.items():
            box=crop_box(v,part)
            if box:
                v.setdefault("boxes",{})[part]=box
                rows.append((name,v,box))
        if not rows:
            continue
        groups[part] = title
        board = Image.new("RGB",(1252,104+174*len(rows)),"#f7f5ef")
        pen = ImageDraw.Draw(board)
        pen.text((12,8),title,font=font(24),fill="#1b3239")
        for i,label in enumerate(("Референс","До","После","Наложение")):
            pen.text((12+311*i,47),label,font=font(17),fill="#313b3e")
        for i,(name,v,box) in enumerate(rows):
            y=77+i*174
            pen.text((12,y),v["title"],font=font(14),fill="#46565a")
            for col,case in enumerate((*CASES,None)):
                cases = [case] if case else ["ref" if v.get("ref",{}).get("paths",{}).get(part) else "before","after"]
                board.paste(panel(name,v,part,box,images[name],cases,case),(10+col*311,y+22))
        pen.text((12,board.height-24),"Терракота — референс. Синий — модель. Все столбцы в строке показаны в общем масштабе.",
                 font=font(14),fill="#49585a")
        board.save(folder/(part+".png"),optimize=True)
    with ZipFile(output/"facial-feature-plates.zip","w",ZIP_DEFLATED) as archive:
        for key in groups:
            archive.write(folder/(key+".png"),key+".png")
    data={"sources":atlas["sources"],"parts":groups,"notes":NOTES,"eyes":list(sorted(EYES)),"views":views}
    html=(HERE/"portrait_feature_plates.html").read_text(encoding="utf8")
    (output/"face-details.html").write_text(html.replace("__FEATURE_DATA__",json.dumps(data,ensure_ascii=False,separators=(",",":"))),encoding="utf8")
