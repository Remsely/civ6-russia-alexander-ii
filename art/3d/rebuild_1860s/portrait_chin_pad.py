"""Refine the anterior chin pad on the jaw-fitted 1860s portrait."""
import bpy
import numpy as np

from face_sculpt import positions
from facial_pose import skin_surface, smoothstep
from portrait_brow_arch import PROFILE
from portrait_eye_registration import FRONT_Z, PIXEL
from portrait_groom_registration import write_offset
from portrait_motion_review import positions as strand_positions


MARKER = "1860s | Soft chin profile"


def displacement(points):
    x, y, z = points.T
    row = 361.5 - (z - FRONT_Z) / PIXEL
    side = np.abs(y)
    front = smoothstep(.061, .089, x) * (1 - smoothstep(.016, .034, side))
    # Keep the lower vermilion and labiomental fold in place. The front
    # of the chin sits just behind the plane of the lower lip in profile.
    pad = np.exp(-.5 * ((row - 444) / 14) ** 2) * smoothstep(417, 429, row)
    delta = np.zeros_like(points)
    delta[:, 0] = -.00142 * pad * front
    # The underside was nearly horizontal across the two shoulders. Turn
    # them up slightly into the cheeks while keeping the midline level.
    shoulder = np.exp(-.5 * ((side - .017) / .0065) ** 2)
    shoulder *= smoothstep(.002, .010, side)
    underside = np.exp(-.5 * ((row - 466) / 11) ** 2) * smoothstep(429, 445, row)
    delta[:, 2] = .00078 * front * shoulder * underside
    return delta


def apply(work):
    """Apply once after the mandibular fit and whisker repairs."""
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    if body.get("1860s | Chin pad"):
        raise ValueError("Rebuild the soft profile from the mandibular fit before the protruding chin pass")
    previous_scene, frame = bpy.context.window.scene, work.frame_current
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    previous_level = sculpt.levels
    try:
        bpy.context.window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        for obj in work.collection.children["Whiskers"].all_objects:
            points, _, _ = strand_positions(obj, graph)
            delta = displacement(points)
            if np.any(delta):
                write_offset(obj, delta)

        group = body.modifiers[PROFILE].node_group
        tables = {node.inputs["Object"].default_value.name: node.inputs["Object"].default_value.data
                  for node in group.nodes if node.bl_idname == "GeometryNodeObjectInfo"
                  and node.inputs["Object"].default_value is not None}
        inverse = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])
        for level in range(sculpt.render_levels + 1):
            sculpt.levels = level
            bpy.context.view_layer.update()
            points = skin_surface(body)
            table = tables[f"{PROFILE} L{level}"]
            if len(table.vertices) != len(points):
                raise ValueError(f"Chin pad needs the registered skin topology at level {level}")
            coords = positions(table) + displacement(points) @ inverse.T
            table.vertices.foreach_set("co", coords.astype("f").ravel())
            table.update()
        body[MARKER] = True
    finally:
        sculpt.levels = previous_level
        work.frame_set(frame)
        bpy.context.window.scene = previous_scene
        bpy.context.view_layer.update()
