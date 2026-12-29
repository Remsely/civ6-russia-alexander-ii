"""Fit the right brow and its support along the temporal end of the orbital rim."""
import bpy
import numpy as np
from mathutils import Vector

from face_sculpt import positions as mesh_positions
from facial_pose import skin_surface, smoothstep
from portrait_brow_arch import DETAIL_BINDING, PROFILE, bind_material_roots
from portrait_brow_finish import NAMES
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_groom_registration import write_offset
from portrait_motion_review import positions


MARKER = "1860s | Matched right temporal brow"


def section(points):
    x, y, z = points.T
    u = -y / PIXEL
    row = 361.5 - (z - FRONT_Z) / PIXEL
    return x, u, row


def relieve_ridge(body, sculpt):
    """Reduce the exposed shoulder of the right supraorbital rim."""
    group = body.modifiers[PROFILE].node_group
    tables = {len(table.data.vertices): table.data for node in group.nodes
              if node.bl_idname == "GeometryNodeObjectInfo"
              for table in (node.inputs["Object"].default_value,)}
    inverse = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])
    for lod in range(sculpt.render_levels + 1):
        sculpt.levels = lod
        bpy.context.view_layer.update()
        p = skin_surface(body)
        x, u, row = section(p)
        band = smoothstep(77, 91, u) * (1 - smoothstep(101, 114, u))
        crest = 247.0 - .033 * (u - 91)**2
        soft_tissue = np.exp(-.5 * ((row - crest) / 8.5)**2)
        soft_tissue *= (1 - smoothstep(248, 254, row)) * smoothstep(.057, .071, x)
        field = np.zeros_like(p)
        field[:, 0] = -.00155 * band * soft_tissue
        mesh = tables[len(p)]
        delta = field @ inverse.T
        mesh.vertices.foreach_set("co", (mesh_positions(mesh) + delta).astype("f").ravel())
        mesh.update()


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    window = bpy.context.window
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    scene, frame, lod = window.scene, work.frame_current, sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        before = brow_surface(*skin_surface(body, triangles=True))
        relieve_ridge(body, sculpt)
        bpy.context.view_layer.update()
        after = brow_surface(*skin_surface(body, triangles=True))
        right_brow = work.objects[NAMES[1]]
        points = positions(right_brow, bpy.context.evaluated_depsgraph_get())[0]
        _, u, row = section(points)
        target = points.copy()
        # Move the dense middle of the arch toward the rim, preserving
        # the slope of the thin upper fringe and the position of the tip.
        between = smoothstep(80, 93, u) * (1 - smoothstep(98, 111, u))
        middle = np.interp(u, (80, 84, 88, 92, 96, 100, 104, 108, 112),
                           (246.4, 247.9, 249.8, 252.3, 253.5, 254.1, 256.5, 258.7, 261.6))
        dense = smoothstep(-3.2, 1.0, row - middle)
        target[:, 2] += PIXEL * (1.80 + 1.30 * dense) * between
        ray = Vector((-1, 0, 0))
        for i in np.flatnonzero(between > 0):
            old = before.ray_cast(Vector((.16, *points[i, 1:])), ray, .13)[0]
            new = after.ray_cast(Vector((.16, *target[i, 1:])), ray, .13)[0]
            if old is None or new is None:
                raise ValueError(f"Missing registered right temple beneath fiber point {i}")
            target[i, 0] += new.x - old.x
        write_offset(right_brow, target - points)
        if DETAIL_BINDING in body:
            del body[DETAIL_BINDING]
        bind_material_roots(work, final_detail=True)
        body[MARKER] = True
    finally:
        sculpt.levels = lod
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()
