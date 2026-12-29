"""Run a read-only Blender comparison and publish a verified render manifest."""

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time


DEFAULT_VIEWS = "portrait,front,profile,opposite,threequarter"
RENDER_SIGNATURE = (
    "blender", "blender_build_hash", "resolution", "engine", "samples", "view_transform", "look", "exposure",
    "pixel_aspect",
)
VIEW_LABELS = {
    "portrait": "Portrait",
    "front": "Head front",
    "profile": "Alexander's left profile",
    "opposite": "Alexander's right profile",
    "threequarter": "Left three-quarter",
    "back": "Back",
    "above": "Above",
    "below": "Below",
    "eyes": "Eyes",
    "eyes-angle": "Eyes from left",
    "eyes-opposite": "Eyes from right",
    "eyes-below": "Eyes from below",
    "mouth": "Mouth",
    "mouth-angle": "Mouth from left",
    "scene-front": "Scene-axis front (control)",
}


def file_info(path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": path.stat().st_size}


def json_object(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def png_info(path, resolution):
    from PIL import Image

    with Image.open(path) as image:
        if image.format != "PNG" or list(image.size) != resolution:
            raise ValueError(f"Expected a {resolution[0]}x{resolution[1]} PNG at {path}")
        pixels = image.convert("RGBA").tobytes()
    return {**file_info(path), "resolution": resolution, "pixel_mode": "RGBA",
            "pixel_sha256": hashlib.sha256(pixels).hexdigest()}


def reference_image(path, crop):
    from PIL import Image

    with Image.open(path) as image:
        size = list(image.size)
        if crop is not None and (
            not isinstance(crop, list) or len(crop) != 4 or any(type(value) is not int for value in crop)
            or not (0 <= crop[0] < crop[2] <= image.width and 0 <= crop[1] < crop[3] <= image.height)
        ):
            raise ValueError(f"reference_crop must be [left, top, right, bottom] within {size}")
        reference = image.convert("RGBA")
    if crop is not None:
        reference = reference.crop(crop)
    return reference, {"original_size": size, "crop": crop, "displayed_source_size": list(reference.size)}


def motion_shots(path):
    spec = json_object(path)
    shots = spec.get("shots")
    if spec.get("schema_version") != 1 or not isinstance(shots, list) or not shots:
        raise ValueError(f"Expected a version 1 schedule with shots in {path}")
    ids = set()
    for shot in shots:
        if not isinstance(shot, dict):
            raise ValueError(f"Expected a motion shot object in {path}")
        shot_id = shot.get("id")
        if not isinstance(shot_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", shot_id) or shot_id in ids:
            raise ValueError(f"Expected a unique motion shot ID in {path}; got {shot_id!r}")
        ids.add(shot_id)
        view = shot.get("view")
        if (not isinstance(view, str) or view not in VIEW_LABELS
                or shot.get("group") not in ("blink", "speech", "expression")
                or not isinstance(shot.get("label"), str) or not shot["label"].strip()
                or type(shot.get("held_out", False)) is not bool
                or any(type(shot.get(f"{side}_frame")) is not int for side in ("before", "after"))):
            raise ValueError(f"Invalid frame, view, group or label in motion shot {shot_id!r}")
    if all(shot.get("held_out") for shot in shots):
        raise ValueError("A motion schedule needs at least one primary shot")
    return shots


def render(args, root, blender, side, blend, frame, views, locked_cameras=None, shots=None):
    started = time.perf_counter()
    output = args.out / side
    log_path = args.out / f"{side}.log"
    command = [
        blender, "-b", "--factory-startup", "--disable-autoexec", str(blend),
        "--python-exit-code", "1", "--python", str(root / "tools/blender/head_compare.py"), "--",
        "--out", str(output), "--calibration", str(args.calibration), "--scene", args.scene,
        "--frame", str(frame), "--views", ",".join(views), "--shading", args.shading,
    ]
    if locked_cameras is not None:
        command += ["--cameras", str(locked_cameras)]
    if args.guides:
        command.append("--guides")
    if args.sections:
        command.append("--sections")
    if args.pins:
        if side == "before":
            command += ["--pins", json.dumps(args.pins)]
        else:
            command += ["--pins-from", str(args.out / "before/surface-pins.json")]
    if shots:
        schedule = [{"id": shot["id"], "view": shot["view"], "frame": shot[f"{side}_frame"]} for shot in shots]
        command += ["--shots", json.dumps(schedule)]
        image_ids = [shot["id"] for shot in shots]
    else:
        image_ids = views
    with log_path.open("wb") as log:
        result = subprocess.run(command, cwd=root, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-10:]
        raise ValueError(f"Blender {side} exited with code {result.returncode}. Log: {log_path}\n"
                         + "\n".join(tail))
    camera_path = output / "cameras.json"
    cameras = json_object(camera_path)
    if set(cameras) != set(views) or any(not isinstance(camera, dict) or not camera for camera in cameras.values()):
        raise ValueError(f"Expected camera settings for {', '.join(views)} in {camera_path}")
    if locked_cameras is not None and cameras != json_object(locked_cameras):
        raise ValueError(f"Fixed cameras differ between {locked_cameras} and {camera_path}")
    report_path = output / "render.json"
    report = json_object(report_path)
    source = report.get("source")
    if not isinstance(source, str) or Path(source).resolve() != blend:
        raise ValueError(f"Expected Blender source {blend} in {report_path}")
    for name, expected in {"scene": args.scene, "frame": frame, "shading": args.shading}.items():
        if report.get(name) != expected:
            raise ValueError(f"Expected {name}={expected!r} in {report_path}")
    view_reports = report.get("views")
    if not isinstance(view_reports, dict) or set(view_reports) != set(image_ids):
        raise ValueError(f"Expected render metadata for {', '.join(image_ids)} in {report_path}")
    if shots and any(view_reports[shot["id"]].get("frame") != shot[f"{side}_frame"]
                     or view_reports[shot["id"]].get("view") != shot["view"] for shot in shots):
        raise ValueError(f"Motion frames or views differ from the schedule in {report_path}")
    resolution = report.get("resolution")
    if not isinstance(resolution, list) or len(resolution) != 2 or any(
        type(value) is not int or value <= 0 for value in resolution
    ):
        raise ValueError(f"Invalid render resolution in {report_path}")
    missing = [key for key in RENDER_SIGNATURE if report.get(key) is None]
    if missing:
        raise ValueError(f"Missing render settings in {report_path}: {', '.join(missing)}")
    images = {image_id: png_info(output / f"{image_id}.png", resolution) for image_id in image_ids}
    return camera_path, {
        "status": "passed",
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "log": str(log_path),
        "cameras": file_info(camera_path),
        "render_report": file_info(report_path),
        "settings": report,
        "images": images,
    }


def comparison_sheet(output, views, before, after, reference):
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    tile, margin, gap, heading = 384, 20, 12, 25
    columns = 3 if "portrait" in views else 2
    width = 2 * margin + columns * tile + (columns - 1) * gap
    height = 2 * margin + heading + len(views) * (heading + tile + gap) - gap
    canvas = Image.new("RGB", (width, height), (22, 26, 32))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=17)
    for i, label in enumerate(("Before", "After", "Reference")[:columns]):
        draw.text((margin + i * (tile + gap), margin), label, fill=(242, 245, 248), font=font)
    for row, view in enumerate(views):
        label_y = margin + heading + row * (heading + tile + gap)
        draw.text((margin, label_y), VIEW_LABELS[view], fill=(187, 199, 211), font=font)
        tiles = []
        for result in (before, after):
            with Image.open(result["images"][view]["path"]) as image:
                tiles.append(image.convert("RGBA"))
        if view == "portrait":
            tiles.append(reference)
        for i, image in enumerate(tiles):
            fit = ImageOps.contain(image, (tile, tile), Image.Resampling.LANCZOS)
            x = margin + i * (tile + gap) + (tile - fit.width) // 2
            y = label_y + heading + (tile - fit.height) // 2
            canvas.paste(fit, (x, y), fit)
    canvas.save(output)


def make_guides_sheet(output, views, before, after, cameras):
    from blender_guides_sheet import guides_sheet, validate_projection

    projections = []
    for side, render in (("before", before), ("after", after)):
        points, files = {}, {}
        for view in views:
            path = output / side / f"{view}.guides.json"
            data = json_object(path)
            validate_projection(data, path, render["settings"]["frame"], cameras[view]["projection"]["type"])
            points[view], files[view] = data, file_info(path)
        projections.append(points)
        render["guides"] = files
    sheet = output / "guides.png"
    guides_sheet(sheet, views, VIEW_LABELS, before, after, projections)
    return file_info(sheet)


def make_surface_sheet(output, views, before, after):
    from blender_surface_sheet import surface_sheet, validate_surface_pins

    projections = []
    for side, render in (("before", before), ("after", after)):
        path = output / side / "surface-pins.json"
        data = json_object(path)
        validate_surface_pins(data, path, render["settings"]["frame"], views)
        projections.append(data)
        render["surface_pins"] = file_info(path)
    sheet = output / "surface-pins.png"
    surface_sheet(sheet, views, VIEW_LABELS, before, after, projections)
    return file_info(sheet)


def make_sections_sheet(output, before, after):
    from blender_sections_sheet import sections_sheet, validate_sections

    records = []
    for side, render in (("before", before), ("after", after)):
        path = output / side / "sections.json"
        data = json_object(path)
        validate_sections(data, path, render["settings"]["frame"])
        records.append(data)
        render["sections"] = file_info(path)
    sheet = output / "sections.png"
    sections_sheet(sheet, *records)
    return file_info(sheet)


def compare(args, root, blender, views):
    started = time.perf_counter()
    started_at = datetime.now(UTC).isoformat(timespec="milliseconds")
    names = ["before", "after", "reference", "calibration"]
    if args.motion:
        names.append("motion")
    paths = {name: getattr(args, name).resolve() for name in [*names, "out"]}
    for name, path in paths.items():
        setattr(args, name, path)
    if args.out.exists():
        raise ValueError(f"Output directory already exists: {args.out}")
    inputs = {}
    for name in names:
        path = paths[name]
        if not path.is_file():
            raise ValueError(f"Missing {name} input: {path}")
        if name in {"before", "after"} and path.suffix.lower() != ".blend":
            raise ValueError(f"Expected a .blend file for {name}: {path}")
        inputs[name] = file_info(path)
    calibration = json_object(args.calibration)
    reference, reference_info = reference_image(args.reference, calibration.get("reference_crop"))
    shots = motion_shots(args.motion) if args.motion else None
    if shots:
        views = list(dict.fromkeys(shot["view"] for shot in shots))
    args.out.mkdir(parents=True)

    locked_cameras, before = render(args, root, blender, "before", args.before, args.before_frame, views, shots=shots)
    _, after = render(args, root, blender, "after", args.after, args.after_frame, views, locked_cameras, shots)
    for key in RENDER_SIGNATURE:
        if before["settings"][key] != after["settings"][key]:
            raise ValueError(f"Both renders must use the same {key}: "
                             f"{before['settings'][key]!r} != {after['settings'][key]!r}")
    equal_pixels = {name: info["pixel_sha256"] == after["images"][name]["pixel_sha256"]
                    for name, info in before["images"].items()}
    if args.before == args.after:
        matching_frames = ([shot["id"] for shot in shots if shot["before_frame"] == shot["after_frame"]] if shots
                           else views if args.before_frame == args.after_frame else [])
        differing = [name for name in matching_frames if not equal_pixels[name]]
        if differing:
            raise ValueError(f"Repeated renders of the same input differ: {', '.join(differing)}")

    sheet = args.out / "comparison.png"
    holdout_info = None
    if shots:
        from blender_motion_sheet import motion_sheet

        primary = [shot for shot in shots if not shot.get("held_out")]
        holdout = [dict(shot, group="holdout") for shot in shots if shot.get("held_out")]
        motion_sheet(sheet, primary, before["images"], after["images"], VIEW_LABELS)
        if holdout:
            path = args.out / "motion-holdout.png"
            motion_sheet(path, holdout, before["images"], after["images"], VIEW_LABELS)
            holdout_info = file_info(path)
    else:
        comparison_sheet(sheet, views, before, after, reference)
    cameras = json_object(locked_cameras)
    guides = make_guides_sheet(args.out, views, before, after, cameras) if args.guides else None
    surface = make_surface_sheet(args.out, views, before, after) if args.pins else None
    sections = make_sections_sheet(args.out, before, after) if args.sections else None
    for name, info in inputs.items():
        if file_info(paths[name]) != info:
            raise ValueError(f"Input changed during the comparison: {paths[name]}")
    manifest = {
        "schema_version": 1,
        "status": "passed",
        "started_at": started_at,
        "completed_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "inputs": inputs,
        "blender_executable": blender,
        "views": views,
        "reference": reference_info,
        "comparison": file_info(sheet),
        "fixed_cameras": cameras,
        "checks": {"input_files_unchanged": True, "fixed_cameras_match": True, "render_settings_match": True,
                   "equal_decoded_pixels": equal_pixels},
        "renders": {"before": before, "after": after},
    }
    if guides is not None:
        manifest["guides"] = guides
    if surface is not None:
        manifest["surface_pins"] = surface
    if sections is not None:
        manifest["sections"] = sections
    if shots:
        manifest["motion_shots"] = shots
    if holdout_info is not None:
        manifest["motion_holdout"] = holdout_info
    temporary = args.out / ".run.json.tmp"
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = args.out / "run.json"
    temporary.replace(report)
    return report


def main(argv, root, blender):
    parser = argparse.ArgumentParser(prog="blend.py compare", description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new directory for this run")
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--scene", default="Human")
    parser.add_argument("--before-frame", type=int, default=1)
    parser.add_argument("--after-frame", type=int, default=1)
    parser.add_argument("--views", help="comma-separated: " + ", ".join(VIEW_LABELS))
    parser.add_argument("--shading", choices=("clay", "studio"), default="clay")
    parser.add_argument("--guides", action="store_true", help="add a separate head-coordinate guide sheet")
    parser.add_argument("--pin", dest="pins", action="append", nargs=4, metavar=("NAME", "VIEW", "X", "Y"),
                        help="pick a Head surface point on the before render in normalized top-left coordinates")
    parser.add_argument("--sections", action="store_true", help="compare Head mesh cuts in the baseline coordinates")
    parser.add_argument("--motion", type=Path, help="compare saved timeline phases from a JSON schedule")
    args = parser.parse_args(argv)
    if args.motion and (args.views or args.guides or args.pins or args.sections):
        parser.error("--motion takes its views from the schedule; --guides, --pin and --sections use a single frame")
    views = [part.strip() for part in (args.views or DEFAULT_VIEWS).split(",")]
    if len(set(views)) != len(views) or any(view not in VIEW_LABELS for view in views):
        parser.error("--views must list distinct supported view names")
    pins = {}
    for name, view, x, y in args.pins or []:
        if not name.strip() or name in pins or view not in views:
            parser.error("--pin requires a unique name and a view included in --views")
        try:
            point = [float(x), float(y)]
        except ValueError:
            parser.error("--pin coordinates must be numbers from 0 to 1")
        if not all(0 <= coordinate <= 1 for coordinate in point):
            parser.error("--pin coordinates must be numbers from 0 to 1")
        pins[name] = {"name": name, "view": view, "point": point}
    args.pins = list(pins.values())
    try:
        report = compare(args, Path(root), blender, views)
    except (ImportError, OSError, ValueError) as exc:
        parser.exit(1, f"blend.py compare: {exc}\n")
    print(report)
    print("BLEND_COMPARE_RESULT " + json.dumps({
        "manifest": str(report), "sha256": file_info(report)["sha256"],
    }))
