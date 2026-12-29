"""Exercise the actual portrait controls, hair roots and saved playback in Blender."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from facial_pose import (SMILE, STERN, bind_roots, root_motion, skin_surface)
from portrait_brow_lod_attachment import checked_roots
from review_foundation import eye_check, use_render_surface
from speech_pose import OPEN, ROUND


def set_front_camera(scene):
    plane = scene.objects["HEAD_FRONT"]
    camera = scene.camera
    camera.location = plane.matrix_world.translation + Vector((2.1, 0, 0))
    camera.rotation_euler = Vector((-1, 0, 0)).to_track_quat("-Z", "Y").to_euler()
    camera.data.ortho_scale = plane.empty_display_size
    scene.render.resolution_x, scene.render.resolution_y = plane.data.size
    scene.render.resolution_percentage = 100
    bpy.context.view_layer.update()


def overlaps(vertices, indices):
    tree = BVHTree.FromPolygons(vertices, indices, all_triangles=True)
    return sum(i < j and not set(indices[i]).intersection(indices[j]) for i, j in tree.overlap(tree))


def exercise(scene, output):
    set_front_camera(scene)
    body = scene.objects["Alexander II | Body"]
    keys = body.data.shape_keys
    action = keys.animation_data.action
    slot = keys.animation_data.action_slot
    keys.animation_data.action = None
    controls = ("Blink.L", "Blink.R", SMILE, STERN, OPEN, ROUND)
    cases = {
        "neutral": (0, 0, 0, 0), "left": (1, 0, 0, 0), "right": (0, 1, 0, 0),
        "half": (.5, .5, 0, 0), "holdout": (.67, .67, 0, 0), "closed": (1, 1, 0, 0),
        "content": (0, 0, 1, 0), "stern": (0, 0, 0, 1), "stern-blink": (1, 1, 0, .70),
        "full-stern-blink": (1,1,0,1), "stern-wink": (1,0,0,.40),
        "open": (0,0,0,0,1,0), "round": (0,0,0,0,0,1), "mixed-vowel": (0,0,0,0,.5,.5),
        "content-speech": (0,0,.65,0,.65,0), "stern-speech": (.4,.4,0,.72,0,.70),
        "return": (0, 0, 0, 0),
    }
    curves = [o for col in ("Brows", "Whiskers") for o in bpy.data.collections[col].all_objects if o.type == "CURVE"]
    report = {}
    try:
        for label, values in cases.items():
            values = values + (0,) * (len(controls)-len(values))
            for name, value in zip(controls, values):
                keys.key_blocks[name].value = value
            bpy.context.view_layer.update()
            if label == "neutral":
                base, indices = skin_surface(body, triangles=True)
                tree = BVHTree.FromPolygons(base, indices, all_triangles=True)
                root_base = {o.name: checked_roots(o) for o in curves}
                anchors = {k: bind_roots(r, tree, indices, base) for k, r in root_base.items()}
            current, posed_faces = skin_surface(body,triangles=True)
            eyes = eye_check(scene, scene.camera)
            # A posed quad can select the opposite tessellation diagonal.
            # Roots retain their material anchors; collision uses the posed mesh.
            row = {"keys": values, "self_intersections": overlaps(current, posed_faces),
                   "eyes": {side: info["visible_front_pixels"] for side, info in eyes.items()}}
            if label in ("content", "stern", "open", "round", "left", "right", "closed", "return"):
                stats = {}
                for o in curves:
                    motion = checked_roots(o) - root_base[o.name]
                    residual = motion - root_motion(anchors[o.name], current - base)
                    stats[o.name] = {
                        "roots": len(motion), "max_displacement_H": float(np.linalg.norm(motion, axis=1).max()),
                        "max_root_slip_H": float(np.linalg.norm(residual, axis=1).max()),
                    }
                row["groom"] = stats
            report[label] = row
        (output / "control-check.json").write_text(json.dumps({
            "file_sha256": hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
            "cases": report,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        for label, row in report.items():
            if row["self_intersections"]:
                raise ValueError(f"{label}: body surface self-intersects")
            if any(r["max_root_slip_H"] > .00004 for r in row.get("groom", {}).values()):
                raise ValueError(f"{label}: facial hair detached from its skin anchors")
        for side, other, wink in (("Eye.L", "Eye.R", "left"), ("Eye.R", "Eye.L", "right")):
            area = [report[k]["eyes"][side] for k in ("neutral", "half", "holdout", "closed")]
            if not area[0] > area[1] >= area[2] >= area[3] or area[3] > 2 or report[wink]["eyes"][side] > 2:
                raise ValueError(f"Unexpected {side} aperture: {area}, wink={report[wink]['eyes'][side]}")
            if abs(report[wink]["eyes"][other] - report["neutral"]["eyes"][other]) > 2:
                raise ValueError(f"{wink}: unaffiliated eye moved")
    finally:
        keys.animation_data.action = action
        if slot:
            keys.animation_data.action_slot = slot
        scene.frame_set(1)


def capture_motion(output, samples, prefer_gpu, selected, scene_name):
    source = Path(bpy.data.filepath)
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    scene = bpy.data.scenes[scene_name]
    bpy.context.window.scene = scene
    width,height = (448,512) if scene_name == "PORTRAIT" else (464,548)
    scene.render.resolution_x, scene.render.resolution_y = width,height
    scene.render.resolution_percentage = 100
    scene.cycles.samples = samples
    scene.render.use_persistent_data = True
    if prefer_gpu:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = backend
                prefs.refresh_devices()
            except (TypeError, RuntimeError):
                continue
            if any(d.type == backend for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == backend
                scene.cycles.device = "GPU"
                break
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = "RGB"
    frames = list(range(scene.frame_start, scene.frame_end, 2)) + [scene.frame_end]
    if selected:
        frames = selected
    for frame in frames:
        scene.frame_set(frame)
        scene.render.filepath = str((output / f"frame-{frame:03}.png").resolve())
        bpy.ops.render.render(write_still=True)
    if hashlib.sha256(source.read_bytes()).hexdigest() != source_hash:
        raise RuntimeError("The source scene changed while its animation was rendering")
    (output/"capture.json").write_text(json.dumps({
        "source_sha256": source_hash,
        "scene": scene.name, "size": [width,height], "frames": frames,
    }), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--motion", action="store_true", help="Render the saved action instead of testing custom poses")
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--frames", nargs="+", type=int)
    parser.add_argument("--scene", choices=("PORTRAIT","AUDIENCE"), default="PORTRAIT")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    args.output.mkdir(parents=True, exist_ok=True)
    if args.motion:
        capture_motion(args.output, args.samples, args.gpu, args.frames, args.scene)
    else:
        scene = bpy.data.scenes["WORK"]
        bpy.context.window.scene = scene
        use_render_surface(scene)
        exercise(scene, args.output)


if __name__ == "__main__":
    main()
