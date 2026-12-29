"""Measure the saved portrait in Blender and draw the 1860s fixed-camera eye guides.

Run Blender on each scene with --python portrait_eye_guides.py -- sample PATH.json.
Use regular Python with NumPy and Pillow for the sheet command. Both reference
and render crops retain their original scale. Opposite profiles use separate
forehead translations because the reference plates have different origins.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parents[2] / "art/source/alexander-ii-1860s/modeling/heads"
# Manually traced borders of visible sclera and iris. Caruncle, lid skin, lash
# shadow and tear fold are excluded. Coordinates refer to heads/front.png.
APERTURE = {
    "R": [(175,271),(179,266),(185,262),(192,259),(199,259),(205,260),
          (212,263),(217,266),(220,270),(218,272),(212,274),(204,275),
          (198,276),(191,275),(185,275),(179,273)],
    "L": [(291,270),(295,265),(302,261),(309,259),(315,259),(321,260),
          (327,263),(332,266),(336,271),(333,273),(327,275),(320,276),
          (313,276),(306,275),(300,274),(294,272)],
}
BROW = {"R": [(155,251),(167,245),(181,241),(197,243),(211,247),(224,250),(233,254)],
        "L": [(278,251),(289,247),(303,244),(316,242),(331,242),(344,246),(353,252)]}
PUPIL = {"R": (196.4,266.1), "L": (312.8,266.1)}
VIEWS = (("head-front","front"), ("head-right","profile-nose-right"),
         ("head-left","profile-nose-left"), ("head-three-quarter","three-quarter"))


def sample(path):
    import bpy
    from mathutils import Vector
    sys.path.insert(0,str(HERE))
    from portrait_motion_review import positions
    from review_foundation import use_render_surface

    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    scene.frame_set(1)
    use_render_surface(scene)
    graph = bpy.context.evaluated_depsgraph_get()
    plane = scene.objects["HEAD_FRONT"]
    size = tuple(plane.data.size)
    unit = plane.empty_display_size/max(size)
    origin = np.array(plane.matrix_world.translation)
    cx,cy = (np.array(size)-1)/2
    back = Vector((-1,0,0))
    result = {"scene_sha256":hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
              "width":size[0], "height":size[1],"unit":unit,"eyes":{}}
    for side,low,high in (("R",150,253),("L",254,361)):
        eye = scene.objects["Eye."+side]
        rows = {}
        for y in range(248,287):
            xs = []
            for x in range(low, high):
                start = (.22,origin[1]+(x-cx)*unit,origin[2]+(cy-y)*unit)
                hit = scene.ray_cast(graph,Vector(start),back)
                if hit[0] and hit[4] == eye:
                    xs.append(x)
            if xs:
                rows[str(y)] = xs
        # Measure the actual physical pupil center, including gaze rotation.
        target = eye.evaluated_get(graph)
        mesh = target.data
        ids = {i for poly in mesh.polygons if eye.material_slots[poly.material_index].name == "Eyes | Pupil"
               for i in poly.vertices}
        points = np.array([target.matrix_world @ mesh.vertices[i].co for i in sorted(ids)])
        center = (points.min(axis=0)+points.max(axis=0))*.5
        pupil = [float(cx+(center[1]-origin[1])/unit),float(cy-(center[2]-origin[2])/unit)]
        groom = scene.objects["Brows | "+side+" | Arch fibers"]
        fibers = positions(groom,graph)[0]
        x = cx + (fibers[:,1]-origin[1])/unit
        y = cy - (fibers[:,2]-origin[2])/unit
        brow = []
        for col,_ in BROW[side]:
            selected = abs(x-col) < 1.5
            if selected.any():
                brow.append((col,float(np.median(y[selected]))))
        result["eyes"][side] = {"samples":rows,"pupil":pupil,"brow_shaft_medians":brow}
    path.write_text(json.dumps(result,indent=1),encoding="utf8")


def sheets(args):
    from PIL import Image, ImageDraw, ImageFont
    def font(size):
        return ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf",size)
    def image_at(path):
        image = Image.open(path).convert("RGBA")
        backdrop = Image.new("RGBA",image.size,"#545251")
        return Image.alpha_composite(backdrop,image).convert("RGB")
    def contour(path,axis,reference):
        rgb = np.array(Image.open(path).convert("RGBA"),dtype=int)
        mask = (rgb[:,:,0]-rgb[:,:,2]>12) if reference else rgb[:,:,3]>127
        return np.array([np.nonzero(line)[0][-1 if axis==1 else 0] for line in mask[195:297]])
    def bbox(mask):
        y,x = np.nonzero(mask)
        return [int(x.min()),int(x.max()),int(y.min()),int(y.max())]

    before, after = [json.loads(p.read_text(encoding="utf8")) for p in (args.before,args.after)]
    stages = (("Reference",REFERENCE,None),("Before",args.before_views,before),("After",args.after_views,after))
    for _,directory,record in stages[1:]:
        audit = json.loads((directory/"audit.json").read_text(encoding="utf8"))
        if record["scene_sha256"] != audit["input_sha256"]:
            raise ValueError(f"Scene and rendered view hashes disagree in {directory}")
    summary = {}
    guide, measured = "#63e2d3","#ffb95f"
    args.out.mkdir(parents=True,exist_ok=True)
    titles = {"Reference":"Референс", "Before":"До правки", "After":"После правки"}
    canvas = Image.new("RGB",(1038,670),"#272b30")
    draw = ImageDraw.Draw(canvas)
    for j,(label,where,rec) in enumerate(stages):
        summary[label] = {}
        xx = 10+346*j
        draw.text((xx,5),titles[label],font=font(19),fill="white")
        img = image_at(where/("front.png" if rec is None else "head-front.png"))
        box = (143,220,368,292)
        width, height = 329,105
        canvas.paste(img.crop(box).resize((width,height),Image.Resampling.LANCZOS),(xx,36))
        marks = Image.new("RGBA",img.size,(0,0,0,0))
        md = ImageDraw.Draw(marks)
        eyes = {}
        medians = {}
        for side in ("R","L"):
            bm = Image.new("1",img.size,0)
            ImageDraw.Draw(bm).polygon(APERTURE[side],fill=1)
            target = np.array(bm)
            mask = target.copy() if rec is None else np.zeros_like(target)
            pupil = PUPIL[side]
            if rec is not None:
                eye = rec["eyes"][side]
                pupil = eye["pupil"]
                for y,cols in eye["samples"].items():
                    mask[int(y),cols] = True
                border = mask & ~(np.roll(mask,1,0)&np.roll(mask,-1,0)&np.roll(mask,1,1)&np.roll(mask,-1,1))
                yy,xxx = np.nonzero(border)
                for x,y in zip(xxx,yy):
                    md.point((int(x),int(y)),fill=measured)
                medians[side] = eye["brow_shaft_medians"]
            md.line(APERTURE[side]+[APERTURE[side][0]], fill=guide,width=1)
            md.line(BROW[side], fill=guide,width=1)
            if side in medians:
                md.line([tuple(p) for p in medians[side]],fill=measured,width=1)
            x,y = pupil
            md.line((x-2,y,x+2,y),fill="#ffffff",width=1)
            md.line((x,y-2,x,y+2),fill="#ffffff",width=1)
            eyes[side] = {"area_px":int(mask.sum()),"bounds":bbox(mask),"pupil":pupil}
        summary[label].update(eyes=eyes,
            medial_gap_px=eyes["L"]["bounds"][0]-eyes["R"]["bounds"][1]-1,
            pupil_spacing_px=round(eyes["L"]["pupil"][0]-eyes["R"]["pupil"][0],2))
        img.paste(marks,mask=marks)
        canvas.paste(img.crop(box).resize((width,height),Image.Resampling.LANCZOS),(xx,153))
        for k,(name,ref) in enumerate(VIEWS[1:3]):
            right = k == 0
            reference = contour(REFERENCE/(ref+".png"),1 if right else -1,True)
            source = where/((ref if rec is None else name)+".png")
            actual = contour(source,1 if right else -1,rec is None)
            # Align the undisturbed forehead, beyond the bridge and brow edits.
            offset = int(np.rint(np.median(actual[4:26]-reference[4:26])))
            target = reference + offset
            skin = image_at(source)
            di = ImageDraw.Draw(skin)
            di.line([(int(x),y) for y,x in enumerate(target,start=195)],fill=guide,width=1)
            box = (344+offset,209,434+offset,289) if right else (60+offset,209,150+offset,289)
            summary[label][name] = {"reference_shift_x":offset,
                "mean_absolute_contour_error_px_rows_230_284":round(float(np.abs(actual-target)[35:90].mean()),2)}
            pic = skin.crop(box).resize((161,143),Image.Resampling.LANCZOS)
            draw.text((xx+168*k,268),"Правый профиль" if right else "Левый профиль",font=font(14),fill="white")
            canvas.paste(pic,(xx+168*k,291))
        q = image_at(where/("three-quarter.png" if rec is None else "head-three-quarter.png"))
        draw.text((xx,444),"Три четверти",font=font(14),fill="white")
        canvas.paste(q.crop((170,224,376,308)).resize((329,134),Image.Resampling.LANCZOS),(xx,467))
    draw.text((10,608),"Бирюзовым отмечены разрез глаз, середина бровей и контур переносицы на референсе.",
              font=font(15),fill=guide)
    draw.text((10,628),"Оранжевым отмечены видимая часть глаза и середина волосков брови в Blender. Белый крестик показывает центр зрачка.",
              font=font(15),fill=measured)
    draw.text((10,648),"В профиле контуры совмещены по лбу. Объём век дополнительно виден в три четверти.",font=font(14),fill="white")
    (args.out/"eye-registration.json").write_text(json.dumps(summary,indent=2),encoding="utf8")
    canvas.save(args.out/"eye-registration.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode",required=True)
    modes.add_parser("sample").add_argument("output",type=Path)
    report = modes.add_parser("sheet")
    for option in ("before","after","before-views","after-views","out"):
        report.add_argument("--"+option,type=Path,required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else None)
    if args.mode == "sample":
        sample(args.output)
    else:
        sheets(args)
