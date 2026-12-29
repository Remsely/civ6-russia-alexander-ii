"""Carry the lower cheeks into a broader, rounded chin on the 1860s portrait."""
import bpy
import numpy as np

from face_sculpt import positions as mesh_positions
from facial_pose import skin_surface, smoothstep
from portrait_brow_arch import PROFILE
from portrait_eye_registration import FRONT_Z, PIXEL
from portrait_groom_registration import write_offset
from portrait_motion_review import positions as strand_positions


MARKER = "1860s | Mandibular body and chin"


def displacement(points):
    x, y, z = points.T
    u = np.abs(y) / PIXEL
    row = 361.5 - (z - FRONT_Z) / PIXEL
    # In frontal registration the mouth seam is at row 400 and the inferior
    # chin at about 478. The two sides of the chin turn back too soon,
    # even where the width at the rear of the mandible is already adequate.
    chin = (smoothstep(417, 441, row) * (1 - smoothstep(478, 501, row))
            * smoothstep(.061, .085, x))
    front_arc = np.exp(-.5 * (u / 58)**2)
    # Carry the buccal and mandibular envelope progressively out from under
    # the corners of the mouth. The posterior ramus fades into the ear.
    jaw = (smoothstep(345, 412, row) * (1 - smoothstep(445, 497, row))
           * smoothstep(55, 96, u) * smoothstep(.017, .056, x))
    side = np.tanh(y / .010)
    delta = np.zeros_like(points)
    delta[:, 1] = .37 * y * front_arc * chin + .00265 * side * jaw
    # Support the surface between the paired mental tubercles and the jaw.
    # Its midline keeps its original depth, height and alignment in profile.
    turn = smoothstep(6, 32, u) * (1 - smoothstep(58, 90, u))
    delta[:, 0] = chin * turn * .00032 * (1 - smoothstep(452, 467, row)) + .00048 * jaw
    delta[:, 2] = -jaw * smoothstep(406, 442, row) * .00040
    return delta


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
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
            write_offset(obj, displacement(points))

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
                raise ValueError(f"Jaw fit needs the registered skin topology at level {level}")
            coords = mesh_positions(table) + displacement(points) @ inverse.T
            table.vertices.foreach_set("co", coords.astype("f").ravel())
            table.update()
        body[MARKER] = True
    finally:
        sculpt.levels = previous_level
        work.frame_set(frame)
        bpy.context.window.scene = previous_scene
        bpy.context.view_layer.update()
