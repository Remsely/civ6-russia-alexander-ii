"""Fit the existing temple groom to the arc above the anterior helix."""

import bpy
import numpy as np
from mathutils import Vector

from facial_pose import smoothstep
from portrait_groom_registration import write_offset
from portrait_hair_volume import pixel_projection
from portrait_motion_review import positions
from scalp_groom import Skin, spline


MARKER = "1860s portrait temple groom above helix"
OBJECTS = (
    "Scalp | Root bed",
    "Scalp | Hairline feathering",
    "Scalp | Right temple",
    "Scalp | Left temple",
    "Scalp | R | Profile wave fibers",
    "Scalp | L | Profile wave fibers",
)

# Columns run from the back to the front of the active patch in each
# registered profile. They describe the original rim, the vertical move
# at the rim, and the protected top of the pinna, all in source pixels.
PROFILES = (
    (-1, "HEAD_RIGHT", (
        (184, 269, 0, 266), (189, 264, 1, 265.5), (196, 260, 3.8, 266.1),
        (204, 259, 6.7, 268.6), (212, 259, 9.0, 272.2),
        (219, 259, 8.3, 275.0), (228, 261, 2.8, 277), (237, 264, 0, 278),
    )),
    (1, "HEAD_LEFT", (
        (331, 262, 0, 267.4), (326, 258, 3, 265.8), (322, 257, 7.5, 265.5),
        (316, 255, 11.4, 266.0), (310, 256, 12.0, 268.5),
        (304, 257, 12.0, 270.25), (298, 259, 10.1, 272.0),
        (290, 261, 5.0, 273.2), (282, 261, 0, 274.5),
    )),
)


def soften_limit(value, ceiling, width):
    # Round off the minimum around the transition into the fixed ear edge.
    rounded = np.maximum(0, width - abs(value-ceiling))
    return np.maximum(0, np.minimum(value, ceiling) - rounded**2/(4*width))


def profile_offset(scene, points, skin, side, name, controls):
    plane = scene.objects[name]
    px, py = pixel_projection(scene, name, points).T
    columns, rim, move, limit = spline(sorted(controls), 8).T
    move = np.maximum(0, np.interp(px, columns, move))
    rim = np.interp(px, columns, rim)
    limit = np.interp(px, columns, limit)
    distance = move*smoothstep(rim-26, rim, py)*smoothstep(.036, .043, side*points[:, 1])
    distance = soften_limit(distance, .86*np.maximum(0, limit-py), 1.8)
    unit = plane.empty_display_size / max(plane.data.size)
    result = np.zeros_like(points)
    ray = Vector((0, -side, 0))
    for i in np.flatnonzero(distance > 1e-4):
        x, _, z = points[i]
        dz = -unit*distance[i]
        old, _, _, _ = skin.tree.ray_cast(Vector((x, .11*side, z)), ray, .076)
        new, _, _, _ = skin.tree.ray_cast(Vector((x, .11*side, z+dz)), ray, .076)
        if old is None or new is None:
            raise ValueError(f"Temple hair leaves the scalp at {name} ({px[i]:.2f}, {py[i]:.2f})")
        # Match the skin depth before and after the slide. This keeps the
        # root bed seated along with the follicles and the raised fibers.
        result[i, 1:] = new.y-old.y, dz
    return result


def apply(work):
    """Slide the temple edge on the scalp while retaining all keyed deltas."""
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
        offsets = {}
        for name in OBJECTS:
            obj = work.objects[name]
            points, _, _ = positions(obj, graph)
            offsets[obj] = sum(profile_offset(work, points, skin, *profile)
                               for profile in PROFILES)
        for obj, offset in offsets.items():
            write_offset(obj, offset)
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
