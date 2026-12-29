"""Audit the independent blink controls on the evaluated Blender portrait."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from review_foundation import use_render_surface
from face_sculpt import positions


def skin_check(mesh, full_body):
    points = positions(mesh)
    mesh.calc_loop_triangles()
    triangles = np.empty(3 * len(mesh.loop_triangles), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles)
    triangles = triangles.reshape(-1, 3)
    if not full_body:
        triangles = triangles[(points[triangles, 2].max(1) > .904) &
                              (points[triangles, 2].min(1) < .946) &
                              (points[triangles, 0].max(1) > .056)]
    tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    pairs = [(i, j) for i, j in tree.overlap(tree)
             if i < j and not np.any(triangles[i, :, None] == triangles[j])]
    return {"self_intersections": len(pairs),
            "region_examples": [points[triangles[i]].mean(0).tolist() for i, j in pairs[:6]],
            "body_coordinates_sha256": hashlib.sha256(points.tobytes()).hexdigest()}


def visible_globe(scene, graph, side, yaw, elevation, horizontal, vertical):
    yaw, elevation = np.radians((yaw, elevation))
    forward = Vector((np.cos(yaw)*np.cos(elevation), np.sin(yaw)*np.cos(elevation), np.sin(elevation)))
    right = Vector((-np.sin(yaw), np.cos(yaw), 0))
    up = forward.cross(right)
    eye = scene.objects["Eye." + side]
    origin = eye.matrix_world.translation + Vector((.006, 0, 0)) + forward*.2
    count = 0
    for y in horizontal:
        start = origin + right*y
        for z in vertical:
            hit, _, _, _, obj, _ = scene.ray_cast(graph, start + up*z, -forward)
            count += hit and obj == eye
    return count


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--quick", action="store_true")
    cli.add_argument("--library", type=Path, help=argparse.SUPPRESS)
    args = cli.parse_args(sys.argv[sys.argv.index("--")+1:])
    source = (args.library or Path(bpy.data.filepath)).resolve()
    if args.out.resolve() == source:
        cli.error("Use a separate output path")
    if args.library:
        if bpy.data.filepath or args.quick:
            cli.error("Library replay requires a fresh process and full checks")
        with bpy.data.libraries.load(str(source), link=False) as (available, requested):
            requested.scenes = list(available.scenes)
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    use_render_surface(scene)
    body = scene.objects["Alexander II | Body"]
    scene.frame_set(1)
    # Inspect each independent lid and every intermediate weight even when
    # the assembled performance also has an action on the same shape keys.
    animation = body.data.shape_keys.animation_data
    if animation:
        animation.action = None
    keys = body.data.shape_keys.key_blocks
    graph = bpy.context.evaluated_depsgraph_get()

    def pose(left, right):
        keys["Blink.L"].value = left
        keys["Blink.R"].value = right
        graph.update()
        return body.evaluated_get(graph).data

    poses = [(0, 0), (.5, 0), (1, 0), (0, .5), (0, 1), (.5, .5), (1, 1), (0, 0)]
    views = [("front", 0, 0), ("left", 35, 0), ("right", -35, 0), ("below", -20, -18)]
    horizontal, vertical = np.arange(-65, 66)*.0002, np.arange(-32, 33)*.0002
    states = []
    for left, right in poses:
        mesh = pose(left, right)
        state = skin_check(mesh, not args.quick)
        apertures = {label: {side: visible_globe(scene, graph, side, yaw, elevation, horizontal, vertical)
                             for side in "LR"} for label, yaw, elevation in views}
        state.update(left=left, right=right,
                     visible_globe_samples=apertures["front"], oblique_apertures=apertures)
        states.append(state)
        print(left, right, state["self_intersections"], apertures["front"], flush=True)

    errors = []
    for state in states:
        if state["self_intersections"]:
            errors.append(f'Intersecting triangles at {state["left"]}, {state["right"]}')
        for side, value in (("L", state["left"]), ("R", state["right"])):
            for label, count in state["oblique_apertures"].items():
                neutral = states[0]["oblique_apertures"][label][side]
                good = (value == 0 and count[side] == neutral) or (
                    0 < value < 1 and 0 < count[side] < neutral) or (value == 1 and count[side] == 0)
                if not good:
                    errors.append(
                        f'Unexpected {side} aperture at {label} in pose {state["left"]}, {state["right"]}')
    if states[0]["body_coordinates_sha256"] != states[-1]["body_coordinates_sha256"]:
        errors.append("Neutral A/A surface changed")

    sweep = []
    fine_apertures = {}
    if not args.quick:
        for value in sorted(set(np.linspace(0, 1, 33)) | {.95, .975, .985, .99, .995, .999}):
            row = skin_check(pose(value, value), False)
            sweep.append({"both": value, "self_intersections": row["self_intersections"]})
            if row["self_intersections"]:
                errors.append(f'Orbital sweep collision at {value}: {row["region_examples"]}')
        pose(1, 1)
        horizontal, vertical = np.arange(-.012, .012, .00013), np.arange(-.006, .004, .00013)
        for side, sign in (("L", 1), ("R", -1)):
            fine_apertures[side] = {}
            for yaw, elevation in ((0, 0), (35*sign, 0), (-20, -18), (25*sign, -26), (65*sign, 0)):
                count = visible_globe(scene, graph, side, yaw, elevation, horizontal, vertical)
                fine_apertures[side][f"{yaw},{elevation}"] = count
                if count:
                    errors.append(f'{side} has {count} visible globe samples at {yaw}, {elevation}')
        pose(0, 0)
    report = {"source": str(source),
              "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "sample_step_H": .0002, "fine_sample_step_H": .00013, "full_body_bvh": not args.quick,
              "states": states, "orbital_sweep": sweep, "closed_fine_apertures": fine_apertures,
              "errors": errors}
    args.out.write_text(json.dumps(report, indent=2), encoding="utf8")
    if errors:
        raise AssertionError(errors)


if __name__ == "__main__":
    main()
