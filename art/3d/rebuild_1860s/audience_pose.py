"""Bind the tailored sleeves and hands to the six-second audience performance."""

from math import radians

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

from facial_pose import smoothstep


RIG = "Alexander II | Audience rig"
COLLECTION = "Audience motion"
ANCHOR = "Audience | Torso"
COAT = "Tunic | Broadcloth body"
ARM = "Audience | Upper arm"
FOREARM = "Audience | Forearm"
HAND = "Audience | Hand"

# Positions measured through the centers of the body cage and the tailored sleeve.
# Coordinates are expressed in figure space with +X forward and +Y to his left.
SHOULDER = (.031, .109, .777)
ELBOW = (.013, .169, .623)
WRIST = (.032, .215, .520)
PALM = (.037, .233, .480)

# Frame, inward upper-arm angle, forward upper-arm angle, elbow flex,
# wrist pronation and wrist flex in degrees. The right hand carries the gesture;
# the left follows more quietly with room for the dress sabre.
PERFORMANCE = {
    "L": (
        (1, 10, -3, 11, 1, -2),
        (19, 10.4, -2.7, 12, 1, -1),
        (38, 10, -2.1, 13, 2, -1),
        (56, 9.7, -2.8, 11, 1, -3),
        (73, 10.1, -3.6, 10, -1, -3),
        (91, 10, -3, 11, 0, -2),
        (110, 9.5, -2.3, 13, 2, 0),
        (128, 9.8, -2.7, 12, 1, -1),
        (144, 10, -3, 11, 1, -2),
    ),
    "R": (
        (1, 13.8, -4, 10, -2, 0),
        (19, 13.8, -3, 11, -1, 1),
        (38, 12.5, -1.5, 17, 5, 4),
        (55, 13.5, -3, 12, 1, 1),
        (73, 14, -4.7, 9, -3, -1),
        (91, 13.8, -4, 10, -2, 0),
        (109, 11.7, -1, 23, 7, 5),
        (125, 12.8, -2, 15, 4, 2),
        (144, 13.8, -4, 10, -2, 0),
    ),
}


def side_point(point, side):
    x, y, z = point
    return Vector((x, side * y, z))


def make_rig(scene):
    armature = bpy.data.armatures.new(RIG)
    rig = bpy.data.objects.new(RIG, armature)
    collection = bpy.data.collections.new(COLLECTION)
    for view in bpy.data.scenes:
        if view.objects.get(COAT) is scene.objects[COAT]:
            view.collection.children.link(collection)
    collection.objects.link(rig)
    rig.show_in_front = True
    # Keep the bones accessible in Pose Mode without obstructing the dressed figure.
    rig.display_type = "WIRE"
    armature.display_type = "STICK"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    anchor = armature.edit_bones.new(ANCHOR)
    anchor.head, anchor.tail = (.025, 0, .60), (.025, 0, .75)
    for suffix, side in (("L", 1), ("R", -1)):
        parent = anchor
        for name, start, end in (
            (ARM, SHOULDER, ELBOW), (FOREARM, ELBOW, WRIST), (HAND, WRIST, PALM),
        ):
            bone = armature.edit_bones.new(f"{name}.{suffix}")
            bone.head, bone.tail = side_point(start, side), side_point(end, side)
            bone.parent = parent
            bone.use_connect = parent != anchor
            parent = bone
    bpy.ops.object.mode_set(mode="OBJECT")
    armature.bones[ANCHOR].hide_select = True
    return rig


def skin_weights(obj, bind_hands):
    points = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", points)
    matrix = np.array(obj.matrix_world)
    points = points.reshape((-1, 3)) @ matrix[:3, :3].T + matrix[:3, 3]
    _, y, z = points.T
    # The weight surface is shared by skin and broadcloth. It fades across
    # the armscye and below the caps, keeping the shoulder furniture seated.
    seam_height = (.45, .58, .624, .648, .673, .720, .774)
    inner = np.interp(z, seam_height, (.125, .106, .102, .097, .090, .080, .080))
    outer = np.interp(z, seam_height, (.147, .147, .132, .133, .143, .140, .133))
    if bind_hands:
        # The tailoring has extra ease at the inner upper arm. Keep the
        # underlying anatomy from compressing the lining along that fold.
        ease = .009 * smoothstep(.625, .647, z) * (1 - smoothstep(.666, .698, z))
        inner += ease
        outer += ease
    arm = smoothstep(inner, outer, abs(y)) * (1 - smoothstep(.652, .777, z))
    result = {ANCHOR: 1 - arm}
    for suffix, side in (("L", 1), ("R", -1)):
        weight = arm * (y * side > 0)
        elbow = np.array(side_point(ELBOW, side))
        wrist = np.array(side_point(WRIST, side))
        axis = (wrist - elbow) / np.linalg.norm(wrist - elbow)
        across_elbow = smoothstep(-.035, .039, (points - elbow) @ axis)
        across_wrist = smoothstep(.011, .029, (points - wrist) @ axis) if bind_hands else 0.0
        result[f"{ARM}.{suffix}"] = weight * (1 - across_elbow)
        result[f"{FOREARM}.{suffix}"] = weight * across_elbow * (1 - across_wrist)
        if bind_hands:
            result[f"{HAND}.{suffix}"] = weight * across_wrist
    return result


