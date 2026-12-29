"""Drape the free left brow fringe between its registered front and oblique banks."""
import bpy
import numpy as np
from mathutils import Vector

from facial_pose import skin_surface, smoothstep
from portrait_brow_finish import NAMES
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_groom_registration import write_offset
from portrait_motion_review import positions


MARKER = "1860s | Registered left brow fringe"


def fringe_offset(work, points, starts, ends, skin):
    column = 255.5 + points[:, 1] / PIXEL
    row = 361.5 - (points[:, 2] - FRONT_Z) / PIXEL
    # The frontal lower bank approaches the upper lid over the iris and
    # rises away from the aperture at the temporal canthus.
    descent = np.interp(column, (286, 291, 295, 299, 304, 310, 318, 324, 329, 332, 334, 336, 340, 345),
                       (0, 0, 1.3, 1.6, 3.4, 4.2, 4.3, 3.6, 2.1, 1.4, -.1, -2.2, -1.3, 0))
    middle = np.interp(column, (285, 295, 305, 315, 325, 335, 345), (250, 248, 244, 242, 242, 244, 246))
    weight = .35 + .65 * smoothstep(-3, 4, row - middle)
    owners = np.repeat(np.arange(len(starts)), ends - starts + 1)
    age = (np.arange(len(points)) - starts[owners]) / (ends - starts)[owners]
    weight *= smoothstep(.08, .57, age)
    offset = np.zeros_like(points)
    offset[:, 2] = -descent * weight * PIXEL
    ray = Vector((-1, 0, 0))
    for i in np.flatnonzero(offset[:, 2]):
        point = points[i]
        old = skin.ray_cast(Vector((.16, point[1], point[2])), ray, .13)[0]
        new = skin.ray_cast(Vector((.16, point[1], point[2] + offset[i, 2])), ray, .13)[0]
        if old is None or new is None:
            raise ValueError("Missing frontal brow skin")
        offset[i, 0] = new.x - old.x

    # In the far three-quarter view the same fibers pass above the outer
    # lid. Preserve its visible lower bank as far as the temporal corner.
    origin = np.asarray(work.objects["HEAD_FRONT"].matrix_world.translation)
    yaw = np.deg2rad(-32)
    forward = np.array((np.cos(yaw), np.sin(yaw), 0))
    right = np.array((-np.sin(yaw), np.cos(yaw), 0))
    target = points + offset
    col = 255.5 + (target - origin) @ right / PIXEL
    endrow = 361.5 - (target[:, 2] - FRONT_Z) / PIXEL
    bank = np.interp(col, (352, 358, 362, 364, 366, 368, 370, 372, 374, 376, 378, 380, 384, 386, 388, 390, 392),
                     (255, 255, 254, 253, 252, 251, 249, 248, 247.5, 247.5, 246.5, 246.5, 247.5, 247.5, 250, 252, 254))
    limit_row = bank + 2.35
    ray = Vector(-forward)
    visible_band = (offset[:, 2] < 0) & (col > 361) & (col < 390) & (endrow > limit_row)
    for i in np.flatnonzero(visible_band):
        hit = skin.ray_cast(Vector(target[i] + .13 * forward), ray, .16)[0]
        if hit is None or (np.asarray(hit) - target[i]) @ forward < .00004:
            limit = np.clip((limit_row[i] - row[i]) / (endrow[i] - row[i]), 0, 1)
            preserve = 1 - smoothstep(371, 377, col[i])
            offset[i] *= 1 - preserve * (1 - limit)
    return offset


def apply(work):
    obj = work.objects[NAMES[0]]
    if obj.get(MARKER):
        return
    body = work.objects["Alexander II | Body"]
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    window = bpy.context.window
    scene, frame, level = window.scene, work.frame_current, sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        points, starts, ends = positions(obj, bpy.context.evaluated_depsgraph_get())
        skin = brow_surface(*skin_surface(body, triangles=True))
        write_offset(obj, fringe_offset(work, points, starts, ends, skin))
        obj[MARKER] = True
    finally:
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()
