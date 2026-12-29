"""Check projected head guides and draw them on copies of comparison renders."""
from math import hypot, isfinite

from PIL import Image, ImageDraw, ImageFont, ImageOps


MIDLINE = "#5de4dc"
EYE_LEVEL = "#ffc77d"
DEPTH = "#c3a4fb"
INK = "#10151a"
FRONT_VIEWS = {"front", "eyes", "mouth"}
PROFILE_VIEWS = {"profile", "opposite"}
OBLIQUE_VIEWS = {"portrait", "threequarter", "scene-front", "eyes-angle", "eyes-opposite", "mouth-angle"}


def validate_projection(guides, path, frame, projection):
    def point(value):
        return (isinstance(value, list) and len(value) == 2
                and all(type(number) in (int, float) and isfinite(number) for number in value))

    def points(values, count):
        return isinstance(values, list) and len(values) == count and all(map(point, values))

    def require(condition, field):
        if not condition:
            raise ValueError(f"Invalid head guides field {field!r} in {path}")

    require(guides.get("schema_version") == 1, "schema_version")
    require(guides.get("coordinate_space") == "normalized-top-left", "coordinate_space")
    require(guides.get("frame") == frame, "frame")
    require(projection in {"ORTHO", "PERSP"} and guides.get("projection") == projection, "projection")
    require(point(guides.get("origin")), "origin")
    scale = guides.get("world_scale")
    require(type(scale) in (int, float) and isfinite(scale) and scale > 0, "world_scale")
    for field, count in (("vertical", 2), ("left_right", 2), ("depth", 2), ("sagittal_plane", 4)):
        require(points(guides.get(field), count), field)
    ticks = guides.get("depth_ticks")
    require(isinstance(ticks, list) and ticks and all(points(tick, 2) for tick in ticks), "depth_ticks")
    eyes = guides.get("eyes")
    require(isinstance(eyes, dict) and set(eyes) == {"eye_l", "eye_r"}
            and all(map(point, eyes.values())), "eyes")


def annotate(image, guides, view, font):
    """Draw normalized geometry in the image rectangle; drawing clips at its edges."""
    width, height = image.size

    def pixel(point):
        return round(point[0] * width), round(point[1] * height)

    plane = Image.new("RGBA", image.size)
    if view in OBLIQUE_VIEWS:
        ImageDraw.Draw(plane).polygon([pixel(point) for point in guides["sagittal_plane"]],
                                     fill=(93, 228, 220, 30), outline=(93, 228, 220, 105))
    result = Image.alpha_composite(image, plane)
    draw = ImageDraw.Draw(result)

    def line(segment, color, weight=2):
        a, b = map(pixel, segment)
        if hypot(b[0] - a[0], b[1] - a[1]) >= 5:
            draw.line((a, b), fill=INK, width=weight + 2)
            draw.line((a, b), fill=color, width=weight)

    def dot(point, color):
        x, y = pixel(point)
        draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=color, outline=INK)

    def label(point, text, color, delta=(0, 12), clamp=False):
        x, y = pixel(point)
        if not (0 <= x < width and 0 <= y < height) and not clamp:
            return
        text_left = max(24, min(width - 24, x + delta[0]))
        text_top = max(9, min(height - 9, y + delta[1]))
        draw.text((text_left, text_top), text, font=font, anchor="mm",
                  fill=color, stroke_fill=INK, stroke_width=2)

    line(guides["vertical"], MIDLINE)
    if view in PROFILE_VIEWS:
        line(guides["depth"], DEPTH)
        for tick in guides["depth_ticks"]:
            line(tick, DEPTH, 1)
        for end, text in zip(guides["depth"], ("BACK", "FRONT"), strict=True):
            label(end, text, DEPTH, delta=(0, -12), clamp=True)
        dot(guides["origin"], MIDLINE)
    elif view != "back":
        line(guides["left_right"], EYE_LEVEL)
        if view in OBLIQUE_VIEWS:
            line(guides["depth"], DEPTH)
        for key, eye in guides["eyes"].items():
            dot(eye, EYE_LEVEL)
            if view in FRONT_VIEWS:
                label(eye, key[-1].upper(), EYE_LEVEL)
    return result


def guides_sheet(output, views, labels, before, after, projections):
    tile, margin, gap, heading, header = 384, 20, 12, 25, 56
    width = 2 * margin + 2 * tile + gap
    height = 2 * margin + header + len(views) * (heading + tile + gap) - gap
    canvas = Image.new("RGB", (width, height), (22, 26, 32))
    draw = ImageDraw.Draw(canvas)
    title = ImageFont.load_default(size=17)
    legend = ImageFont.load_default(size=13)
    for x, color, label in (
        (20, MIDLINE, "Midline / sagittal plane"),
        (215, EYE_LEVEL, "Baseline eye centers (Alexander's L / R)"),
        (520, DEPTH, "Head depth"),
    ):
        draw.line(((x, 21), (x + 20, 21)), fill=color, width=2)
        draw.text((x + 26, 21), label, font=legend, anchor="lm", fill=color)
    for col, label in enumerate(("Before", "After")):
        draw.text((margin + col * (tile + gap), margin + 27), label, font=title, fill=(242, 245, 248))
    for row, view in enumerate(views):
        y = margin + header + row * (heading + tile + gap)
        draw.text((margin, y), labels[view], fill=(187, 199, 211), font=title)
        for col, (result, points) in enumerate(zip((before, after), projections, strict=True)):
            with Image.open(result["images"][view]["path"]) as frame:
                image = ImageOps.contain(frame.convert("RGBA"), (tile, tile), Image.Resampling.LANCZOS)
            annotated = annotate(image, points[view], view, legend)
            x = margin + col * (tile + gap) + (tile - image.width) // 2
            canvas.paste(annotated, (x, y + heading + (tile - image.height) // 2), annotated)
    canvas.save(output)
