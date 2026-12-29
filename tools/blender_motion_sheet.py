"""Lay out paired animation frames without changing the clean renders."""
from itertools import groupby

from PIL import Image, ImageDraw, ImageFont, ImageOps


GROUP_LABELS = {"blink": "Blink", "speech": "Speech", "expression": "Expressions", "holdout": "Held-out review"}
BACKGROUND = "#161a20"
INK = "#f2f5f8"
SECONDARY = "#bbc7d3"
BEFORE = "#77dceb"
AFTER = "#ffc087"
TILE = 288
MARGIN = 20
SIDE_LABEL = 78
GAP = 12
GROUP_HEADING = 43
PHASE_HEADING = 48
FRAME_HEADING = 23
STRIP_HEIGHT = PHASE_HEADING + 2 * (FRAME_HEADING + TILE) + 2 * GAP


def _draw_label(draw, text, xy, font, color):
    if draw.textlength(text, font=font) > TILE:
        while draw.textlength(text + "…", font=font) > TILE:
            text = text[:-1]
        text += "…"
    draw.text(xy, text, fill=color, font=font)


def motion_sheet(out, shots, before, after, labels):
    """Draw shot columns in order, with the two scenes vertically aligned."""
    if not shots:
        raise ValueError("Motion review requires at least one shot")
    groups = []
    for group, items in groupby(shots, key=lambda shot: shot["group"]):
        group_shots = list(items)
        strips = [group_shots[index:index + 4] for index in range(0, len(group_shots), 4)]
        groups.append((group, strips))

    columns = max(len(strip) for _, strips in groups for strip in strips)
    width = 2 * MARGIN + SIDE_LABEL + columns * TILE + (columns - 1) * GAP
    height = 2 * MARGIN + sum(GROUP_HEADING + len(strips) * STRIP_HEIGHT for _, strips in groups) - GAP
    sheet = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    title = ImageFont.load_default(size=25)
    phase = ImageFont.load_default(size=18)
    detail = ImageFont.load_default(size=14)

    y = MARGIN
    for group, strips in groups:
        draw.text((MARGIN, y), GROUP_LABELS.get(group, group), fill=INK, font=title)
        y += GROUP_HEADING
        for strip in strips:
            for column, shot in enumerate(strip):
                x = MARGIN + SIDE_LABEL + column * (TILE + GAP)
                _draw_label(draw, shot["label"], (x, y), phase, INK)
                _draw_label(draw, labels.get(shot["view"], shot["view"]), (x, y + 24), detail, SECONDARY)
            y += PHASE_HEADING
            for side, records, color in (("before", before, BEFORE), ("after", after, AFTER)):
                draw.text((MARGIN, y), side.title(), fill=color, font=phase)
                for column, shot in enumerate(strip):
                    x = MARGIN + SIDE_LABEL + column * (TILE + GAP)
                    frame = shot[f"{side}_frame"]
                    draw.text((x, y + 1), f"Frame {frame}", fill=color, font=detail)
                    with Image.open(records[shot["id"]]["path"]) as source:
                        image = ImageOps.contain(source.convert("RGBA"), (TILE, TILE), Image.Resampling.LANCZOS)
                    x += (TILE - image.width) // 2
                    image_top = y + FRAME_HEADING + (TILE - image.height) // 2
                    sheet.paste(image, (x, image_top), image)
                y += FRAME_HEADING + TILE + GAP
    sheet.save(out)
