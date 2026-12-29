"""Lay the raised front sweep closer to the scalp and into the temple."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import smoothstep
from portrait_groom_registration import bump, write_offset
from portrait_hair_volume import pixel_projection
from portrait_motion_review import positions
from scalp_groom import ORIGIN, Skin
from whisker_contact import strand_layout
from whisker_review import signed_distance


MARKER = "1860s | Forelock lay"

# Nose-left coordinates for the outer forelock's transition onto the
# model's forehead, measured on the orthographic registration.
CONTACT_ROWS = np.array((88, 96, 100, 106, 112, 119, 125))
CONTACT_EDGE = np.array((199., 186., 185.4, 184.8, 183., 181., 176.))
CONTACT_SLOPE = np.array((-1.7, -.30, -.12, -.18, -.30, -.43, -.87))


def contact_edge(rows):
    span = np.clip(np.searchsorted(CONTACT_ROWS, rows) - 1, 0, len(CONTACT_ROWS) - 2)
    step = CONTACT_ROWS[span + 1] - CONTACT_ROWS[span]
    fraction = np.clip((rows - CONTACT_ROWS[span]) / step, 0, 1)
    return (CONTACT_EDGE[span] * (1 + 2 * fraction) * (1 - fraction)**2
            + step * CONTACT_SLOPE[span] * fraction * (1 - fraction)**2
            + CONTACT_EDGE[span + 1] * fraction**2 * (3 - 2 * fraction)
            + step * CONTACT_SLOPE[span + 1] * fraction**2 * (fraction - 1))


def warp(work, points, skin):
    origin = np.asarray(ORIGIN)
    relative = points - origin
    radii = np.linalg.norm(relative, axis=1)
    rays = relative / radii[:, None]
    u, v = pixel_projection(work, "HEAD_FRONT", points).T

    # Follow the broad sweep from the part across the screen-left forehead.
    # The outer edge at the skin and the little sweep beyond the part
    # already read clearly in three-quarter view.
    front = smoothstep(.033, .059, points[:, 0])
    span = smoothstep(143, 191, u) * (1 - smoothstep(258, 298, u))
    crest = front * span * (1 - smoothstep(71, 100, v))
    turn = front * span * bump(v, 77, 12) * (1 - smoothstep(89, 106, v))
    # Lose the thick roll at the very front of the hairline. A soft band
    # around the projecting lip feathers the front ends into the forehead.
    edge = (smoothstep(.059, .072, points[:, 0]) * bump(u, 235, 65)
            * bump(v, 94, 11) * (1 - smoothstep(109, 124, v)))
    tip = smoothstep(.062, .072, points[:, 0]) * bump(u, 238, 62) * bump(v, 100, 6)
    offset = np.zeros_like(points)
    for i in np.flatnonzero(crest + turn + edge + tip > .001):
        depth = skin.tree.ray_cast(ORIGIN, Vector(rays[i]), .17)[3]
        if depth is None:
            raise ValueError("Missing scalp beneath the forelock")
        lift = radii[i] - depth
        if lift <= 0:
            continue
        free = smoothstep(0, .0030, lift)
        # Move the free sweep across and down the scalp chart. Project it
        # back onto the same skin sheet before restoring its clearance.
        mapped = relative[i] + free * turn[i] * np.array((0, -.0023, -.0020))
        mapped /= np.linalg.norm(mapped)
        mapped_depth = skin.tree.ray_cast(ORIGIN, Vector(mapped), .17)[3]
        if mapped_depth is None:
            raise ValueError("Forelock sweep leaves the scalp")
        compression = .0040 * crest[i] + .0034 * edge[i] + .0038 * tip[i]
        relief = lift + compression * np.expm1(-lift / (.0011 + 1.35 * compression))
        offset[i] = mapped * (mapped_depth + relief) - relative[i]

    prof_u, prof_v = pixel_projection(work, "HEAD_LEFT", points + offset).T
    excess = np.maximum(0, contact_edge(prof_v) - prof_u)
    window = smoothstep(89, 96, prof_v) * (1 - smoothstep(118, 125, prof_v))
    window *= smoothstep(137, 182, u) * (1 - smoothstep(300, 341, u))
    width, height = work.objects["HEAD_LEFT"].data.size
    pixel = work.objects["HEAD_LEFT"].empty_display_size / max(width, height)
    # Ease in with zero slope at first contact, applying only the part
    # outside the envelope. Additional slack keeps the underlying tips
    # from crossing strands that were already inside the silhouette.
    offset[:, 0] -= pixel * excess * smoothstep(0, .8, excess) * window
    return offset


def seat_roots(obj, points, offset, skin, carrier):
    starts, _, owners, arc = strand_layout(obj, points)
    roots = points[starts] + offset[starts]
    correction = np.zeros_like(roots)
    active = np.flatnonzero(np.linalg.norm(offset[starts], axis=1) > 1e-8)
    for i in active:
        root = Vector(roots[i])
        if signed_distance(skin.tree, root) <= .00005:
            continue
        closest, normal, _, _ = carrier.find_nearest(root)
        if (root - closest).dot(normal) > .00005:
            correction[i] = closest - .00005 * normal - root
    return offset + correction[owners] * (1 - smoothstep(0, .003, arc))[:, None]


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
        objects = work.collection.children["Scalp"].all_objects
        layers = {}
        for obj in objects:
            points = positions(obj, graph)[0]
            layers[obj] = points, warp(work, points, skin)
        # Move the support first, then seat the roots on its evaluated
        # triangles. The support interpolates the warp between vertices.
        carrier = work.objects["Scalp | Root bed"]
        write_offset(carrier, layers.pop(carrier)[1])
        bpy.context.view_layer.update()
        evaluated_carrier = carrier.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated_carrier.data
        mesh.calc_loop_triangles()
        carrier_tree = BVHTree.FromPolygons(
            [evaluated_carrier.matrix_world @ vertex.co for vertex in mesh.vertices],
            [tuple(triangle.vertices) for triangle in mesh.loop_triangles],
            all_triangles=True,
        )
        for obj, (points, offset) in layers.items():
            if obj.type == "CURVE":
                offset = seat_roots(obj, points, offset, skin, carrier_tree)
            if np.any(offset):
                write_offset(obj, offset)
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
