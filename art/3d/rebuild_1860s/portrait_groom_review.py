"""Overlay the traced groom contours on head renders from review_foundation.py."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont


HERE = Path(__file__).resolve().parent
REFS = HERE.parents[1] / "source/alexander-ii-1860s/modeling/heads"
SCALP_FEATURES = ("Forelock", "Left temple", "Right temple", "Above", "Behind")
LEGEND = {
    "Forelock crest": "Силуэт передней волны",
    "Forelock skin edge": "Линия волос над лбом",
    "Right temple": "Правый висок",
    "Left temple": "Левый висок",
    "Above right ear": "Над правым ухом",
    "Above left ear": "Над левым ухом",
    "Behind right ear": "За правым ухом",
    "Behind left ear": "За левым ухом",
    "Moustache sweep right": "Завиток усов справа",
    "Moustache sweep left": "Завиток усов слева",
    "Moustache turn": "Дуга усов в профиль",
    "Chop edge": "Край бакенбарда",
    "Chop edge right": "Правый бакенбард",
    "Chop edge left": "Левый бакенбард",
}


def open_capture(path, expected_size):
    with Image.open(path) as image:
        if image.size != expected_size:
            raise ValueError(f"{path} has size {image.size}, expected {expected_size}")
        rgba = image.convert("RGBA")
    canvas = Image.new("RGB", rgba.size, "#dedfdf")
    canvas.paste(rgba, (0, 0), rgba)
    return canvas


def text_font(size):
    try:
        return ImageFont.truetype("segoeui.ttf", size)
    except OSError:
        return ImageFont.load_default(size=size)


def trace(image, line, color):
    draw = ImageDraw.Draw(image)
    points = [tuple(point) for point in line]
    draw.line(points, fill="#282322", width=5, joint="curve")
    draw.line(points, fill=color, width=2, joint="curve")
    for x, y in points:
        draw.ellipse((x-2, y-2, x+2, y+2), fill=color)


def draw_samples(image, lines, samples):
    draw = ImageDraw.Draw(image)
    pairs = [(tuple(target), tuple(actual))
             for name, feature in lines.items()
             for target, actual in zip(feature["target"], samples[name])]
    for target, actual in pairs:
        draw.line((target, actual), fill="#f0e9df", width=1)
    for _, (x, y) in pairs:
        draw.ellipse((x-2, y-2, x+2, y+2), fill="#ffffff", outline="#282322")


def load_samples(directory, report_path, landmarks, stage):
    path = report_path or directory / "groom-measurements.json"
    if report_path is None and not path.is_file():
        return {}
    try:
        report = json.loads(path.read_bytes())
        if "capture" not in report:
            raise ValueError("в отчёте нет сведений о сцене масок")
        mask = report["capture"][stage]
        audit = json.loads((directory / "audit.json").read_bytes())
        identity = ("scene", "frame", "input_sha256")
        if any(mask[key] != audit[key] for key in identity):
            raise ValueError("другой файл Blender или кадр")
        if report["landmarks_sha256"] != sha256(landmarks).hexdigest():
            raise ValueError("изменилась разметка референсов")
        points = {}
        for name, definition in json.loads(landmarks)["views"].items():
            view = f"head-{name}"
            camera = audit["views"][view]
            if any(mask["views"][view][key] != camera[key]
                   for key in ("size", "camera_world", "ortho_height_H")):
                raise ValueError(f"сменилась камера {view}")
            if sha256((directory / f"{view}.png").read_bytes()).hexdigest() != camera["image_sha256"]:
                raise ValueError(f"изменился рендер {view}")
            rows = report["registered_boundary"][name]
            points[name] = {feature: rows[feature][stage]["points"] for feature in definition["features"]}
            if any(len(line) != len(definition["features"][feature]["target"])
                   for feature, line in points[name].items()):
                raise ValueError(f"число замеров для {view} не совпадает с разметкой")
        return points
    except (OSError, KeyError, ValueError) as error:
        print(f"Замеры из {path} пропущены ({error}).", file=sys.stderr)
        return {}


def sheet(view, captures, features, output, samples):
    groups = (
        ("all", (45, 38, 470, 490), features),
        ("scalp", (65, 38, 451, 431), {
            name: feature for name, feature in features.items() if name.startswith(SCALP_FEATURES)
        }),
        ("facial", (45, 314, 455, 484), {
            name: feature for name, feature in features.items() if not name.startswith(SCALP_FEATURES)
        }),
    )
    for group, crop, lines in groups:
        width, height = crop[2]-crop[0], crop[3]-crop[1]
        size = (8+(width+8)*len(captures), height+88+(24 if samples else 0))
        board = Image.new("RGB", size, "#242728")
        draw = ImageDraw.Draw(board)
        for index, (label, image, sample) in enumerate(captures):
            x = 8 + index*(width+8)
            draw.text((x, 6), label, font=text_font(20), fill="#faf8f4")
            annotated = image.copy()
            for feature in lines.values():
                trace(annotated, feature[sample], feature["accent"])
            if index in samples:
                draw_samples(annotated, lines, samples[index])
            board.paste(annotated.crop(crop), (x, 37))

        x, y = 8, height+42
        font = text_font(15)
        for name, feature in lines.items():
            caption = LEGEND[name]
            advance = draw.textlength(caption, font=font)+25
            if x+advance > size[0]-8:
                x, y = 8, y+20
            draw.text((x, y), caption, font=font, fill=feature["accent"])
            x += advance
        if samples:
            draw.text((8, y+24), "Белые точки — граница модели. Отрезки — отклонение от референса.",
                      font=font, fill="#f3eee9")
        board.save(output / f"{view}-{group}-contours.jpg", quality=95)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--measurements", type=Path, help="Defaults to groom-measurements.json in the candidate folder")
    args = parser.parse_args()
    landmarks = (HERE / "portrait_groom_landmarks.json").read_bytes()
    data = json.loads(landmarks)
    report = args.measurements or args.candidate / "groom-measurements.json"
    samples = {
        i: load_samples(directory, report, landmarks, stage)
        for i, (directory, stage) in enumerate(((args.baseline, "before"), (args.candidate, "after")), 1)
        if report.is_file()
    }
    size = tuple(data["source_size"])
    args.output.mkdir(parents=True, exist_ok=True)
    for view, definition in data["views"].items():
        name = f"head-{view}.png"
        measured = {i: values[view] for i, values in samples.items() if view in values}
        after = "После · референс и замер модели" if 2 in measured else "После · контур референса"
        captures = (
            ("Референс и его контур", open_capture(REFS / definition["reference"], size), "target"),
            ("До · референс и замер модели" if 1 in measured else "До · контур референса",
             open_capture(args.baseline / name, size), "target"),
            (after, open_capture(args.candidate / name, size), "target"),
        )
        sheet(view, captures, definition["features"], args.output, measured)


if __name__ == "__main__":
    main()
