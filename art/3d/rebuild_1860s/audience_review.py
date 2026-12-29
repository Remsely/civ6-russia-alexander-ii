"""Check the saved audience pose, its clothing fit and its return to rest."""

import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audience_pose import COAT, FOREARM, HAND, RIG


FRAMES = (1, 11, 35, 56, 69, 80, 109, 127, 144)
COORDINATE_TOLERANCE = 1e-6
SEAM_TOLERANCE = .0003


def evaluated_mesh(obj, graph):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        xyz = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", xyz)
        matrix = np.array(evaluated.matrix_world)
        xyz = xyz.reshape((-1, 3)) @ matrix[:3, :3].T + matrix[:3, 3]
        mesh.calc_loop_triangles()
        triangles = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices", triangles)
        return xyz, triangles.reshape((-1, 3))
    finally:
        evaluated.to_mesh_clear()


def combined_tree(objects, graph):
    points, triangles = [], []
    offset = 0
    for obj in objects:
        xyz, faces = evaluated_mesh(obj, graph)
        points.append(xyz)
        triangles.append(faces + offset)
        offset += len(xyz)
    return BVHTree.FromPolygons(np.concatenate(points), np.concatenate(triangles), all_triangles=True)


def region(mesh, z_min, z_max, y_min, y_max=1, side=0):
    xyz, triangles = mesh
    z = xyz[:, 2]
    y = xyz[:, 1] * side if side else np.abs(xyz[:, 1])
    use = (z > z_min) & (z < z_max) & (y > y_min) & (y < y_max)
    triangles = triangles[use[triangles].all(axis=1)]
    used, inverse = np.unique(triangles, return_inverse=True)
    points = xyz[used]
    faces = inverse.reshape((-1, 3))
    if len(faces) == 0:
        raise ValueError(f"Empty review region (z={z_min}–{z_max}, y={y_min}–{y_max}, side={side})")
    return BVHTree.FromPolygons(points, faces, all_triangles=True), faces


def self_crossings(tree, triangles):
    return sum(i < j and not set(triangles[i]).intersection(triangles[j])
               for i, j in tree.overlap(tree))


def seam_distances(tree, points):
    distances = [tree.find_nearest(point)[3] for point in points]
    return np.quantile(distances, [0, .5, 1]).tolist()


def fit(body, coat, cuffs, sabre, shoulder):
    skin_arms, skin_triangles = region(body, .36, .808, .065)
    sleeves, sleeve_triangles = region(coat, .365, .808, .08)
    hands, _ = region(body, .36, .50, .116)
    skirts, _ = region(coat, .365, .515, 0, .132)
    left_arm, _ = region(body, .36, .69, .082, side=1)
    left_coat, _ = region(coat, .38, .69, .082, side=1)
    shoulders, _ = region(coat, .66, .86, .05)
    contacts = {
        "sleeve_and_skin": len(sleeves.overlap(skin_arms)),
        "sleeve_self_crossings": self_crossings(sleeves, sleeve_triangles),
        "arm_self_crossings": self_crossings(skin_arms, skin_triangles),
        "hands_and_skirt": len(hands.overlap(skirts)),
        "left_arm_and_sabre": len(left_arm.overlap(sabre)),
    }
    # Static guard hardware, shoulder mounts and fitted cuff lining already
    # touch the dress in A-pose. Compare those interfaces to their own rest fit.
    inherited = {
        "left_coat_and_sabre": len(left_coat.overlap(sabre)),
        "shoulder_hardware_and_coat": len(shoulders.overlap(shoulder)),
    }
    cuff_fit = {}
    for suffix, side in (("L", 1), ("R", -1)):
        points, triangles = cuffs[suffix]
        cuff = BVHTree.FromPolygons(points, triangles, all_triangles=True)
        skin, _ = region(body, .43, .60, .12, side=side)
        wool, _ = region(coat, .48, .61, .12, side=side)
        contacts[f"cuff_{suffix}_and_skin"] = len(cuff.overlap(skin))
        inherited[f"cuff_{suffix}_and_sleeve"] = len(cuff.overlap(wool))
        cuff_fit[suffix] = {"skin_distances_H": seam_distances(skin, points),
                            "sleeve_distances_H": seam_distances(wool, points)}
    return {"crossings": contacts, "inherited_contacts": inherited, "cuff_fit": cuff_fit}


def displacement(first, second):
    if first.shape != second.shape:
        raise ValueError(f"Geometry changed topology across frames: {first.shape}, {second.shape}")
    return float(np.linalg.norm(first - second, axis=1).max())


def rest_agreement(obj, rig, graph, update):
    modifier = next(mod for mod in obj.modifiers if mod.type == "ARMATURE" and mod.object == rig)
    with_modifier = evaluated_mesh(obj, graph)[0]
    enabled = modifier.show_viewport
    try:
        modifier.show_viewport = False
        update()
        return displacement(with_modifier, evaluated_mesh(obj, graph)[0])
    finally:
        modifier.show_viewport = enabled
        update()