def bind_mesh(obj, rig, bind_hands=False):
    for name, weights in skin_weights(obj, bind_hands).items():
        group = obj.vertex_groups.new(name=name)
        rigid = np.flatnonzero(weights >= 1)
        if len(rigid):
            group.add(rigid.tolist(), 1, "REPLACE")
        for index in np.flatnonzero((weights > 0) & (weights < 1)):
            group.add([int(index)], float(weights[index]), "REPLACE")
    modifier = obj.modifiers.new("Audience | Arm deformation", "ARMATURE")
    modifier.object = rig
    modifier.use_deform_preserve_volume = True
    if not bind_hands:
        # Generate the new lining against the deformed shell.
        thickness = next(i for i, item in enumerate(obj.modifiers) if item.type == "SOLIDIFY")
        obj.modifiers.move(len(obj.modifiers) - 1, thickness)


def attach_cuff(obj, rig, suffix):
    # The entire cuff lies below the sleeve's elbow blend. Using one bone
    # transform preserves the fitted scarlet, braid and embroidery together.
    bone = rig.pose.bones[f"{FOREARM}.{suffix}"]
    world = obj.matrix_world.copy()
    inverse = (rig.matrix_world @ bone.matrix @ Matrix.Translation((0, bone.length, 0))).inverted()
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = bone.name
    obj.matrix_parent_inverse = inverse
    obj.matrix_basis = world


def rotation_in_rest_space(bone, rotation):
    rest = bone.bone.matrix_local.to_quaternion()
    return rest.inverted() @ rotation @ rest


def animate(rig):
    for suffix, angles in PERFORMANCE.items():
        side = 1 if suffix == "L" else -1
        upper, forearm, hand = (rig.pose.bones[f"{name}.{suffix}"] for name in (ARM, FOREARM, HAND))
        for bone in (upper, forearm, hand):
            bone.rotation_mode = "QUATERNION"
        for frame, inward, reach, flex, roll, palm in angles:
            upper.rotation_quaternion = rotation_in_rest_space(
                upper, Euler((radians(-side * inward), radians(-reach), 0), "XYZ").to_quaternion()
            )
            forearm.rotation_quaternion = rotation_in_rest_space(
                forearm, Euler((0, radians(-flex), 0), "XYZ").to_quaternion()
            )
            hand.rotation_quaternion = Euler((radians(palm), radians(side * roll), 0), "XYZ").to_quaternion()
            for bone in (upper, forearm, hand):
                bone.keyframe_insert("rotation_quaternion", frame=frame, group=bone.name)
    animation = rig.animation_data
    animation.action.name = "Alexander II | Audience arms and hands"
    curves = animation.action.layers[0].strips[0].channelbag(animation.action_slot).fcurves
    for curve in curves:
        for key in curve.keyframe_points:
            key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
        # The equal poses at frames 1 and 144 also have zero angular velocity.
        for index in (0, len(curve.keyframe_points) - 1):
            key = curve.keyframe_points[index]
            key.handle_left_type = key.handle_right_type = "FREE"
            key.handle_left.y = key.handle_right.y = key.co.y
        curve.update()


def build(scene):
    """Pose the shared figure. Set the rig's armature to Rest Position for overlays."""
    if RIG in bpy.data.objects:
        raise ValueError(f"Audience motion already exists: {RIG}")
    bpy.context.window.scene = scene
    scene.frame_set(1)
    view_layer = bpy.context.view_layer
    previous = view_layer.objects.active
    rig = make_rig(scene)
    view_layer.update()
    bind_mesh(scene.objects["Alexander II | Body"], rig, bind_hands=True)
    bind_mesh(scene.objects[COAT], rig)
    for obj in scene.collection.children["Tunic"].all_objects:
        if obj.name.startswith(("Tunic | Scarlet cuff.", "Tunic | Cuff ")):
            suffix = obj.name.split(".", 1)[1][0]
            attach_cuff(obj, rig, suffix)
    animate(rig)
    scene.frame_set(1)
    view_layer.objects.active = previous
    return rig
