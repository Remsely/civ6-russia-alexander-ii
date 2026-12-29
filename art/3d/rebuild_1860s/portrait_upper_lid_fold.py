"""Fit the supratarsal fold and upper aperture to the registered head plates."""

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from facial_pose import bind_roots, connect, coordinates, root_motion, skin_surface
from portrait_brow_arch import PROFILE
from portrait_eye_registration import PIXEL
from portrait_lid_likeness import add_field
from portrait_lid_surface import lid_coordinates
from portrait_motion_review import positions
from portrait_oblique_orbit import chart, quintic


MARKER = "1860s | Registered upper lid folds"
STATIONS = (28, 37, 43, 49, 56, 63, 70, 76, 80)
# The fitted open shape gives way to the existing contact pose before the
# opposing wet surfaces start to meet, including at the coarse sculpt levels.
OPEN_WEIGHT = "max(0, 1-pose/.70)**2"


def open_plate(points, edges, centre, side, level):
    sign = 1 if side == "L" else -1
    x, signed, row = chart(points)
    u = sign * signed
    distance, _ = lid_coordinates(points, edges, centre, sign, subdivision=level)
    forward = quintic(.071, .079, x)
    lateral = quintic(28, 44, u) * (1 - quintic(72, 80, u))
    delta = np.zeros_like(points)

    if side == "L":
        # Move the existing fold through the height of the pretarsal skin.
        # Both ends of the vertical map are fixed at the hood and wet lip.
        fold = np.interp(u, STATIONS, (265, 261, 257.9, 255.8, 255, 255.5, 256.7, 258.2, 259.2))
        wet = np.interp(u, STATIONS, (270, 268, 264, 261, 259, 259.5, 262.1, 265.8, 268.5))
        warp = quintic(fold - 9, fold, row) * (1 - quintic(fold, wet - .35, row))
        dry = quintic(.00045, .00115, distance)
        rise = np.interp(u, STATIONS, (0, 1.35, 2.45, 2.9, 3.15, 2.7, 1.9, .8, 0))
        delta[:, 2] = PIXEL * rise * warp * dry * forward * lateral
    else:
        # In a three-quarter view the iris sits under the outer half of the
        # upper lid. Lift that bank along the globe, and bring the medial
        # slope down slightly where it is high in both reference views.
        # The correction dies out before the canthi.
        wet = np.interp(u, STATIONS, (270, 268, 264.6, 261.4, 259, 259.2, 261.75, 265.5, 269))
        rise = np.interp(u, STATIONS, (0, 0, 0, -.35, -.25, 1.03, 2.45, 3.2, 0))
        bank = quintic(-8.8, -1.5, row - wet) * (1 - quintic(.85, 3.7, row - wet))
        # Carry the lining of the fold with the lip, where adjacent layers
        # would intersect if only the outer strip moved.
        bank *= quintic(-.0044, -.0027, distance)
        height = PIXEL * rise * bank * forward * lateral
        delta[:, 2] = height
        slope = (points[:, 2] - centre[2]) / np.maximum(x - centre[0], .002)
        # Leave clearance for the lash arc as the tarsal plate starts down.
        delta[:, 0] = height * (.20 - .60 * np.clip(slope, -.25, .65))
    return delta


def follow_left_fold(brow, blink, points, faces, delta):
    """Keep the adjacent brow follicles on the dry surface during a blink."""
    graph = bpy.context.evaluated_depsgraph_get()
    hair, starts, ends = positions(brow, graph)
    tree = BVHTree.FromPolygons(points, faces, all_triangles=True)
    binding = bind_roots(hair[starts], tree, faces, points)
    offset = np.repeat(root_motion(binding, delta), ends - starts + 1, axis=0)
    local = offset @ np.linalg.inv(np.asarray(brow.matrix_world)[:3, :3]).T
    basis = brow.data.shape_keys.reference_key
    follow = brow.shape_key_add(name="Upper fold attachment", from_mix=False)
    follow.data.foreach_set("co", (coordinates(basis) + local).astype("f").ravel())
    connect(follow, blink.id_data, blink.name)
    driver = brow.data.shape_keys.animation_data.drivers.find(follow.path_from_id("value")).driver
    driver.type = "SCRIPTED"
    driver.expression = OPEN_WEIGHT


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    group = body.modifiers[PROFILE].node_group
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    rig = work.objects["Alexander II | Audience rig"]
    original_scene = bpy.context.window.scene
    original_frame, original_level, original_pose = work.frame_current, sculpt.levels, rig.data.pose_position
    blinks = {side: keys.key_blocks["Blink."+side] for side in "LR"}
    values = {side: key.value for side, key in blinks.items()}
    lookup = {len(node.inputs["Object"].default_value.data.vertices): node for node in group.nodes
              if node.bl_idname == "GeometryNodeObjectInfo"}
    moves = {}
    for node in group.nodes:
        if node.bl_idname == "GeometryNodeSetPosition":
            condition = node.inputs["Selection"].links[0].from_node
            count = next(pin.default_value for pin in condition.inputs if pin.enabled and pin.name == "B")
            moves[count] = node
    try:
        bpy.context.window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        animation.action = None
        for key in blinks.values():
            key.value = 0
        for level in range(sculpt.render_levels + 1):
            sculpt.levels = level
            bpy.context.view_layer.update()
            points, faces = skin_surface(body, triangles=True)
            mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            edges = np.empty((len(mesh.edges), 2), dtype="i")
            mesh.edges.foreach_get("vertices", edges.ravel())
            inverse = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])
            for side, key in blinks.items():
                centre = np.asarray(work.objects["Eye."+side].matrix_world.translation)
                delta = open_plate(points, edges, centre, side, level)
                add_field(group, lookup[len(points)], moves[len(points)], delta @ inverse.T,
                          "Upper lid fold " + side, key, OPEN_WEIGHT, driver_name="pose")
                if side == "L" and level == sculpt.render_levels:
                    follow_left_fold(work.objects["Brows | L | Arch fibers"], key, points, faces, delta)
        body[MARKER] = True
    finally:
        for side, key in blinks.items():
            key.value = values[side]
        animation.action = action
        if slot:
            animation.action_slot = slot
        sculpt.levels = original_level
        rig.data.pose_position = original_pose
        work.frame_set(original_frame)
        bpy.context.window.scene = original_scene
        bpy.context.view_layer.update()