def review(scene, report):
    rig = scene.objects[RIG]
    if (scene.frame_start, scene.frame_end) != (FRAMES[0], FRAMES[-1]):
        raise ValueError("Expected a 144-frame audience performance")
    body, coat = scene.objects["Alexander II | Body"], scene.objects[COAT]
    cuffs = {side: scene.objects[f"Tunic | Scarlet cuff.{side}"] for side in ("L", "R")}
    cuff_parts = [obj for obj in scene.objects
                  if obj.name.startswith(("Tunic | Scarlet cuff.", "Tunic | Cuff "))]
    sabre = [obj for obj in scene.objects if obj.name.startswith("Dress sabre.L")
             and not any(part in obj.name for part in ("hanger", "belt ring", "scabbard ring"))]
    shoulder = [obj for obj in scene.objects if obj.name.startswith(("Epaulette.", "Aiguillette."))]
    update = bpy.context.view_layer.update
    graph = bpy.context.evaluated_depsgraph_get()
    rig.data.pose_position = "REST"
    scene.frame_set(FRAMES[0])
    neutral_body = evaluated_mesh(body, graph)
    neutral_coat = evaluated_mesh(coat, graph)
    neutral_cuffs = {side: evaluated_mesh(obj, graph) for side, obj in cuffs.items()}
    sabre_tree = combined_tree(sabre, graph)
    shoulder_tree = combined_tree(shoulder, graph)
    rest = report["rest_fit"] = fit(neutral_body, neutral_coat, neutral_cuffs, sabre_tree, shoulder_tree)
    report["rest_modifier_delta_H"] = {obj.name: rest_agreement(obj, rig, graph, update)
                                       for obj in (body, coat)}
    # The cuff parts are rigidly attached to bones. Their unparented world
    # transforms remain in matrix_basis, so compare to those authored matrices.
    report["rest_cuff_transform_delta"] = {
        obj.name: float(np.max(np.abs(np.array(obj.matrix_world) - np.array(obj.matrix_basis))))
        for obj in cuff_parts
    }
    errors = report["errors"]
    if any(value > COORDINATE_TOLERANCE for value in report["rest_modifier_delta_H"].values()):
        errors.append("Rest Position deforms the registered body or broadcloth")
    if any(value > COORDINATE_TOLERANCE for value in report["rest_cuff_transform_delta"].values()):
        errors.append("Rest Position moves a cuff from its registered transform")
    if any(rest["crossings"].values()):
        errors.append("Unexpected crossing in the registered rest geometry")
    frames = report["frames"] = {}
    for frame in FRAMES:
        rig.data.pose_position = "REST"
        scene.frame_set(frame)
        bare = evaluated_mesh(body, graph)[0]
        head = bare[:, 2] > .79
        rig.data.pose_position = "POSE"
        scene.frame_set(frame)
        body_mesh = evaluated_mesh(body, graph)
        coat_mesh = evaluated_mesh(coat, graph)
        cuff_meshes = {side: evaluated_mesh(obj, graph) for side, obj in cuffs.items()}
        frame_fit = frames[frame] = fit(body_mesh, coat_mesh, cuff_meshes, sabre_tree, shoulder_tree)
        frame_fit["head_and_high_neck_delta_H"] = displacement(bare[head], body_mesh[0][head])
        if frame_fit["head_and_high_neck_delta_H"] > COORDINATE_TOLERANCE:
            errors.append(f"Frame {frame}: the audience rig changed the head and high neck")
        for name, count in frame_fit["crossings"].items():
            if count:
                errors.append(f"Frame {frame}: {name} has {count} triangle crossings")
        for name, count in frame_fit["inherited_contacts"].items():
            if count > rest["inherited_contacts"][name]:
                errors.append(f"Frame {frame}: {name} added triangle contacts relative to rest")
        for side, distances in frame_fit["cuff_fit"].items():
            for name, values in distances.items():
                if np.max(np.abs(np.array(values) - rest["cuff_fit"][side][name])) > SEAM_TOLERANCE:
                    errors.append(f"Frame {frame}: cuff {side} shifted relative to its {name.split('_')[0]}")
        evaluated = rig.evaluated_get(graph)
        frame_fit["right_joints_H"] = {
            joint: list(evaluated.matrix_world @ evaluated.pose.bones[name + ".R"].head)
            for joint, name in (("elbow", FOREARM), ("wrist", HAND))
        }
        if frame in (FRAMES[0], FRAMES[-1]):
            mesh_points = {obj.name: evaluated_mesh(obj, graph)[0] for obj in cuff_parts}
            mesh_points.update({body.name: body_mesh[0], coat.name: coat_mesh[0]})
            if frame == FRAMES[0]:
                start_points = mesh_points
                report["cuff_drop_from_rest_H"] = {
                    side: displacement(neutral_cuffs[side][0], mesh[0])
                    for side, mesh in cuff_meshes.items()
                }
            else:
                report["loop_delta_H"] = {name: displacement(start_points[name], points)
                                          for name, points in mesh_points.items()}
    if any(delta < .035 for delta in report["cuff_drop_from_rest_H"].values()):
        errors.append("One or both arms stayed close to the setup A-pose")
    if any(delta > COORDINATE_TOLERANCE for delta in report["loop_delta_H"].values()):
        errors.append("The pose at frame 144 differs from frame 1")
    report["right_joint_travel_H"] = {}
    for joint, minimum in (("elbow", .004), ("wrist", .018)):
        positions = np.array([frame["right_joints_H"][joint] for frame in frames.values()])
        travel = float(np.linalg.norm(positions - positions[0], axis=1).max())
        report["right_joint_travel_H"][joint] = travel
        if travel < minimum:
            errors.append(f"The right {joint} did not move through the audience gesture")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="JSON report path")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    scene = bpy.data.scenes["AUDIENCE"]
    bpy.context.window.scene = scene
    rig = scene.objects[RIG]
    frame, pose = scene.frame_current, rig.data.pose_position
    report = {"source": bpy.data.filepath, "scene": scene.name, "errors": []}
    try:
        review(scene, report)
    finally:
        rig.data.pose_position = pose
        scene.frame_set(frame)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if report["errors"]:
        raise ValueError("\n".join(report["errors"]))
    print(f"Audience fit, neutral pose and motion verified across {len(FRAMES)} frames: {args.output}")


if __name__ == "__main__":
    main()
