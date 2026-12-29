"""Compare the photographed skin folds against fixed Blender camera captures."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from comparison_sheets import INK, REF, font, registered


TRACES = json.loads(Path(__file__).with_name("portrait_age_landmarks.json").read_text())
FOREHEAD = TRACES["frontalis"]
PAD = TRACES["lower_pad_from_midline"]


def mirror_paths(path):
    return tuple(tuple((256+sign*x,y) for x,y in path) for sign in (-1,1))


def guide(draw, points, box, scale, xy):
    positions = [((x-box[0])*scale+xy[0],(y-box[1])*scale+xy[1]) for x,y in points]
    draw.line(positions,fill=(100,236,226,202),width=2,joint="curve")
    for x,y in positions[::3]:
        draw.ellipse((x-1.8,y-1.8,x+1.8,y+1.8),fill=(240,255,252,230))


def lower_lid_contrast(image_path):
    """Measure the breadth of the lid shadow relative to its own local trough."""
    with Image.open(image_path) as image:
        srgb = np.asarray(image.convert("RGB"), dtype=np.float32)/255
    linear = np.where(srgb < .04045, srgb/12.92, ((srgb+.055)/1.055)**2.4)
    luminance = linear @ (.2126,.7152,.0722)
    kernel = np.exp(-.5*np.arange(-3,4)**2)
    columns = []
    for x in (188,195,318,325):
        profile = np.log(luminance[:,x-2:x+3]+.001).mean(axis=1)
        profile = np.convolve(profile,kernel/kernel.sum(),mode="same")
        shadow = profile[299:304].mean()-profile
        peak = shadow[287:295].max()
        if peak <= 0:
            raise ValueError(f"Missing infraorbital shadow at column {x} in {image_path}")
        columns.append(shadow[278:298]/peak)
    return np.mean(columns,axis=0)


def main(before, after):
    reports = [json.loads((p/"audit.json").read_text(encoding="utf-8")) for p in (before,after)]
    sheet = Image.new("RGB",(1122,1110),"#faf8f4")
    pen = ImageDraw.Draw(sheet)
    for x,label in zip((16,385,754),("Референс","До правки","После правки")):
        pen.text((x,10),label,font=font(23),fill=INK)
    pen.text((16,48),"Бирюзовые линии повторяют складки референса. В каждой строке масштаб и положение одинаковы.",font=font(17),fill=INK)
    rows = (
        ("Лоб в анфас","head-front","front.png",(136,148,373,228),FOREHEAD),
        ("Переход нижнего века в щёку","head-front","front.png",(143,269,367,312),mirror_paths(PAD)),
        ("Наружный угол глаза в профиль","head-right","profile-nose-right.png",(280,238,389,319),(
            ((303,257),(317,265),(330,272),(341,272),(354,268)),
            ((303,280),(316,280),(329,276),(340,273)),
            ((318,306),(327,292),(339,282),(353,281),(367,282)))),
    )
    for idx,(name,view,source,box,paths) in enumerate(rows):
        registered(*reports,view)
        iy=(90,358,559)[idx]
        pen.text((16,iy),name,font=font(18),fill=INK)
        for ix,p in enumerate((REF/"heads"/source,before/(view+".png"),after/(view+".png"))):
            with Image.open(p) as im:
                crop = im.convert("RGB").crop(box)
            scale = min(352/crop.width,(160 if idx==2 else 120)/crop.height)
            crop = crop.resize((round(crop.width*scale),round(crop.height*scale)),Image.Resampling.LANCZOS)
            origin = ((16,385,754)[ix],iy+29)
            sheet.paste(crop,origin)
            marked = crop.convert("RGBA")
            overlay = Image.new("RGBA",marked.size)
            draw = ImageDraw.Draw(overlay)
            for path in paths:
                guide(draw,path,box,scale,(0,0))
            marked.alpha_composite(overlay)
            sheet.paste(marked,(origin[0],origin[1]+crop.height+4))
    pen.text((16,931),"Как свет ложится на объём под нижним веком",font=font(18),fill=INK)
    pen.text((16,960),"Четыре сечения под глазами. За единицу принята самая глубокая местная тень каждого сечения.",font=font(15),fill=INK)
    for left,path in zip((16,385,754),(REF/"heads/front.png",before/"head-front.png",after/"head-front.png")):
        curve = lower_lid_contrast(path)
        for level in (0,.5,1):
            yy = 1065-60*level
            pen.line((left+18,yy,left+349,yy),fill="#d1cdca")
            pen.text((left,yy-9),str(int(level)) if level != .5 else "½",font=font(12),fill=INK)
        points = [(left+20+i*17.2,1065-float(value)*60) for i,value in enumerate(curve)]
        pen.line(points,fill="#087b81",width=3,joint="curve")
        pen.text((left+18,1079),"278",font=font(13),fill=INK)
        pen.text((left+73,1079),"Строка фронтального снимка",font=font(13),fill=INK)
        pen.text((left+323,1079),"297",font=font(13),fill=INK)
    sheet.save(after/"age-guides.jpg",quality=95)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before",type=Path)
    parser.add_argument("after",type=Path)
    args=parser.parse_args()
    main(args.before,args.after)
