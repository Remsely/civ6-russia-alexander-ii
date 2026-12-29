"""Recede the forward roll of the 1860s moustache in the two profiles."""

import bpy
import numpy as np

from facial_pose import smoothstep
from portrait_groom_registration import retain_shaft_spacing, write_offset
from portrait_hair_volume import pixel_projection
from portrait_motion_review import positions
from whisker_contact import strand_layout


MARKER = "1860s portrait moustache projection"


def projection_offset(work, obj, points):
    starts, _, owners, arc = strand_layout(obj, points)
    forward, row = pixel_projection(work, "HEAD_RIGHT", points).T
    unit = work.objects["HEAD_RIGHT"].empty_display_size / max(work.objects["HEAD_RIGHT"].data.size)

    # Both banks contribute to the silhouette in each orthographic view.
    # Recede the lower shoulder of the forward roll most, then taper the
    # bevel into the unaltered attachment under the nose and the lip rim.
    roll = smoothstep(362, 388, row) * (1 - smoothstep(394, 416, row))
    leading = smoothstep(430, 447, forward)
    shaft = smoothstep(.003, .009, arc)
    offset = np.zeros_like(points)
    offset[:, 0] = -5.8 * unit * roll * leading * shaft
    return retain_shaft_spacing(points, offset, starts, owners)


def apply(work):
    """Fit the free shafts with a common offset in all existing pose keys."""
    if work.get(MARKER):
        return
    window = bpy.context.window
    previous, frame = window.scene, work.frame_current
    try:
        window.scene = work
        work.frame_set(1)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        offsets = {}
        for side in ("L", "R"):
            obj = work.objects[f"Moustache.{side}"]
            points, _, _ = positions(obj, graph)
            offsets[obj] = projection_offset(work, obj, points)
        for obj, offset in offsets.items():
            write_offset(obj, offset)
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
