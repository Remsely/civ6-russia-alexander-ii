"""Audit the follicle seating and exposed shafts of the saved portrait."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from facial_pose import skin_surface
from portrait_motion_review import positions
from review_foundation import use_render_surface
from speech_pose import OPEN, ROUND


STRANDS = ("Moustache.L", "Moustache.R", "Side whiskers.L", "Side whiskers.R")
FRAMES = (1, 11, 35, 69, 103, 109, 114, 117, 120, 127, 132, 144)
MIDPOINT_FRAMES = (109, 117, 127)
SPEECH_BLENDS = ((.20, 0), (.52, 0), (.83, 0), (0, .20), (0, .48), (0, .83),
                 (.40, .30), (.24, .67), (.15, .53), (.62, .17), (.38, .52))
LIMITS = {"absolute_root_gap_H": .0004, "shaft_step_H": .003,
          "penetration_H": .0001, "emergence_length_H": .00072}


def signed_distance(tree, coordinates):
    point = Vector(coordinates)
    nearest, normal, _, distance = tree.find_nearest(point)
    return distance if (point - nearest).dot(normal) >= 0 else -distance


def penetration(tree, points, arc):
    depths = -np.fromiter((signed_distance(tree, point) for point in points), dtype=float, count=len(points))
    emergence = arc <= LIMITS["emergence_length_H"]
    result = {}
    for name, mask in (("emergence", emergence), ("free_shaft", ~emergence)):
        selected = depths[mask]
        result[name] = {"samples": int(mask.sum()),
                        "above_limit": int((selected > LIMITS["penetration_H"]).sum()),
                        "max_depth_H": float(selected.max(initial=0))}
    return result


def inspect_strands(obj, graph, tree, *, midpoints):
    points, starts, ends = positions(obj, graph)
    if not len(starts) or np.any(ends <= starts):
        raise ValueError(f"{obj.name} has empty or degenerate strands")
    lengths = np.linalg.norm(np.diff(points, axis=0, prepend=points[:1]), axis=1)
    lengths[starts] = 0
    travel = np.cumsum(lengths, dtype=np.float64)
    arc = travel - np.repeat(travel[starts], ends - starts + 1)
    shaft = np.ones(len(points), dtype=bool)
    shaft[starts] = False
    root_gap = np.array([signed_distance(tree, point) for point in points[starts]])
    result = {
        "strands": int(len(starts)),
        "root_gap": {"min_signed_H": float(root_gap.min()), "max_signed_H": float(root_gap.max()),
                     "above_limit": int((np.abs(root_gap) > LIMITS["absolute_root_gap_H"]).sum())},
        "step": {"max_H": float(lengths.max()), "above_limit": int((lengths > LIMITS["shaft_step_H"]).sum())},
        "points": penetration(tree, points[shaft], arc[shaft]),
    }
    if midpoints:
        end = np.flatnonzero(shaft)
        result["midpoints"] = penetration(tree, (points[end - 1] + points[end]) * .5, arc[end] - lengths[end] * .5)
    return result


def check(scene, report):
    bpy.context.window.scene = scene
    use_render_surface(scene)
    body = scene.objects["Alexander II | Body"]
    collection = scene.collection.children["Whiskers"]
    groom = [collection.all_objects[name] for name in STRANDS]
    if any(obj.type != "CURVE" for obj in groom):
        raise ValueError("Expected four editable whisker curve objects")
    keys = body.data.shape_keys
    controls = [keys.key_blocks[name] for name in (OPEN, ROUND)]
    animation = keys.animation_data
    if animation is None or animation.action is None:
        raise ValueError("The saved portrait has no facial action")

    def evaluate(label, objects, *, frame, blend=None):
        bpy.context.view_layer.update()
        vertices, triangles = skin_surface(body, triangles=True)
        tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
        graph = bpy.context.evaluated_depsgraph_get()
        rows = {}
        for obj in objects:
            row = inspect_strands(obj, graph, tree, midpoints=frame in MIDPOINT_FRAMES and obj.name in STRANDS[:2])
            checks = [row["root_gap"], row["step"], *row["points"].values(), *row.get("midpoints", {}).values()]
            failures = sum(result["above_limit"] for result in checks)
            if failures:
                report["failures"].append(f"{label} / {obj.name} has {failures} samples above limits")
            rows[obj.name] = row
        report["cases"][label] = {"frame": frame, "speech": dict(zip((OPEN, ROUND), blend)) if blend else None,
                                  "objects": rows}
        print(f"Checked {label}", flush=True)

    for frame in FRAMES:
        scene.frame_set(frame)
        evaluate(f"frame {frame}", groom, frame=frame)

    action, slot = animation.action, animation.action_slot
    scene.frame_set(1)
    animation.action = None
    try:
        for opened, rounded in SPEECH_BLENDS:
            controls[0].value, controls[1].value = opened, rounded
            evaluate(f"speech {opened:g}/{rounded:g}", groom[:2], frame=1, blend=(opened, rounded))
    finally:
        animation.action, animation.action_slot = action, slot
        scene.frame_set(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="JSON report path")
    parser.add_argument("--expect-sha", help="Fail if the supplied scene differs from this SHA-256")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    source = Path(bpy.data.filepath).resolve(strict=True)
    output = args.output.resolve()
    if output == source or output.suffix.lower() != ".json":
        raise ValueError("The report must be written to a separate JSON file")
    with source.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    report = {"source": str(source), "source_sha256": digest, "report": str(output),
              "blender": bpy.app.version_string, "limits": LIMITS, "cases": {}, "failures": []}
    if args.expect_sha and args.expect_sha.lower() != digest:
        report["failures"].append(f"Expected source SHA-256 {args.expect_sha}")
    else:
        try:
            check(bpy.data.scenes["WORK"], report)
        except (KeyError, ValueError, RuntimeError) as error:
            report["failures"].append(str(error))
    report["status"] = "FAIL" if report["failures"] else "PASS"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{report['status']} · {digest} · {output}", flush=True)
    if report["failures"]:
        raise RuntimeError(f"Whisker review failed. See {output}")


if __name__ == "__main__":
    main()
