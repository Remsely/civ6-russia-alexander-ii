"""Audit the speech controls at render density and capture fixed camera views."""

import argparse
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from face_review import aim, area
from face_sculpt import positions
from facial_pose import coordinates
from review_foundation import use_render_surface
from speech_pose import BODY, OPEN, POSES, ROUND, TONGUE, UPPER_TEETH, build

LEVELS = (0, .25, .50, .75, 1)


def mesh_surface(obj, graph):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.data
    matrix = np.asarray(evaluated.matrix_world)
    points = positions(mesh) @ matrix[:3, :3].T + matrix[:3, 3]
    mesh.calc_loop_triangles()
    ids = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", ids)
    return points, ids.reshape(-1, 3)


def self_intersections(tree, triangles):
    return sum(i < j and not np.any(triangles[i, :, None] == triangles[j])
               for i, j in tree.overlap(tree))


def measure_aperture(body, teeth, tongue):
    # Cast in the normalized figure's frontal direction. A ray reaches the
    # interior when the first skin hit is well behind the outer lip surface.
    step = .0005
    aperture = []
    contents = {"teeth": 0, "tongue": 0}
    for y_i, z_i in itertools.product(range(-39, 40), range(1710, 1787)):
        y, z = y_i * step, z_i * step
        origin, direction = Vector((.25, y, z)), Vector((-1, 0, 0))
        point, _, _, distance = body.ray_cast(origin, direction)
        recess = .084 - .009 * (y / .018) ** 2
        if point is None or point.x >= recess:
            continue
        aperture.append((y, z))
        closest = distance
        visible = None
        for name, part in (("teeth", teeth), ("tongue", tongue)):
            hit, _, _, d = part.ray_cast(origin, direction)
            if hit is not None and d < closest:
                visible, closest = name, d
        if visible:
            contents[visible] += 1
    size = (np.ptp(aperture, axis=0) + step).tolist() if aperture else [0, 0]
    return {"samples": len(aperture), "sample_step_H": step,
            "width_H": size[0], "height_H": size[1], "visible_content_samples": contents}


def audit(scene, body, before, output):
    graph = bpy.context.evaluated_depsgraph_get()
    plates = scene.objects[UPPER_TEETH]
    tongue = scene.objects[TONGUE]
    keys = body.data.shape_keys.key_blocks
    tv, ti = mesh_surface(plates, graph)
    tooth_tree = BVHTree.FromPolygons(tv, ti, all_triangles=True)
    tooth_self = self_intersections(tooth_tree, ti)
    states = []
    for a, o in [*itertools.product(LEVELS, repeat=2), (0, 0)]:
        keys[OPEN].value, keys[ROUND].value = a, o
        graph.update()
        p, t = mesh_surface(body, graph)
        tv, ti = mesh_surface(tongue, graph)
        skin = BVHTree.FromPolygons(p, t, all_triangles=True)
        organ = BVHTree.FromPolygons(tv, ti, all_triangles=True)
        collisions = {
            "body": self_intersections(skin, t),
            "teeth": tooth_self,
            "tongue": self_intersections(organ, ti),
            "body_teeth": len(skin.overlap(tooth_tree)),
            "body_tongue": len(skin.overlap(organ)),
            "teeth_tongue": len(tooth_tree.overlap(organ)),
        }
        moved = np.linalg.norm(p - before, axis=1)
        info = {"open": a, "round": o, "collisions": collisions,
                "max_skin_delta_H": float(moved.max()),
                "eye_region_max_delta_H": float(moved[before[:, 2] > .917].max())}
        if not a or not o or (a, o) == (.5, .5):
            info["frontal_aperture"] = measure_aperture(skin, tooth_tree, organ)
        states.append(info)
        print(f"Open={a:.2f} Round={o:.2f} {collisions}", flush=True)
    report = {
        "file": bpy.data.filepath,
        "sha256": hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
        "scene": scene.name,
        "body_vertices": len(p),
        "body_triangles": len(t),
        "shared_scenes": [
            s.name for s in bpy.data.scenes
            if all(s.objects.get(part.name) == part for part in (body, plates, tongue))
        ],
        "neutral_matches": np.array_equal(p, before),
        "states": states,
    }
    (output / "speech-audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if any(any(state["collisions"].values()) for state in states):
        raise RuntimeError("Intersecting geometry in at least one speech control sample")
    if not report["neutral_matches"]:
        raise RuntimeError("The zero speech controls changed the neutral body")
    if any(state["eye_region_max_delta_H"] for state in states):
        raise RuntimeError("The speech controls moved the eye region")
    if any(states[-1]["frontal_aperture"]["visible_content_samples"].values()):
        raise RuntimeError("The mouth interior shows through the neutral lip line")
    return report


def render(scene, body, output, samples):
    keys = body.data.shape_keys.key_blocks
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 456
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("Speech check | Fill")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs[0].default_value = (.38, .40, .43, 1)
    background.inputs[1].default_value = .44
    centre = Vector((.054, 0, .903))
    area(scene, "Speech softbox", (.62, -.38, 1.55), 19, .43, centre)
    area(scene, "Speech bounce", (.29, .48, 1.08), 5, .55, centre)
    area(scene, "Speech rim", (-.35, .23, 1.34), 9, .34, centre)
    camera = bpy.data.cameras.new("Speech check")
    view = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(view)
    scene.camera = view
    camera.type = "ORTHO"
    camera.clip_start = .001
    cases = ((0, 0, "neutral"), (.5, 0, "open-half"), (1, 0, "open"),
             (0, .5, "round-half"), (0, 1, "round"), (.5, .5, "mix"))
    views = (("front", 0, 0), ("three-quarter", -36, 0), ("left", 90, 0),
             ("right", -90, 0), ("below", -15, -25), ("back", 180, 0))
    for a, o, name in cases:
        keys[OPEN].value, keys[ROUND].value = a, o
        for label, yaw, elev in views if name in {"open", "round"} else views[:1]:
            angle, tilt = math.radians(yaw), math.radians(elev)
            centre = Vector((.054, 0, .903))
            camera.ortho_scale = .160 if label in {"left", "right", "back"} else .114
            if camera.ortho_scale > .14:
                centre.z = .917
            view.location = centre + .58 * Vector((
                math.cos(angle) * math.cos(tilt), math.sin(angle) * math.cos(tilt), math.sin(tilt)))
            aim(view, centre)
            bpy.context.view_layer.update()
            scene.render.filepath = str(output / f"speech-{name}-{label}.png")
            bpy.ops.render.render(write_still=True)
    for key in POSES:
        keys[key].value = 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--materials", action="store_true")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    use_render_surface(scene)
    body = scene.objects[BODY]
    if args.materials:
        import portrait_materials
        portrait_materials.build(scene)
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    before, _ = mesh_surface(body, graph)
    before_keys = {key.name: coordinates(key) for key in body.data.shape_keys.key_blocks}
    if not any(name in before_keys for name in POSES):
        build(scene)
    if any(not np.array_equal(before_keys[name], coordinates(body.data.shape_keys.key_blocks[name]))
           for name in before_keys):
        raise RuntimeError("The builder changed a pre-existing shape key")
    audit(scene, body, before, output)
    if args.save:
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(args.save.resolve()), compress=True)
    if args.render:
        render(scene, body, output, args.samples)


if __name__ == "__main__":
    main()
