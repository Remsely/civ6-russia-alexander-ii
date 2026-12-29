"""Fit the free moustache shafts to the moving upper lip in the speech keys."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from speech_pose import OPEN, ROUND


SPEECH_CONTACT_SAMPLES = (
    (1., 0.), (0., 1.),
    (.35, 0.), (.68, 0.), (0., .32), (0., .66),
    (.55, .24), (.35, .45), (.16, .73), (.5, .5),
)
EMERGENCE = .00036
CONTACT_MARGIN = .000085
FLEX_LENGTH = .00265


def strand_layout(obj, points):
    counts = np.array([len(strand.points) for strand in obj.data.splines])
    starts = np.cumsum(counts) - counts
    owners = np.repeat(np.arange(len(starts)), counts)
    lengths = np.linalg.norm(np.diff(points, axis=0, prepend=points[:1]), axis=1)
    lengths[starts] = 0
    arc = np.cumsum(lengths, dtype=np.float64)
    return starts, counts, owners, arc - arc[starts][owners]


def lip_surface(vertices, triangles):
    # Keep both lip surfaces and the nose in the ray tree without including
    # the teeth, eyes or other stand-alone objects.
    x, y, z = vertices.T
    region = (x > .047) & (np.abs(y) < .043) & (z > .846) & (z < .914)
    return BVHTree.FromPolygons(vertices, triangles[region[triangles].any(axis=1)], all_triangles=True)


def shaft_lift(tree, points, layout):
    starts, counts, owners, arc = layout
    # The initial root space retains its follicle motion. The lift opens
    # smoothly along the free shaft so the visible curve keeps its tangent.
    t = np.clip((arc - EMERGENCE) / .00125, 0, 1)
    ramp = t * t * (3 - 2 * t)
    eligible = ((arc > 2 * EMERGENCE) & (points[:, 0] > .070) &
                (np.abs(points[:, 1]) < .037) & (points[:, 2] > .851) & (points[:, 2] < .904))
    constraints = {}
    for index in np.flatnonzero(eligible):
        point = Vector(points[index])
        nearest, normal, _, _ = tree.find_nearest(point, .006)
        if nearest is None or (point - nearest).dot(normal) >= CONTACT_MARGIN:
            continue
        hit, normal, _, _ = tree.ray_cast(Vector((.16, point.y, point.z)), Vector((-1., 0., 0.)), .105)
        if hit is None:
            continue
        depth = hit.x - point.x + CONTACT_MARGIN / max(.40, normal.x)
        if depth > 0:
            constraints.setdefault(owners[index], []).append((index, depth))

    lift = np.zeros(len(points))
    for strand, contacts in constraints.items():
        start = starts[strand]
        strand_range = slice(start, start + counts[strand])
        arc_on_shaft = arc[strand_range]
        indices, depths = map(np.asarray, zip(*contacts))
        distance = (arc_on_shaft[:, None] - arc[indices]) / FLEX_LENGTH
        flex = np.exp(-.5 * distance ** 2) * (depths / ramp[indices])
        lift[strand_range] = flex.max(axis=1) * ramp[strand_range]
    return lift


def clear_speech_contacts(body, groom, triangles):
    """Keep each follicle transform and fit free shafts against sampled speech.

    The correction is baked into the existing A and O keys. All poses stay
    editable and the neutral curve geometry and drivers keep their sources.
    """
    from facial_pose import coordinates, skin_surface

    keys = body.data.shape_keys.key_blocks
    if not all(name in keys for name in (OPEN, ROUND)):
        return
    whiskers = []
    for obj in groom:
        if not obj.name.startswith("Moustache.") or obj.type != "CURVE":
            continue
        shape_keys = obj.data.shape_keys.key_blocks
        pose_keys = [shape_keys[name] for name in (OPEN, ROUND)]
        matrix = np.array(obj.matrix_world)
        linear = matrix[:3, :3]
        basis = coordinates(obj.data.shape_keys.reference_key)
        rest = basis @ linear.T + matrix[:3, 3]
        deltas = np.array([(coordinates(key) - basis) @ linear.T for key in pose_keys])
        whiskers.append((obj, pose_keys, linear, rest, strand_layout(obj, rest), deltas))
    if not whiskers:
        return

    controls = [keys[OPEN], keys[ROUND]]
    values = [key.value for key in controls]
    try:
        for sample in SPEECH_CONTACT_SAMPLES:
            weights = np.asarray(sample)
            for key, weight in zip(controls, weights):
                key.value = weight
            bpy.context.view_layer.update()
            tree = lip_surface(skin_surface(body), triangles)
            shares = weights / (weights @ weights)
            for _, _, _, rest, layout, deltas in whiskers:
                points = rest + np.einsum("i,ijk->jk", weights, deltas)
                lift = shaft_lift(tree, points, layout)
                deltas[:, :, 0] += shares[:, None] * lift
    finally:
        for key, value in zip(controls, values):
            key.value = value
        bpy.context.view_layer.update()

    for obj, pose_keys, linear, _, _, deltas in whiskers:
        inverse = np.linalg.inv(linear)
        basis = coordinates(obj.data.shape_keys.reference_key)
        for key, delta in zip(pose_keys, deltas):
            key.data.foreach_set("co", np.asarray(basis + delta @ inverse.T, dtype=np.float32).ravel())
