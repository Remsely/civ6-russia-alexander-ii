"""Validate section reports and compare their contours in millimeters."""
from math import isfinite

from PIL import Image, ImageChops, ImageDraw, ImageFont


AXES = {
    "left": "Toward Alexander’s left",
    "forward": "Toward the face",
    "up": "Height from the eye midpoint",
}
SECTION_FIELDS = ("normal", "offset_mm", "axes", "window_mm", "title")
SCALE = 2
BEFORE = "#60d9ed"
AFTER = "#ffa859"
OVERLAP = "#f3f4ff"


def validate_sections(data, path, frame):
    def require(condition, field):
        if not condition:
            raise ValueError(f"Invalid section field {field!r} in {path}")

    def number(value):
        return type(value) in (int, float) and isfinite(value)

    def vector(value, length):
        return isinstance(value, list) and len(value) == length and all(map(number, value))

    require(data.get("schema_version") == 1, "schema_version")
    require(data.get("mesh") == "Head", "mesh")
    require(data.get("frame") == frame, "frame")
    scale = data.get("world_scale")
    require(number(scale) and scale > 0, "world_scale")
    basis = data.get("basis")
    require(isinstance(basis, dict) and all(vector(basis.get(axis), 3) for axis in ("origin", *AXES)), "basis")
    sections = data.get("sections")
    require(isinstance(sections, dict) and sections, "sections")
    for name, section in sections.items():
        require(isinstance(section, dict), name)
        axes = section.get("axes")
        require(isinstance(axes, list) and len(axes) == 2
                and all(isinstance(axis, str) for axis in axes)
                and isinstance(section.get("normal"), str)
                and set([section["normal"], *axes]) == set(AXES), f"{name}.axes")
        require(number(section.get("offset_mm")), f"{name}.offset_mm")
        window = section.get("window_mm")
        require(isinstance(window, list) and len(window) == 2
                and all(vector(axis, 2) and axis[0] < axis[1] for axis in window), f"{name}.window_mm")
        segments = section.get("segments_mm")
        require(isinstance(segments, list) and segments
                and all(isinstance(line, list) and len(line) == 2 and all(vector(v, 2) for v in line)
                        for line in segments), f"{name}.segments_mm")
        require(isinstance(section.get("title"), str) and bool(section["title"]), f"{name}.title")


def draw_section(before, after, font):
    (xmin, xmax), (ymin, ymax) = before["window_mm"]
    width, height = round((xmax - xmin) * SCALE) + 1, round((ymax - ymin) * SCALE) + 1
    plot = Image.new("RGB", (width, height), "#181d26")
    draw = ImageDraw.Draw(plot)

    def pixel(point):
        x, y = point
        return round((x - xmin) * SCALE), round((ymax - y) * SCALE)

    for x in range(-200, 201, 20):
        if xmin < x < xmax:
            px, _ = pixel((x, 0))
            draw.line((px, 0, px, height), fill="#657385" if x == 0 else "#333d4b")
            if 15 <= px <= width - 15:
                draw.text((px, height - 4), str(x), fill="#b3c0cf", font=font, anchor="ms")
    for y in range(-200, 201, 20):
        if ymin < y < ymax:
            _, py = pixel((0, y))
            draw.line((0, py, width, py), fill="#657385" if y == 0 else "#333d4b")
            if 12 <= py <= height - 8:
                draw.text((3, py - 3), str(y), fill="#b3c0cf", font=font, anchor="ls")

    masks = []
    for section, color in ((before, BEFORE), (after, AFTER)):
        mask = Image.new("L", plot.size)
        lines = ImageDraw.Draw(mask)
        for segment in section["segments_mm"]:
            lines.line(tuple(map(pixel, segment)), fill=255, width=2)
        plot.paste(color, (0, 0, width, height), mask)
        masks.append(mask)
    plot.paste(OVERLAP, (0, 0, width, height), ImageChops.multiply(*masks))
    draw.rectangle((0, 0, width - 1, height - 1), outline="#566373")
    return plot


def describe_plane(plane):
    distance = plane["offset_mm"]
    axis = plane["normal"]
    if distance == 0:
        return "At the baseline midline"
    direction = {
        "left": ("left of", "right of"),
        "up": ("above", "below"),
        "forward": ("in front of", "behind"),
    }
    side = direction[axis][distance < 0]
    return f"{abs(distance):g} mm {side} the baseline eye midpoint"


def sections_sheet(output, before_data, after_data):
    sections = before_data["sections"]
    after = after_data["sections"]
    if (before_data["basis"] != after_data["basis"] or before_data["world_scale"] != after_data["world_scale"]
            or sections.keys() != after.keys()):
        raise ValueError("Before and after must share the baseline section coordinates.")
    panels = []
    for name, section in sections.items():
        if any(section[field] != after[name][field] for field in SECTION_FIELDS):
            raise ValueError(f"Before and after use different settings for section {name!r}.")
        panels.append((section, after[name]))

    title = ImageFont.load_default(size=24)
    heading = ImageFont.load_default(size=19)
    regular = ImageFont.load_default(size=15)
    tick = ImageFont.load_default(size=12)
    margin, panel_width, gap = 22, 534, 16
    width = 2 * margin + 2 * panel_width + gap
    rows = [panels[index:index + 2] for index in range(0, len(panels), 2)]
    plots = [[draw_section(a, b, tick) for a, b in row] for row in rows]
    row_heights = [max(image.height for image in row) + 122 for row in plots]
    canvas = Image.new("RGB", (width, 132 + sum(row_heights)), "#161a20")
    draw = ImageDraw.Draw(canvas)
    draw.text((margin, 14), "Head mesh sections", fill="#ecf1f8", font=title)
    draw.text((margin, 47), f"Before · frame {before_data['frame']}    After · frame {after_data['frame']}",
              fill="#b5c2d1", font=regular)
    for x, label, color in ((22, "Before", BEFORE), (129, "After", AFTER), (221, "Coincident traces", OVERLAP)):
        draw.line((x, 80, x + 17, 80), fill=color, width=2)
        draw.text((x + 23, 80), label, fill=color, font=regular, anchor="lm")
    draw.text((width - margin, 80), "Same scale across panels · millimeters",
              fill="#b5c2d1", font=regular, anchor="rm")
    top = 103
    for panels_row, plot_row, row_height in zip(rows, plots, row_heights, strict=True):
        for col, ((section, _), plot) in enumerate(zip(panels_row, plot_row, strict=True)):
            x = margin + col * (panel_width + gap)
            draw.rectangle((x, top, x + panel_width, top + row_height - 15), fill="#222831")
            draw.text((x + 14, top + 10), section["title"], fill="#ecf1f8", font=heading)
            draw.text((x + 14, top + 36), describe_plane(section), fill="#c3cfdb", font=regular)
            axis_x, axis_y = section["axes"]
            plot_left = x + (panel_width - plot.width) // 2
            draw.text((plot_left, top + 62), f"Y · {AXES[axis_y]}", fill="#b5c2d1", font=regular)
            canvas.paste(plot, (plot_left, top + 82))
            draw.text((plot_left + plot.width, top + 89 + plot.height), f"X · {AXES[axis_x]}",
                      fill="#b5c2d1", font=regular, anchor="ra")
        top += row_height
    draw.text((margin, top), "Cropped to the facial region. Fused facial hair and surface folds appear in the cuts.",
              fill="#b5c2d1", font=regular)
    canvas.save(output)
