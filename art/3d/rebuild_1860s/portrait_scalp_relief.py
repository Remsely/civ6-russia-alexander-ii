"""Fit the loft over the ears, occiput and part to the registered head views."""
import bpy
import numpy as np
from mathutils import Vector

from facial_pose import smoothstep
from portrait_groom_registration import bump, write_offset
from portrait_hair_volume import pixel_projection
from portrait_motion_review import positions
from scalp_groom import ORIGIN, Skin


MARKER = "1860s | Registered scalp relief"


def warp(work, points, skin):
    origin = np.asarray(ORIGIN)
    relative = points - origin
    radii = np.linalg.norm(relative, axis=1)
    ray = relative / radii[:, None]
    x, y, z = ray.T
    front_u, front_v = pixel_projection(work, "HEAD_FRONT", points).T
    right_u, profile_v = pixel_projection(work, "HEAD_RIGHT", points).T
    left_u = pixel_projection(work, "HEAD_LEFT", points)[:, 0]
    side = smoothstep(.40, .78, np.abs(y))
    rear = smoothstep(.17, .85, -x)

    # Shift the skin/hair boundary along the head. Almost the entire
    # right-temple discrepancy is above the first turn of the wave.
    right_hairline = bump(right_u, 249, 35) * (
        -.0064*bump(profile_v, 130, 23) - .0031*bump(profile_v, 248, 20))
    left_hairline = bump(left_u, 245, 35) * (
        -.0015*bump(profile_v, 145, 22) - .0020*bump(profile_v, 197, 15)
        + .0036*bump(profile_v, 249, 17))
    shift_x = side * np.where(y < 0, right_hairline, left_hairline)
    moved = relative.copy()
    moved[:, 0] += shift_x
    moved /= np.linalg.norm(moved, axis=1)[:, None]

    # Measured in the common front/back coordinate system. The central
    # part is already slightly low while both shoulders sit too high.
    crown = smoothstep(.42, .84, z) * (
        .00115*bump(front_u, 251, 24)
        - .0024*bump(front_u, 174, 28)
        - .0043*bump(front_u, 329, 32))
    # Both profiles call for a smaller upper rear arc. The lowest nape
    # is already close in profile and only needs narrowing behind the ears.
    occiput = (-.0037 * rear * bump(profile_v, 140, 62)
               * (1-smoothstep(183, 228, profile_v)))
    temple = side * (
        -.0032*bump(front_v, 121, 24)
        - .0021*bump(front_v, 216, 40)
        - .0033*smoothstep(250, 319, front_v)*(1-smoothstep(386, 435, front_v))
        + .0033*(y < 0)*bump(front_v, 168, 22)*smoothstep(-.30, .35, x))
    # The right-hand sweep grows wider halfway down in the front drawing.
    # Carry its bulk along the temple, then turn it in just above the ear.
    # A mirrored front-view contour exceeds the rear drawing by 10–22
    # pixels here, so fit their common shoulder with a narrower lower turn.
    temple += side * (y < 0) * (
        .00105*bump(front_v, 119, 26) + .00395*bump(front_v, 169, 23)
        + .00082*bump(front_v, 211, 18))
    temple += side * (y > 0) * .00165*bump(front_v, 207, 27)
    change = crown + occiput + temple
    unit_origin = Vector(origin)
    result = np.zeros_like(points)
    for i in np.flatnonzero((np.abs(change) + np.abs(shift_x)) > .000012):
        old_depth = skin.tree.ray_cast(unit_origin, Vector(ray[i]), .17)[3]
        new_depth = skin.tree.ray_cast(unit_origin, Vector(moved[i]), .17)[3]
        if old_depth is None or new_depth is None:
            raise ValueError("Missing scalp surface under registered hair")
        lift = radii[i] - old_depth
        # A monotone radial remap preserves the order of the carrier,
        # roots and upper locks. Buried fibers follow only the tangent move.
        relief = max(lift, 0)
        if change[i] < 0:
            adjusted = change[i] * (-np.expm1(-relief / (.00065 - 1.28*change[i])))
        else:
            adjusted = change[i] * (-np.expm1(-relief/.0019))
        result[i] = moved[i] * (new_depth + lift + adjusted) - relative[i]
    return result


def apply(work):
    if work.get(MARKER):
        return
    window = bpy.context.window
    previous, frame = window.scene, work.frame_current
    try:
        window.scene = work
        work.frame_set(1)
        bpy.context.view_layer.update()
        skin = Skin(work)
        graph = bpy.context.evaluated_depsgraph_get()
        layers = {obj: warp(work, positions(obj, graph)[0], skin)
                  for obj in work.collection.children["Scalp"].all_objects}
        for obj, offset in layers.items():
            write_offset(obj, offset)
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
