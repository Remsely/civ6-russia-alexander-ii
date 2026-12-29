"""Build the comparison and animation directly from captures of the saved portrait."""
import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from comparison_sheets import BLUE, INK, REF, font, registered, tile


def load(path):
    with Image.open(path) as image:
        return image.convert("RGBA")


def comparison(before, after, previous_label, filename="portrait-comparison.jpg"):
    metadata = [json.loads((folder / "audit.json").read_text(encoding="utf-8")) for folder in (before, after)]
    if metadata[0]["topology"]["topology_sha256"] != metadata[1]["topology"]["topology_sha256"]:
        raise ValueError("The underlying cages have different topology")
    rows = (("Анфас", "head-front", "front.png"), ("Правый профиль", "head-right", "profile-nose-right.png"),
            ("Левый профиль", "head-left", "profile-nose-left.png"), ("Затылок", "head-back", "back.png"))
    sheet = Image.new("RGB", (1104, 44 + len(rows)*333), "#faf8f4")
    draw = ImageDraw.Draw(sheet)
    for x, title in zip((14, 286, 558, 830), ("Референс", previous_label, "Портрет", "Контур на референсе")):
        draw.text((x, 9), title, font=font(21), fill=INK)
    for i, (label, name, reference_name) in enumerate(rows):
        registered(*metadata, name)
        ref = load(REF / "heads" / reference_name)
        first, current = (load(folder / (name + ".png")) for folder in (before, after))
        if not ref.size == first.size == current.size:
            raise ValueError(f"Registered captures have different dimensions: {name}")
        mask = current.getchannel("A").point(lambda v: 255 if v >= 128 else 0)
        line = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(5)), mask.filter(ImageFilter.MinFilter(3)))
        contour = ref.copy()
        contour.paste(BLUE, (0, 0, *ref.size), line)
        y = 44 + i*333
        draw.text((14, y), label, font=font(15), fill=INK)
        for x, image in zip((14, 286, 558, 830), (ref, first, current, contour)):
            sheet.paste(tile(image, (258, 300)), (x, y + 24))
    sheet.save(after/filename, quality=93)


def uniform_sheet(after):
    uniforms = (("front","Анфас"),("right","Правый профиль"),("left","Левый профиль"),("back","Спина"))
    sheet = Image.new("RGB", (4*229+12, 2*345+45), "#faf8f4")
    draw = ImageDraw.Draw(sheet)
    for i,(side,label) in enumerate(uniforms):
        name = "uniform-"+side
        image = load(after/(name+".png"))
        ref = load(REF/"uniform"/(side+".png")).resize(image.size,Image.Resampling.LANCZOS)
        x=12+i*229
        draw.text((x,9),label,font=font(18),fill=INK)
        sheet.paste(tile(ref,(216,327)),(x,36))
        sheet.paste(tile(image,(216,327)),(x,377))
    sheet.save(after/"uniform-comparison.jpg",quality=94)


def figure_guides(before, after):
    """Show raw registered figures alongside the independently measured silhouettes."""
    reports = [json.loads((folder/"audit.json").read_text(encoding="utf-8"))
               for folder in (before,after)]
    rows = (("front","Анфас"),("right","Правый профиль"),
            ("back","Со спины"),("left","Левый профиль"))
    sheet = Image.new("RGB",(1048,52+4*390),"#faf8f4")
    draw = ImageDraw.Draw(sheet)
    for x,title in zip((15,275,535,795),("Референс","До правки","После правки","Наложение")):
        draw.text((x,8),title,font=font(21),fill=INK)
    draw.text((15,40),"На наложении золотая линия показывает референс, бирюзовая — внешний край модели.",font=font(15),fill=INK)
    for i,(side,label) in enumerate(rows):
        name="uniform-"+side
        registered(*reports,name)
        paths = (REF/"uniform"/(side+".png"),before/(name+".png"),after/(name+".png"),
                 after/"figure"/(side+"-overlay.png"))
        y=69+i*385
        draw.text((15,y),label,font=font(16),fill=INK)
        for x,path in zip((15,275,535,795),paths):
            sheet.paste(tile(load(path),(236,355)),(x,y+23))
    sheet.save(after/"figure-guides.jpg",quality=94)


