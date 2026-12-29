"""Check the saved head action, intact facial poses and fitted collar in Blender."""

import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from facial_pose import bind_roots, root_motion, skin_surface
import portrait_motion as motion
from review_foundation import eye_check


FRAMES = (1, 11, 35, 52, 69, 109, 127, 144)
WINKS = {"Wink.L": (35, 1, 0), "Wink.R": (69, 0, 1)}
COLLAR_PARTS = ("Tunic | Scarlet standing collar", "Tunic | Collar underlap")
HEAD_PARTS = ("Eye.L", "Eye.R", "Mouth | Upper teeth", "Mouth | Tongue")


def positions(obj, graph):
    ev = obj.evaluated_get(graph)
    matrix = np.array(ev.matrix_world)
    if obj.type == "CURVE":
        curve = obj.to_curve(graph, apply_modifiers=True)
        try:
            splines = [(s.bezier_points, 3) if s.type == "BEZIER" else (s.points, 4)
                       for s in curve.splines]
            sizes = np.array([len(points) for points, _ in splines])
            starts = np.cumsum(sizes) - sizes
            vertices = np.empty((sum(sizes), 3), dtype=np.float32)
            for (points, stride), start, size in zip(splines, starts, sizes):
                array = np.empty(size * stride, dtype=np.float32)
                points.foreach_get("co", array)
                vertices[start:start+size] = array.reshape(-1, stride)[:, :3]
            ends = starts + sizes - 1
        finally:
            obj.to_curve_clear()
    else:
        mesh = ev.to_mesh()
        try:
            vertices = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
            mesh.vertices.foreach_get("co", vertices)
            vertices = vertices.reshape(-1, 3)
        finally:
            ev.to_mesh_clear()
        starts = ends = None
    return vertices @ matrix[:3, :3].T + matrix[:3, 3], starts, ends


def maximum(a, b):
    return float(np.linalg.norm(a - b, axis=1).max(initial=0))


def surface(points, triangles):
    return BVHTree.FromPolygons(points, triangles, all_triangles=True)


def outer_collar(obj):
    # Solidify extends the liner inwards. The raw patches are the surfaces
    # visible in the finished scene, so internal liner contact is immaterial.
    obj.data.calc_loop_triangles()
    return surface([obj.matrix_world @ v.co for v in obj.data.vertices],
                   [tuple(tri.vertices) for tri in obj.data.loop_triangles])


