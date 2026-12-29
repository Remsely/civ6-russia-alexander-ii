"""Soften the lower vermilion and labiomental transition on the portrait cage."""

import bpy
import numpy as np

from facial_pose import coordinates, smoothstep
from portrait_skin import AGE
from speech_pose import oral_sheets


KEY = "Alexander II | Lip contours"


def build(body):
    keys = body.data.shape_keys
    if KEY in keys.key_blocks:
        raise ValueError("The portrait already has its final lip contours")
    adult = keys.key_blocks[AGE]
    points = coordinates(adult)
    x, y, z = points.T
    side = abs(y)
    rim_depth = .0995 - .0065 * (side / .016) ** 2
    front = smoothstep(-.006, -.0015, x - rim_depth) * smoothstep(.080, .092, x)
    width = 1 - smoothstep(.010, .019, side)
    closure = smoothstep(.00085, .0025, abs(z - .8791))

    def pad(height, thickness):
        return np.exp(-.5 * ((z - height) / thickness) ** 2)

    # Bring the projecting under-edge back and soften the adjacent depression.
    # The centre of the red lower lip keeps its gentle anterior curve.
    depth = (-.00132 * pad(.8734, .00195)
             + .00195 * pad(.8689, .00285)
             + .00045 * pad(.8765, .0011) * np.exp(-.5 * (y / .0070) ** 2))
    depth *= (1 - smoothstep(.8759, .8791, z)) * smoothstep(.862, .867, z)
    # A small central upper tubercle catches the light under the parted tips
    # of the moustache. The wet line and the commissures retain their fit.
    depth += .00112 * pad(.8825, .00145) * np.exp(-.5 * (y / .0041) ** 2)
    depth *= front * width * closure

    # Slightly turn up the outer lower rim. The recessed wet contact stays
    # put so the neutral lips can still separate into both phoneme shapes.
    edge_data = np.empty(len(body.data.edges) * 2, dtype=np.int32)
    body.data.edges.foreach_get("vertices", edge_data)
    lower = oral_sheets(points, edge_data.reshape(-1, 2)) < 0
    rise = .00020 * pad(.87845, .00105) * smoothstep(-.0022, -.0004, x - rim_depth)
    rise *= lower * (1 - smoothstep(.006, .011, side))

    key = body.shape_key_add(name=KEY, from_mix=False)
    key.relative_key = keys.reference_key
    posed = coordinates(keys.reference_key)
    posed[:, 0] += depth
    posed[:, 2] += rise
    key.data.foreach_set("co", posed.ravel())
    key.value = 1
    bpy.context.view_layer.update()
    return key
