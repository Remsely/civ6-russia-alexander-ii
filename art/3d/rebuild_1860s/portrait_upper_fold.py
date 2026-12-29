"""Measure the supratarsal fold above the exposed globe in a skin section."""

import numpy as np
from mathutils import Vector


STEP = .00021
BACK = Vector((-1, 0, 0))
METHOD = (
    "Concave change in sagittal skin tangent over 0.00084 model heights, "
    "0.8–3.7 thousandths of model height above the measured upper globe aperture. "
    "Require a local bend of at least 0.23 radians on continuous skin. "
    "Under an overhang, use a local concave face-normal turn of at least 0.45 radians "
    "between adjacent continuous hits. "
    "Sections without an exposed globe or a reliable bend are omitted."
)


def upper_fold(skin, features, labels, eye, side, y):
    """Return a sampled point on the fold, or None outside reliable sections."""
    heights = np.arange(eye.z - .002, eye.z + .012, STEP)
    starts = [Vector((.18, y, z)) for z in heights]
    sections = [skin.ray_cast(start, BACK, .14) for start in starts]
    hits = [section[0] for section in sections]
    visible = []
    for i, (start, skin_hit) in enumerate(zip(starts, hits)):
        globe_hit, _, index, _ = features.ray_cast(start, BACK, .14)
        if (globe_hit is not None and labels[index][0] != "brow" and labels[index][1] == side
                and (skin_hit is None or globe_hit.x > skin_hit.x)):
            visible.append(i)
    if len(visible) < 2:
        return None

    depth = np.array([hit.x if hit is not None else np.nan for hit in hits])
    radius = 2
    tangent = np.arctan((depth[radius:] - depth[:-radius]) / (radius * STEP))
    bend = tangent[radius:] - tangent[:-radius]
    jumps = np.abs(np.diff(depth)) > .0016
    continuous = np.convolve(jumps, np.ones(2 * radius, dtype=int), "valid") == 0
    bend = np.where(continuous & np.isfinite(bend), bend, -np.inf)
    above_margin = heights[radius:-radius] - heights[visible[-1]]
    peaks = np.flatnonzero((bend[1:-1] > bend[:-2]) & (bend[1:-1] >= bend[2:])) + 1
    reliable = peaks[(above_margin[peaks] >= .0008) & (above_margin[peaks] <= .0037) &
                     (bend[peaks] >= .23)]
    if len(reliable):
        strongest = reliable[np.argmax(bend[reliable])]
        return tuple(hits[strongest + radius])

    # At the central overhang one bank can hide the skin farther up the scan.
    # Measure the turn using only the neighbouring visible sides of the bend.
    normals = np.array([normal if normal is not None else (np.nan,)*3
                        for _, normal, _, _ in sections])
    slope = np.arctan2(-normals[:, 2], normals[:, 0])
    rotation = np.diff(slope)
    mid = (heights[1:] + heights[:-1]) / 2 - heights[visible[-1]]
    turns = np.flatnonzero((mid >= .0008) & (mid <= .0037) & (rotation >= .45) &
                           (np.abs(np.diff(depth)) < .0012) &
                           (normals[:-1, 0] > .15) & (normals[1:, 0] > .15))
    if not len(turns):
        return None
    index = turns[np.argmax(rotation[turns])]
    point, *_ = skin.ray_cast(Vector((.18, y, (heights[index] + heights[index+1])/2)), BACK, .14)
    return tuple(point) if point is not None else None
