"""Compare actual Blender captures at a common scale with the approved references."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


ROOT = Path(__file__).resolve().parents[3]
REF = ROOT / "art/source/alexander-ii-1860s/modeling"
BLUE = "#00788a"
BG = "#e7e4de"
INK = "#2d3032"


def font(size):
    for candidate in ("C:/Windows/Fonts/segoeui.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def tile(image, size):
    result = Image.new("RGB", size, BG)
    img = image.convert("RGBA")
    img.thumbnail(size, Image.Resampling.LANCZOS)
    position = ((size[0] - img.width) // 2, (size[1] - img.height) // 2)
    result.paste(img, position, img)
    return result


def registered(before, after, name):
    if before["views"][name]["camera_world"] != after["views"][name]["camera_world"]:
        raise ValueError(f"Camera mismatch: {name}")
    for field in ("ortho_height_H", "size"):
        if before["views"][name][field] != after["views"][name][field]:
            raise ValueError(f"Camera mismatch: {name} {field}")


def board(baseline, current, label, rows, metadata):
    size = (216, 320) if label == "body" else (242, 320)
    gap, left = 12, 17
    image = Image.new("RGB", (left * 2 + 4 * size[0] + 3 * gap, 51 + len(rows) * (size[1] + 40)), "#f8f6f1")
    draw = ImageDraw.Draw(image)
    for i, heading in enumerate(("Референс", "Исходная база", "Новая форма", "Контур новой формы")):
        draw.text((left + i * (size[0] + gap), 12), heading, font=font(19), fill=INK)
    for row, (name, source, title, aligned) in enumerate(rows):
        registered(*metadata, name)
        before = Image.open(baseline / (name + ".png")).convert("RGBA")
        after = Image.open(current / (name + ".png")).convert("RGBA")
        ref = Image.open(REF / source).convert("RGB").resize(after.size, Image.Resampling.LANCZOS)
        alpha = after.getchannel("A").point(lambda p: 255 if p >= 128 else 0)
        outline = ImageChops.subtract(alpha.filter(ImageFilter.MaxFilter(5)), alpha.filter(ImageFilter.MinFilter(3)))
        fourth = ref.copy()
        if aligned:
            fourth.paste(BLUE, (0, 0, *fourth.size), outline)
        else:
            # Independent three-quarter art has no calibrated projection.
            fourth.paste(BG, (0, 0, *fourth.size))
            note = ImageDraw.Draw(fourth)
            note.multiline_text((24, after.height//2 - 45), "Независимый ракурс\nдля оценки объёма.\nНаложение не строится.", fill=INK, font=font(24), spacing=9)
        y = 46 + row * (size[1] + 40)
        draw.text((left, y), title, font=font(16), fill=INK)
        for i, item in enumerate((ref, before, after, fourth)):
            image.paste(tile(item, size), (left + i * (size[0] + gap), y + 26))
    image.save(current / (label + "-comparison.jpg"), quality=92)


def extra_views(current):
    views = (("body-front", "Анфас"), ("body-three-quarter", "Три четверти"), ("body-left", "Левый профиль"), ("body-back", "Спина"),
             ("head-front", "Анфас"), ("head-below", "Снизу"), ("head-left", "Левый профиль"), ("head-back", "Затылок"))
    size = (200, 280)
    sheet = Image.new("RGB", (4 * 212 + 12, 2 * 323), "#f8f6f1")
    draw = ImageDraw.Draw(sheet)
    for i, (name, caption) in enumerate(views):
        x, y = 12 + (i % 4) * 212, 12 + (i // 4) * 323
        draw.text((x, y), caption, font=font(17), fill=INK)
        sheet.paste(tile(Image.open(current / (name + ".png")), size), (x, y + 26))
    sheet.save(current / "turnaround.jpg", quality=92)


def skin_study(current):
    ref = Image.open(REF / "heads/under-hair-reconstruction.png")
    cell = ref.width // 4
    size = (238, 318)
    sheet = Image.new("RGB", (1012, 398), "#f8f6f1")
    draw = ImageDraw.Draw(sheet)
    draw.text((14, 10), "Форма лица под усами и бакенбардами", font=font(21), fill=INK)
    items = (("Эскиз · анфас", ref.crop((cell, 0, cell * 2, ref.height))),
             ("Модель · анфас", Image.open(current / "head-front.png")),
             ("Эскиз · профиль", ref.crop((3 * cell, 0, ref.width, ref.height))),
             ("Модель · профиль", Image.open(current / "head-right.png")))
    for i, (title, frame) in enumerate(items):
        x = 14 + 250 * i
        draw.text((x, 45), title, font=font(16), fill=INK)
        sheet.paste(tile(frame, size), (x, 70))
    sheet.save(current / "skin-study.jpg", quality=93)


def section_sheet(metadata, current):
    sheet = Image.new("RGB", (960, 610), "#f8f6f1")
    draw = ImageDraw.Draw(sheet)
    draw.text((18, 10), "Сечения поверхности в нейтральной позе", font=font(22), fill=INK)
    draw.text((18, 44), "Серый — исходная база", font=font(16), fill="#777777")
    draw.text((245, 44), "Бирюзовый — новая форма", font=font(16), fill=BLUE)
    cuts = (("head_midline", "Средняя линия лица"), ("cheek_right", "Правая щека"), ("jaw", "Челюсть"),
            ("chest", "Грудная клетка и руки"), ("waist", "Талия и руки"), ("hips", "Таз и руки"))
    for i, (name, label) in enumerate(cuts):
        x, y = 16 + (i % 3) * 316, 84 + (i // 3) * 260
        draw.text((x, y), label, font=font(17), fill=INK)
        groups = [d["sections_H"][name] for d in metadata]
        points = [p for segments in groups for segment in segments for p in segment]
        xmin, xmax = min(p[0] for p in points), max(p[0] for p in points)
        ymin, ymax = min(p[1] for p in points), max(p[1] for p in points)
        scale = min(286 / (xmax - xmin), 201 / (ymax - ymin))
        cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
        for segments, color in zip(groups, ("#99948d", BLUE)):
            for segment in segments:
                line = [(x + 148 + (p[0] - cx) * scale, y + 128 - (p[1] - cy) * scale) for p in segment]
                draw.line(line, fill=color, width=2)
    sheet.save(current / "sections.jpg", quality=93)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline", type=Path)
    ap.add_argument("candidate", type=Path)
    ap.add_argument("--repeat", type=Path, help="Independent capture of a subset of the same final cameras")
    args = ap.parse_args()
    metadata = [json.loads((d / "audit.json").read_text(encoding="utf-8")) for d in (args.baseline, args.candidate)]
    if metadata[0]["topology"]["topology_sha256"] != metadata[1]["topology"]["topology_sha256"]:
        raise ValueError("Anatomical mesh connectivity changed; inspect before publishing this comparison")
    topo = metadata[1]["topology"]
    if topo["components_by_size"] != [topo["vertices"]] or any(topo[field] for field in (
        "boundary_edges", "edges_with_more_than_two_faces", "zero_length_edges", "zero_area_faces",
    )):
        raise ValueError("Check the continuity and integrity of the anatomical cage")
    if metadata[1]["evaluated_self_intersections"]:
        raise ValueError(f"Final surface intersects itself: {metadata[1]['intersection_regions_H']}")
    for name, eye in metadata[1]["eyes"].items():
        if eye["inward_faces"] or not eye["visible_front_pixels"]:
            raise ValueError(f"Inspect {name}: {eye}")
    if args.repeat:
        repeated = json.loads((args.repeat / "audit.json").read_text(encoding="utf-8"))
        if repeated["input_sha256"] != metadata[1]["input_sha256"]:
            raise ValueError("Repeatability check used a different scene file")
        for name in repeated["views"]:
            registered(metadata[1], repeated, name)
            a, b = (Image.open(d / (name + ".png")).convert("RGBA") for d in (args.candidate, args.repeat))
            if a.tobytes() != b.tobytes():
                raise ValueError(f"Repeated capture changed: {name}")
            print(f"Repeatable camera and RGBA pixels: {name}")
    board(args.baseline, args.candidate, "body", (
        ("body-front", "body/front.png", "Анфас", True),
        ("body-right", "body/profile.png", "Правый профиль · положение руки различается на референсах", True),
        ("body-back", "body/back.png", "Спина", True)), metadata)
    board(args.baseline, args.candidate, "head", (
        ("head-front", "heads/front.png", "Анфас", True),
        ("head-right", "heads/profile-nose-right.png", "Правый профиль", True),
        ("head-three-quarter", "heads/three-quarter.png", "Три четверти · контрольный ракурс", False)), metadata)
    extra_views(args.candidate)
    skin_study(args.candidate)
    section_sheet(metadata, args.candidate)


if __name__ == "__main__":
    main()
