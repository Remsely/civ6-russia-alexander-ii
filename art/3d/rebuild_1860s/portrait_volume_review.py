"""Compare the full crown, temples and occiput in the registered orthographic views."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from comparison_sheets import REF, font, registered


PLATES = {
    "front": ("front", "Анфас"),
    "right": ("profile-nose-right", "Правый профиль"),
    "left": ("profile-nose-left", "Левый профиль"),
    "back": ("back", "Затылок"),
}


def mask(image, reference):
    px = np.asarray(image, dtype=np.int16)
    # The reference has an opaque, neutral grey studio background. Use hue
    # separation from that background only for the external hair silhouette.
    binary = (px[:, :, 0] - px[:, :, 2] >= 13) if reference else (px[:, :, 3] >= 128)
    return np.asarray(Image.fromarray((binary * 255).astype('uint8')).filter(
        ImageFilter.MedianFilter(5))) != 0


def contours(binary, side):
    top = []
    for x in range(163, 351, 3):
        y, = np.nonzero(binary[:158, x])
        if len(y):
            top.append((x, int(y[0])))
    result = {"crown": top}
    for edge in ("left", "right"):
        # In profile, continue down the occiput. On the face side the lower
        # silhouette is forehead, nose, or ear and does not measure the groom.
        rear = (side, edge) in (("left", "right"), ("right", "left"))
        stop = 400 if rear or side == "back" else 220
        points = []
        for y in range(112, stop, 3):
            x, = np.nonzero(binary[y])
            if len(x):
                points.append((int(x[0] if edge == "left" else x[-1]), y))
        result[edge] = points
    return result


def open_image(path):
    with Image.open(path) as im:
        return im.convert("RGBA")


def backdrop(im):
    out = Image.new("RGBA", im.size, "#696868")
    out.alpha_composite(im)
    return out.convert("RGB")


def verified(folder, view, audit):
    name = "head-" + view
    path = folder / (name + ".png")
    if hashlib.sha256(path.read_bytes()).hexdigest() != audit["views"][name]["image_sha256"]:
        raise ValueError(f"Capture differs from its audit: {path}")
    return open_image(path)


def errors(ref, measured, key):
    sample, response = (0, 1) if key == "crown" else (1, 0)
    target = {p[sample]: p[response] for p in ref}
    values = [abs(target[p[sample]] - p[response]) for p in measured if p[sample] in target]
    return {"count": len(values), "mean_px": round(float(np.mean(values)), 2),
            "p90_px": round(float(np.percentile(values, 90)), 2)}


def main(before, after, output):
    output.mkdir(parents=True, exist_ok=True)
    audits = [json.loads((folder / "audit.json").read_bytes()) for folder in (before, after)]
    report = {"before_sha256": audits[0]["input_sha256"], "after_sha256": audits[1]["input_sha256"], "views": {}}
    board = Image.new("RGB", (1128, 1239), "#f4f1ec")
    pen = ImageDraw.Draw(board)
    for x, label in zip((12, 294, 576, 858), ("Референс", "До", "После", "Внешний контур")):
        pen.text((x, 7), label, font=font(21), fill="#232221")
    for row, (view, (file, title)) in enumerate(PLATES.items()):
        registered(*audits, "head-" + view)
        ref = open_image(REF / "heads" / (file + ".png"))
        pair = [verified(f, view, a) for f, a in zip((before, after), audits)]
        traces = [contours(mask(pic, i == 0), view) for i, pic in enumerate((ref, *pair))]
        outline = backdrop(ref)
        trace_draw = ImageDraw.Draw(outline)
        for color, group in zip(("#ffcb61", "#69e6ff"), (traces[0], traces[2])):
            for points in group.values():
                trace_draw.line(points, fill=color, width=2)
        report["views"][view] = {key: {state: errors(traces[0][key], group[key], key)
            for state, group in zip(("before", "after"), traces[1:])} for key in traces[0]}
        if view in ("front","back"):
            rows = (117,244) if view=="front" else (120,250)
            samples = report["views"][view]["horizontal_sections"] = {}
            for row_px in rows:
                edges = []
                for i,im in enumerate((ref,*pair)):
                    cols, = np.nonzero(mask(im,i==0)[row_px])
                    edges.append([int(cols[0]),int(cols[-1])])
                samples[str(row_px)] = dict(zip(("ref","before","after"),edges))
                trace_draw.line((12,row_px,48,row_px),fill="#f5f3e7",width=1)
                trace_draw.text((14,row_px-17),str(row_px),font=font(13),fill="#ffffff")
                for points,col in ((edges[0],"#ffcb61"),(edges[2],"#69e6ff")):
                    for x in points:
                        trace_draw.ellipse((x-3,row_px-3,x+3,row_px+3),fill=col)
        y = 42 + row * 292
        pen.text((12, y), title, font=font(16), fill="#33302d")
        for i, im in enumerate([backdrop(ref), *map(backdrop, pair), outline]):
            crop = im.crop((12, 17, 500, 485))
            crop.thumbnail((270, 259), Image.Resampling.LANCZOS)
            board.paste(crop, (12 + 282*i, y + 24))
    pen.text((12, 1210), "Золото — референс. Голубой — модель. Одинаковые кадрирование и масштаб до и после.", font=font(15), fill="#363431")
    board.save(output / "hair-silhouette.jpg", quality=95)
    (output / "hair-silhouette.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def face_sheet(before, after, clay_before, clay_after, output):
    audits = [json.loads((folder/"audit.json").read_bytes()) for folder in (before,after)]
    clay = [json.loads((folder/"capture.json").read_bytes()) for folder in (clay_before,clay_after)]
    if [r["input_sha256"] for r in audits] != [r["source_sha256"] for r in clay] or clay[0]["views"] != clay[1]["views"]:
        raise ValueError("Clays must use the same cameras, softbox and source models as the two portraits")
    board = Image.new("RGB", (1242,1013), "#f5f2ec")
    pen = ImageDraw.Draw(board)
    for x, label in zip((12,262,512,762,1004),
                        ("Референс","До","После","Форма до","Форма после")):
        pen.text((x,10),label,font=font(20),fill="#263233")
    for i,(view,source,label) in enumerate((("front","front","Анфас"),("three-quarter","three-quarter","Три четверти"),
                      ("right","profile-nose-right","Правый профиль"),("left","profile-nose-left","Левый профиль"))):
        key = "head-"+view
        registered(*audits,key)
        y = 46+i*232
        pen.text((12,y),label,font=font(16),fill="#394241")
        areas = {"front":(70,125,442,445),"three-quarter":(72,125,444,445),
                 "right":(111,125,483,445),"left":(19,125,391,445)}
        for x,img in zip((12,262,512),(open_image(REF/"heads"/(source+".png")),
                          verified(before,view,audits[0]),verified(after,view,audits[1]))):
            crop = backdrop(img).crop(areas[view]).resize((238,204),Image.Resampling.LANCZOS)
            board.paste(crop,(x,y+23))
        for x,folder in zip((762,1004),(clay_before,clay_after)):
            im = backdrop(open_image(folder/(key+".png")))
            # Clay captures are registered crops of the full cameras (150%).
            left = (areas[view][0]-round(.06*512))*1.5
            width = areas[view][2]-areas[view][0]
            part = im.crop((round(left),0,round(left+1.5*width),im.height))
            part.thumbnail((226,158),Image.Resampling.LANCZOS)
            board.paste(part,(x,y+24+(204-part.height)//2))
    pen.text((12,984),"Два правых столбца показывают сетку без растительности и рисунка кожи, с одинаковым скользящим светом.",font=font(16),fill="#394241")
    board.save(output/"facial-form.jpg",quality=95)


def front_portrait(before,after,output):
    audits = [json.loads((f/"audit.json").read_bytes()) for f in (before,after)]
    board = Image.new("RGB",(1020,796),"#f7f5ee")
    pen = ImageDraw.Draw(board)
    for i,title in enumerate(("Референс","Предыдущая модель","Текущая модель")):
        pen.text((12+338*i,10),title,font=font(20),fill="#24373a")
    for key,ref,box,size,y in (("head-front","heads/front.png",(51,40,457,486),(319,351),54),
                               ("uniform-front","uniform/front.png",(76,133,435,476),(319,305),464)):
        registered(*audits,key)
        reference=open_image(REF/ref).resize(tuple(audits[0]["views"][key]["size"]),Image.Resampling.LANCZOS)
        for i,img in enumerate((reference,open_image(before/(key+".png")),open_image(after/(key+".png")))):
            board.paste(backdrop(img).crop(box).resize(size,Image.Resampling.LANCZOS),(12+338*i,y))
    pen.text((12,426),"Мундир и посадка головы",font=font(19),fill="#24373a")
    board.save(output/"portrait-and-coat.jpg",quality=94)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("before", "after", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--clay",nargs=2,type=Path,metavar=("BEFORE","AFTER"))
    options = parser.parse_args()
    main(options.before, options.after, options.output)
    front_portrait(options.before,options.after,options.output)
    if options.clay:
        face_sheet(options.before,options.after,*options.clay,options.output)
