"""Measure the neutral groom against the traced reference in three registered views."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


LANDMARKS = Path(__file__).with_name("portrait_groom_landmarks.json")
CAMERA_FIELDS = ("size", "camera_world", "ortho_height_H")


def binary_image(mask):
    return Image.fromarray(np.asarray(255*mask, dtype=np.uint8))


def masks(path, size, expected_hash):
    if sha256(path.read_bytes()).hexdigest() != expected_hash:
        raise ValueError(f"{path} differs from its mask manifest")
    with Image.open(path) as image:
        if image.size != size:
            raise ValueError(f"{path} has size {image.size}, expected {size}")
        pixels = np.asarray(image.convert("RGBA"), dtype=np.int16)
    result = []
    for channel in range(3):
        other = pixels[:, :, [i for i in range(3) if i != channel]].max(axis=2)
        visible = (pixels[:, :, channel] - other > 45) & (pixels[:, :, 3] > 70)
        filtered = binary_image(visible).filter(ImageFilter.MedianFilter(3))
        result.append(np.asarray(filtered) > 127)
    return result


def boundary(mask):
    inner = np.asarray(binary_image(mask).filter(ImageFilter.MinFilter(3))) > 127
    return np.column_stack(np.nonzero(mask & ~inner)[::-1])


def measure_contour(edge, target):
    if not len(edge):
        raise ValueError("A groom class has no visible boundary")
    target = np.asarray(target)
    distances = np.sum((target[:, None] - edge[None, :])**2, axis=2)
    nearest = distances.argmin(axis=1)
    errors = np.sqrt(distances[np.arange(len(target)), nearest])
    return {
        "mean_px": round(float(errors.mean()), 2),
        "rms_px": round(float(np.sqrt((errors**2).mean())), 2),
        "max_px": round(float(errors.max()), 2),
        "points": edge[nearest].tolist(),
    }


def ear_fill(mask, feature):
    """Measure the fixed strip between the old contour and the reference helix."""
    target = np.asarray(feature["target"])
    before = np.asarray(feature["baseline"])
    begin = max(target[0, 0], before[0, 0])
    end = min(target[-1, 0], before[-1, 0])
    strip = np.zeros_like(mask)
    for column in range(begin, end+1):
        top = int(np.interp(column, before[:, 0], before[:, 1]))
        bottom = int(np.interp(column, target[:, 0], target[:, 1]))
        strip[top:bottom, column] = True
    pixels = int(strip.sum())
    covered = int((strip & mask).sum())
    return {"pixels": pixels, "covered": covered, "coverage_percent": round(100*covered/pixels, 2)}


def moustache_tips(mask):
    """Measure visible thickness across the outermost 18 pixels of each turn."""
    columns, = np.nonzero(mask.sum(axis=0) >= 2)
    if not len(columns):
        raise ValueError("The front mask has no visible moustache")
    radius = np.zeros(mask.shape, dtype=np.int16)
    interior = binary_image(mask)
    for _ in range(18):
        radius += np.asarray(interior) > 127
        interior = interior.filter(ImageFilter.MinFilter(3))
    tips = {}
    for side, endpoint, first, end in (
        ("R", columns[0], columns[0], columns[0]+18),
        ("L", columns[-1], columns[-1]-17, columns[-1]+1),
    ):
        strip = slice(first, end)
        thickness = 2*radius[:, strip][mask[:, strip]]-1
        tips[side] = {
            "outer_column_x": int(endpoint),
            "visible_area_px2": len(thickness),
            "thickness_p75_px": float(np.percentile(thickness, 75)),
            "thickness_max_px": int(thickness.max()),
        }
    return tips


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    paths = {"before": args.baseline, "after": args.candidate}
    capture = {
        case: json.loads((folder / "capture.json").read_text(encoding="utf-8"))
        for case, folder in paths.items()
    }
    for manifest in capture.values():
        if (manifest["scene"], manifest["frame"]) != ("WORK", 1):
            raise ValueError("Expected neutral WORK captures at frame 1")
    landmarks = LANDMARKS.read_bytes()
    data = json.loads(landmarks)
    report = {
        "capture": capture, "landmarks_sha256": sha256(landmarks).hexdigest(),
        "registered_boundary": {}, "ear_strip_fill": {"before": {}, "after": {}}, "moustache_tip": {},
    }
    size = tuple(data["source_size"])
    for view, definition in data["views"].items():
        name = f"head-{view}"
        before, after = (capture[case]["views"][name] for case in paths)
        if any(before[key] != after[key] for key in CAMERA_FIELDS):
            raise ValueError(f"{name} before and after cameras differ")
        rows = report["registered_boundary"][view] = {}
        for case, folder in paths.items():
            manifest = capture[case]["views"][name]
            if tuple(manifest["size"]) != size:
                raise ValueError(f"{name} does not match the registered landmark dimensions")
            scalp, whiskers, moustache = masks(folder / f"{name}.png", size, manifest["image_sha256"])
            edges = tuple(map(boundary, (scalp, whiskers, moustache)))
            for label, feature in definition["features"].items():
                channel = 2 if label.startswith("Moustache") else 1 if label.startswith("Chop") else 0
                rows.setdefault(label, {})[case] = measure_contour(edges[channel], feature["target"])
            if view == "front":
                report["moustache_tip"][case] = moustache_tips(moustache)
            else:
                feature = definition["features"][f"Above {view} ear"]
                report["ear_strip_fill"][case][view] = ear_fill(scalp, feature)
        for feature, row in rows.items():
            print(f"{view:<6} {feature:26} {row['before']['mean_px']:6.2f} -> {row['after']['mean_px']:6.2f} px")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