def facial_details(before, after):
    """Compare identical image windows on the registered head planes."""
    reports = [json.loads((folder/"audit.json").read_text(encoding="utf-8")) for folder in (before, after)]
    sheet = Image.new("RGB",(990,1024),"#faf8f4")
    draw = ImageDraw.Draw(sheet)
    for x, title in zip((14,340,666),("Референс","До","После")):
        draw.text((x,10),title,font=font(24),fill=INK)
    rows = (
        ("Веки, брови и переносица", "head-front", "front.png", (143,222,369,304), 48, 126),
        ("Крылья носа и завиток усов", "head-front", "front.png", (109,316,403,442), 211, 152),
        ("Нижняя дуга подбородка", "head-right", "profile-nose-right.png", (285,383,453,504), 404, 208),
        ("Волна над лбом", "head-front", "front.png", (70,38,412,181), 655, 132),
        ("Веко и щека в левом профиле", "head-left", "profile-nose-left.png", (66,236,282,341), 829, 148),
    )
    for label,view,reference,box,y,height in rows:
        registered(*reports,view)
        draw.text((14,y),label,font=font(18),fill=INK)
        for x, path in zip((14,340,666),(REF/"heads"/reference,before/(view+".png"),after/(view+".png"))):
            crop = load(path).crop(box)
            scale = min(310/crop.width,height/crop.height)
            enlarged = crop.resize((round(crop.width*scale),round(crop.height*scale)),Image.Resampling.LANCZOS)
            tile_image = Image.new("RGBA",(310,height), "#e7e4de")
            tile_image.alpha_composite(enlarged,((310-enlarged.width)//2,(height-enlarged.height)//2))
            sheet.paste(tile_image.convert("RGB"),(x,y+29))
    sheet.save(after/"portrait-details.jpg",quality=95)


def motion(frames, filename, expression_sheet, source_hash):
    paths = sorted(frames.glob("frame-*.png"))
    numbers = [int(path.stem.split("-")[-1]) for path in paths]
    if numbers != list(range(1, 144, 2)) + [144]:
        raise ValueError("Incomplete render of the 144-frame action")
    manifest = json.loads((frames/"capture.json").read_text(encoding="utf-8"))
    if manifest["source_sha256"] != source_hash or manifest["frames"] != numbers:
        raise ValueError("Animation and registered stills must come from the same saved scene")
    colors = Image.new("RGB", (128 * 6, 128))
    sample = (1, 11, 23, 35, 69, 81)
    for i, n in enumerate(sample):
        colors.paste(load(paths[numbers.index(n)]).convert("RGB").resize((128, 128)), (i*128, 0))
    palette = colors.quantize(colors=256)
    seq = [load(path).convert("RGB").quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG) for path in paths]
    # GIF timestamps are integer centiseconds. Round cumulative time to avoid drift.
    ticks = [round((n-1)*100/24) for n in numbers] + [round(144*100/24)]
    durations = [10*(t-s) for s, t in zip(ticks, ticks[1:])]
    seq[0].save(frames/filename, save_all=True, append_images=seq[1:], duration=durations,
                loop=0, optimize=False, disposal=1)
    if not expression_sheet:
        return
    sheet = Image.new("RGB", (3*273+14, 2*334), "#faf8f4")
    draw = ImageDraw.Draw(sheet)
    for i,(n,label) in enumerate(((1,"Покой"),(11,"Моргание"),(35,"Довольное лицо"),(69,"Строгое лицо"),
                                 (109,"Раскрытие · А"),(127,"Округление · О"))):
        x, y = 14 + i%3*273, i//3*334
        draw.text((x,y+10), label, font=font(20), fill=INK)
        sheet.paste(tile(load(paths[numbers.index(n)]), (258, 282)), (x,y+42))
    sheet.save(frames/"expressions.jpg", quality=94)


def full_rate_movie(folders, target, ffmpeg, source_hash):
    by_frame = {}
    for folder in folders:
        manifest = json.loads((folder/"capture.json").read_text(encoding="utf-8"))
        if manifest["scene"] != "PORTRAIT" or manifest["source_sha256"] != source_hash:
            raise ValueError("All movie frames must come from the saved portrait")
        for frame in manifest["frames"]:
            if frame in by_frame:
                raise ValueError(f"Duplicate movie frame {frame}")
            by_frame[frame] = folder/f"frame-{frame:03}.png"
    if sorted(by_frame) != list(range(1,145)):
        raise ValueError("The movie requires all 144 original frames")
    data = b"".join(by_frame[frame].read_bytes() for frame in sorted(by_frame))
    subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-y","-f","image2pipe",
                    "-framerate","24","-vcodec","png","-i","pipe:0","-c:v","libx264",
                    "-pix_fmt","yuv420p","-crf","17","-movflags","+faststart",str(target)],
                   input=data,check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--frames", type=Path)
    parser.add_argument("--audience-frames", type=Path)
    parser.add_argument("--even-frames",type=Path,help="Even portrait frames for the 24 fps MP4")
    parser.add_argument("--ffmpeg",default="ffmpeg")
    parser.add_argument("--before-label", default="Основа")
    parser.add_argument("--iteration",type=Path,help="Registered captures of the previous dressed model")
    args = parser.parse_args()
    if args.even_frames and not args.frames:
        parser.error("--even-frames requires --frames")
    comparison(args.before, args.after, args.before_label)
    uniform_sheet(args.after)
    if args.iteration:
        comparison(args.iteration,args.after,"До правок","iteration-comparison.jpg")
        facial_details(args.iteration,args.after)
        if (args.after/"figure"/"front-overlay.png").exists():
            figure_guides(args.iteration,args.after)
    source_hash = json.loads((args.after/"audit.json").read_text(encoding="utf-8"))["input_sha256"]
    if args.frames:
        motion(args.frames,"portrait-motion.gif",True,source_hash)
    if args.audience_frames:
        motion(args.audience_frames,"audience-motion.gif",False,source_hash)
    if args.even_frames:
        full_rate_movie((args.frames,args.even_frames),args.frames/"portrait-24fps.mp4",args.ffmpeg,source_hash)