def exercise(work, portrait, rig, preview):
    body = work.objects["Alexander II | Body"]
    parts = [work.objects[name] for name in HEAD_PARTS]
    lashes = [obj for side in ("L","R") if (obj := work.objects.get("Lashes | "+side)) is not None]
    parts.extend(lashes)
    groom = [obj for group in ("Scalp", "Brows", "Whiskers")
             for obj in work.collection.children[group].all_objects]
    stationary = [obj for obj in work.objects if obj.type in ("MESH", "CURVE")
                  and obj not in parts + groom + [body]]
    face_keys = body.data.shape_keys
    face_action = face_keys.animation_data.action
    face_slot = face_keys.animation_data.action_slot
    # An anatomic front view stays fixed relative to the skull, isolating
    # actual lid occlusion from foreshortening when the head turns.
    camera_data = portrait.camera.data.copy()
    camera = bpy.data.objects.new("Motion test camera", camera_data)
    work.collection.objects.link(camera)
    camera.data.ortho_scale = .205
    target = Vector((.03, 0, .923))
    camera_neutral = Matrix.Translation(target + Vector((2., 0, 0)))
    camera_neutral @= Vector((-1, 0, 0)).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    original_size = (work.render.resolution_x, work.render.resolution_y)
    work.render.resolution_x, work.render.resolution_y = 480, 480

    def set_pose(case):
        if isinstance(case, int):
            if face_keys.animation_data.action is None:
                face_keys.animation_data.action = face_action
                face_keys.animation_data.action_slot = face_slot
            work.frame_set(case)
        else:
            if face_keys.animation_data.action:
                work.frame_set(1)
                face_keys.animation_data.action = None
            frame, left, right = WINKS[case]
            work.frame_set(frame)
            face_keys.key_blocks["Blink.L"].value = left
            face_keys.key_blocks["Blink.R"].value = right
            bpy.context.view_layer.update()

    def read_pose(case, head_transform):
        set_pose(case)
        transform = head_transform()
        camera.matrix_world = transform @ camera_neutral
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        eyes = {name: row["visible_front_pixels"] for name, row in eye_check(work, camera).items()}
        meshes = {obj.name: positions(obj, graph) for obj in [*parts, *groom]}
        return skin_surface(body), meshes, eyes, np.array(transform)

    set_pose(1)
    rig_animation = rig and rig.animation_data
    rig_action = rig_animation and rig_animation.action
    rig_slot = rig_animation and rig_animation.action_slot
    if rig:
        rig_animation.action = None
        rig.pose.bones[motion.HEAD].rotation_euler = (0, 0, 0)
        rig[motion.SWAY] = 0.0
        rig.update_tag()
    bpy.context.view_layer.update()
    neutral, triangles = skin_surface(body, triangles=True)
    skin = surface(neutral, triangles)
    in_neck = (neutral[:, 2] >= .802) & (neutral[:, 2] <= .875)
    neck_triangles = triangles[in_neck[triangles].any(axis=1)]
    edges = np.concatenate([neck_triangles[:, [0, 1]], neck_triangles[:, [1, 2]],
                            neck_triangles[:, [2, 0]]])
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    collars = {name: outer_collar(work.objects[name]) for name in COLLAR_PARTS}
    cases = (*FRAMES, *WINKS)
    baseline = {case: read_pose(case, lambda: Matrix.Identity(4)) for case in cases}
    # Compare the costume at the identical arm pose with the neck action off.
    # The cuffs and sleeves follow a separate, simultaneous audience gesture.
    costume = {}
    for frame in (35,69,109):
        set_pose(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        costume[frame] = {obj.name: positions(obj,graph)[0] for obj in stationary}
    anchors = {name: bind_roots(mesh[root], skin, triangles, neutral)
               for name, (mesh, root, _) in baseline[1][1].items() if root is not None}

    set_pose(1)
    if rig:
        rig_animation.action = rig_action
        rig_animation.action_slot = rig_slot
    else:
        rig = motion.build(work, portrait)
    check_scenes = (work, portrait) if preview else tuple(
        scene for scene in bpy.data.scenes if scene.name in ("WORK", "PORTRAIT", "AUDIENCE"))
    if any(scene.objects.get(rig.name) != rig for scene in check_scenes):
        raise ValueError("The head rig must be shared by the character scenes")
    if tuple(rig.animation_data.action.frame_range) != (1, 144):
        raise ValueError("Expected a 144-frame head action")
    rest_inverse = rig.pose.bones[motion.HEAD].bone.matrix_local.inverted()

    def evaluated_transform():
        ev = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return ev.matrix_world @ ev.pose.bones[motion.HEAD].matrix @ rest_inverse @ ev.matrix_world.inverted()

    report, failures = {}, []
    for case in cases:
        old, old_meshes, old_eyes, _ = baseline[case]
        points, meshes, eyes, transform = read_pose(case, evaluated_transform)
        rotate, shift = transform[:3, :3], transform[:3, 3]
        angle = np.degrees(np.arccos(np.clip((np.trace(rotate)-1)/2, -1, 1)))
        rigid = old[:, 2] >= .861
        fixed = (old[:, 2] <= .79) | (abs(old[:, 1]) >= .125)
        neck = surface(points, neck_triangles)
        old_neck = surface(old, neck_triangles)
        lengths = np.linalg.norm(np.diff(old[edges], axis=1)[:, 0], axis=1)
        new_lengths = np.linalg.norm(np.diff(points[edges], axis=1)[:, 0], axis=1)
        long = lengths > .00025
        row = {
            "head_angle_degrees": float(angle),
            "strand_lag": rig.evaluated_get(bpy.context.evaluated_depsgraph_get())[motion.SWAY],
            "max_body_motion": maximum(points, old),
            "head_skin_rigid_error": maximum(points[rigid], old[rigid] @ rotate.T + shift),
            "stationary_skin_error": maximum(points[fixed], old[fixed]),
            "neck_edge_ratios": np.quantile(new_lengths[long] / lengths[long], [0, .01, .5, .99, 1]).tolist(),
            "visible_eye_pixels": eyes,
            "visible_eye_pixels_before_turn": old_eyes,
            "tongue_travel_before_turn": maximum(old_meshes[HEAD_PARTS[-1]][0],
                                                  baseline[1][1][HEAD_PARTS[-1]][0]),
            "outside_collar_contacts": {name: len(outside.overlap(neck))
                                        for name, outside in collars.items()},
            "outside_collar_contacts_before_turn": {name: len(outside.overlap(old_neck))
                                                    for name, outside in collars.items()},
            "parts": {},
        }
        report[str(case)] = row
        for name, (vertices, roots, tips) in meshes.items():
            original = old_meshes[name][0]
            expected = original @ rotate.T + shift
            part = row["parts"][name] = {"rigid_error": maximum(vertices, expected)}
            if roots is not None:
                # Carry the follicle's offset from its surface anchor by the
                # same rigid rotation before comparing it to the skin.
                offset = original[roots] - root_motion(anchors[name], old)
                anchored = root_motion(anchors[name], points) + offset @ rotate.T
                part["root_rigid_error"] = maximum(vertices[roots], expected[roots])
                part["root_slip"] = maximum(vertices[roots], anchored)
                part["tip_lag"] = maximum(vertices[tips], expected[tips])

        issues = []
        if row["head_skin_rigid_error"] > .000045 or row["stationary_skin_error"] > .000001:
            issues.append("head surface or stationary body")
        if any(row["outside_collar_contacts"].values()):
            issues.append("skin crosses the outside of the collar")
        if any(abs(eyes[name] - old_eyes[name]) > 2 for name in eyes):
            issues.append("lid coverage differs from the unturned face")
        if case == 11 and any(area > 2 for area in eyes.values()):
            issues.append("blink leaves an eye open")
        if case in WINKS and eyes[f"Eye.{case[-1]}"] > 2:
            issues.append("winking eye remains open")
        if case in (109, 127) and row["tongue_travel_before_turn"] < .001:
            issues.append("the vowel does not drive the tongue")
        if any(row["parts"][name]["rigid_error"] > .000001 for name in HEAD_PARTS):
            issues.append("eye or mouth part detached")
        for obj in lashes:
            if row["parts"][obj.name]["rigid_error"] > .000045:
                issues.append(f"{obj.name} detached from the moving lid")
        for obj in groom:
            part = row["parts"][obj.name]
            if obj.type == "CURVE" and (part["root_rigid_error"] > .000001 or part["root_slip"] > .00005):
                issues.append(f"follicle moved on {obj.name}")
            if case in (1, 144) and part["rigid_error"] > .000001:
                issues.append(f"groom moved at rest on {obj.name}")
        if case in (1, 144) and (row["max_body_motion"] > .000001 or row["strand_lag"] != 0):
            issues.append("loop endpoint is non-neutral")
        if case in (35, 69) and not 5 < angle < 7:
            issues.append("turn is outside the expected 5–7 degree range")
        if case == 52 and max(part.get("tip_lag", 0) for part in row["parts"].values()) < .00005:
            issues.append("strand tips have no follow-through")
        if case in (35, 69, 109):
            graph = bpy.context.evaluated_depsgraph_get()
            movement = {obj.name: maximum(positions(obj, graph)[0], costume[case][obj.name])
                        for obj in stationary}
            most_moved = max(movement, key=movement.get)
            row["wardrobe_max_motion"] = movement[most_moved]
            if row["wardrobe_max_motion"] > .000001:
                issues.append(f"wardrobe moved with the head: {most_moved}")
        failures.extend(f"{case}: {issue}" for issue in issues)
        print(f"{case}: angle {angle:.2f}, collar {row['outside_collar_contacts']}, eye pixels {eyes}",
              flush=True)

    bpy.data.objects.remove(camera, do_unlink=True)
    bpy.data.cameras.remove(camera_data)
    work.render.resolution_x, work.render.resolution_y = original_size
    set_pose(1)
    if preview:
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(preview), compress=True)
    return report, failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--build-preview", type=Path,
                        help="Create a rigged review copy from an unrigged dressed portrait")
    parser.add_argument("--library", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if args.library:
        if bpy.data.filepath or args.build_preview:
            parser.error("Library replay requires a fresh process and no preview")
        with bpy.data.libraries.load(str(args.library), link=False) as (available, requested):
            requested.scenes = list(available.scenes)
    original = (args.library or Path(bpy.data.filepath)).resolve()
    report_path = args.report.resolve()
    preview = args.build_preview and args.build_preview.resolve()
    if preview == original or report_path == original or preview == report_path:
        raise ValueError("The report and preview need their own output paths")
    work, portrait = bpy.data.scenes["WORK"], bpy.data.scenes["PORTRAIT"]
    bpy.context.window.scene = work
    rig = work.objects.get(motion.RIG)
    if bool(rig) == bool(preview):
        raise ValueError("Pass --build-preview exactly when the loaded file has no rig")
    import portrait_strand_audit as strands
    groom = strands.audit([work.collection.children[name] for name in strands.GROUPS]) if rig else None
    report, failures = exercise(work, portrait, rig, preview)
    report_path.write_text(json.dumps({"source": str(original), "cases": report, "failures": failures, "groom": groom},
                                      indent=2), encoding="utf-8")
    if failures:
        raise RuntimeError("\n".join(failures))


if __name__ == "__main__":
    main()
