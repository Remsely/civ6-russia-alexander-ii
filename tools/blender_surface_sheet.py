"""Validate attached surface points and draw them on copies of comparison renders."""
from math import isfinite

from PIL import Image, ImageDraw, ImageFont, ImageOps


BACKGROUND = "#161a20"
INK = "#10151a"
PRIMARY = "#f2f5f8"
SECONDARY = "#bbc7d3"
PIN_COLORS = ("#6eefe7", "#ffd285", "#e3a5ff", "#ff9cba", "#9ccfff", "#aeea9c")
STATES = {
    "visible": "Visible",
    "occluded": "Occluded",
    "outside": "Outside frame",
    "topology_mismatch": "Different mesh topology",
}


def validate_surface_pins(data, path, frame, views):
    def require(condition, field):
        if not condition:
            raise ValueError(f"Invalid surface pins field {field!r} in {path}")

    def vector(value, size):
        return (isinstance(value, list) and len(value) == size
                and all(type(number) in (int, float) and isfinite(number) for number in value))

    def in_frame(point):
        return vector(point, 2) and all(0 <= number <= 1 for number in point)

    require(isinstance(data, dict), "root")
    require(data.get("schema_version") == 1, "schema_version")
    require(data.get("coordinate_space") == "normalized-top-left", "coordinate_space")
    require(type(data.get("frame")) is int and data["frame"] == frame, "frame")
    pins = data.get("pins")
    require(isinstance(pins, list) and pins, "pins")
    names = set()
    for pin in pins:
        require(isinstance(pin, dict), "pin")
        name = pin.get("name")
        require(isinstance(name, str) and name.strip() and name not in names, "pin name")
        require(pin.get("view") in views and in_frame(pin.get("point")), f"{name} pick")
        anchor = pin.get("anchor")
        require(isinstance(anchor, dict) and isinstance(anchor.get("object"), str) and anchor["object"],
                f"{name} attachment")
        names.add(name)
    projections = data.get("views")
    require(isinstance(projections, dict) and set(projections) == set(views), "views")
    for view, marks in projections.items():
        require(isinstance(marks, dict) and set(marks) == names, f"{view} pins")
        for name, mark in marks.items():
            field = f"{name} in {view}"
            require(isinstance(mark, dict) and {"status", "point", "blocking_object", "world"} <= mark.keys(), field)
            status, point = mark.get("status"), mark.get("point")
            blocker, world = mark.get("blocking_object"), mark.get("world")
            require(isinstance(status, str) and status in STATES, f"{field} status")
            require(blocker is None or (status == "occluded" and isinstance(blocker, str)), f"{field} blocker")
            if status == "topology_mismatch":
                require(point is None and world is None, f"{field} coordinates")
            else:
                require(vector(world, 3) and (point is None or vector(point, 2)), f"{field} coordinates")
                if status in {"visible", "occluded"}:
                    require(in_frame(point), f"{field} image coordinates")


def _pin_marker(draw, point, size, index, color, font):
    width, height = size
    x, y = (round(coordinate * (length - 1)) for coordinate, length in zip(point, size, strict=True))
    radius = 5
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=INK, width=4)
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=color, width=2)
    left = max(12, min(width - 12, x + 14))
    top = max(11, min(height - 11, y - 13))
    draw.text((left, top), str(index), fill=color, font=font, anchor="mm", stroke_width=2, stroke_fill=INK)


def _text(draw, xy, text, font, fill, width):
    line = text
    if draw.textlength(line, font=font) > width:
        while line and draw.textlength(line + "…", font=font) > width:
            line = line[:-1]
        line += "…"
    draw.text(xy, line, font=font, fill=fill)


def surface_sheet(output, views, labels, before, after, projections):
    """Draw only visible points and explain every projection below its render."""
    tile, margin, gap, label_height, status_height = 384, 20, 12, 24, 19
    before_marks, after_marks = projections
    pins = before_marks["pins"]
    if pins != after_marks["pins"]:
        raise ValueError("Surface pin attachment records differ between renders.")
    picks_height = len(pins) * status_height
    header_height = 85 + picks_height
    row_height = label_height + tile + 6 + picks_height + gap
    width = 2 * margin + 2 * tile + gap
    height = header_height + len(views) * row_height + margin - gap
    canvas = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    title = ImageFont.load_default(size=19)
    text = ImageFont.load_default(size=15)
    detail = ImageFont.load_default(size=13)
    ordered = [(pin, index, PIN_COLORS[(index - 1) % len(PIN_COLORS)])
               for index, pin in enumerate(pins, start=1)]

    draw.text((margin, 12), "Surface pins", font=title, fill=PRIMARY)
    draw.text((margin, 40), "Before picks · image coordinates measured from the upper-left corner", font=detail,
              fill=SECONDARY)
    for pin, index, color in ordered:
        x, y = pin["point"]
        description = f"{index}   {pin['name']}   ·   {pin['anchor']['object']}   ·   {labels[pin['view']]}   ·   {x:.3f}, {y:.3f}"
        _text(draw, (margin, 58 + (index - 1) * status_height), description, detail, color, width - 2 * margin)
    for col, (label, report) in enumerate(zip(("Before", "After"), projections, strict=True)):
        x = margin + col * (tile + gap)
        draw.text((x, header_height - 24), f"{label} · frame {report['frame']}", font=text, fill=PRIMARY)

    for row, view in enumerate(views):
        y = header_height + row * row_height
        draw.text((margin, y), labels[view], font=text, fill=SECONDARY)
        sides = zip((before, after), projections, strict=True)
        for col, (render, report) in enumerate(sides):
            x = margin + col * (tile + gap)
            with Image.open(render["images"][view]["path"]) as frame:
                image = ImageOps.contain(frame.convert("RGBA"), (tile, tile), Image.Resampling.LANCZOS)
            annotation = ImageDraw.Draw(image)
            for pin, index, color in ordered:
                mark = report["views"][view][pin["name"]]
                status = mark["status"]
                if status == "visible":
                    _pin_marker(annotation, mark["point"], image.size, index, color, detail)
                suffix = f" · {mark['blocking_object']}" if mark["blocking_object"] else ""
                description = f"{index}   {pin['name']} · {STATES[status]}{suffix}"
                status_y = y + label_height + tile + 7 + (index - 1) * status_height
                _text(draw, (x, status_y), description, detail, color if status == "visible" else SECONDARY, tile)
            canvas.paste(image, (x + (tile - image.width) // 2, y + label_height + (tile - image.height) // 2), image)
    canvas.save(output)
