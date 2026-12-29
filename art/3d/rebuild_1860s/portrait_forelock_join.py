"""Lay the underside of the frontal curl back onto its lower crown fibers."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import smoothstep
from portrait_groom_registration import write_offset
from portrait_hair_volume import pixel_projection
from portrait_motion_review import positions
from scalp_groom import Skin
from whisker_contact import strand_layout


MARKER = "1860s | Forelock inner roll"


def drape_strand(points, arc, target):
    """Keep skin/bed limits while distributing the lay over neighboring shafts."""
    # These are upper limits on travel, including zero at buried sections.
    # A two-sided sweep finds the largest envelope whose change per edge
    # is at most 18% of the actual length of that edge.
    lengths = np.diff(arc)
    budget = .18 * lengths
    def limit(values):
        for i, step in enumerate(budget, 1):
            values[i] = min(values[i], values[i-1] + step)
        for i in range(len(values)-2, -1, -1):
            values[i] = min(values[i], values[i+1] + budget[i])
    travel = target.copy()
    limit(travel)
    # Smooth in physical arc length. Protect the original anchors and
    # every local clearance limit after smoothing.
    sigma = .0020
    taps = np.exp(-.5 * ((arc[:,None] - arc[None,:]) / sigma)**2)
    travel = np.minimum(travel, (taps @ travel) / taps.sum(axis=1))
    limit(travel)
    if len(points) < 3:
        return travel
    def bends(p):
        segments = np.diff(p, axis=0)
        segments /= np.maximum(np.linalg.norm(segments,axis=1)[:,None], 1e-10)
        return np.arccos(np.clip(np.sum(segments[:-1] * segments[1:], axis=1), -1, 1))
    original = bends(points)
    allowed = np.maximum(original, np.minimum(original + np.radians(7), np.radians(85)))
    trial = points.copy()
    # Preexisting tight turns get their original bend allowance. A strand
    # that cannot lay into the curl within that allowance stays seated.
    for _ in range(10):
        trial[:,1] = points[:,1] + travel
        if np.all(bends(trial) <= allowed + 1e-7):
            return travel
        travel *= .5
    return np.zeros_like(travel)


def apply(work):
    if work.get(MARKER):
        return
    previous, frame = bpy.context.window.scene, work.frame_current
    try:
        bpy.context.window.scene = work
        work.frame_set(1)
        bpy.context.view_layer.update()
        skin = Skin(work).tree
        graph = bpy.context.evaluated_depsgraph_get()
        cap = work.objects["Scalp | Root bed"].evaluated_get(graph)
        mesh = cap.data
        mesh.calc_loop_triangles()
        surface = BVHTree.FromPolygons(
            [cap.matrix_world @ v.co for v in mesh.vertices],
            [tuple(t.vertices) for t in mesh.loop_triangles], all_triangles=True)

        for name in ("Forelock", "Swept crown"):
            obj = work.objects["Scalp | " + name]
            pts = positions(obj, graph)[0]
            u, v = pixel_projection(work, "HEAD_RIGHT", pts).T
            # The gap is inside the near profile. Its line follows the
            # descending underside of the crest through the front third.
            seam = np.interp(u, (307, 314, 319, 323, 329), (97, 100, 103.5, 107, 112.5))
            across = v - seam
            band = np.exp(-.5 * ((across + 2.2) / 5.2)**2)
            weight = (smoothstep(301, 314, u) * (1 - smoothstep(327, 335, u)) * band
                      * smoothstep(.0008, .004, -pts[:, 1]))
            starts, counts, _, arc = strand_layout(obj, pts)
            weight *= smoothstep(.00025, .0013, arc)
            delta = np.zeros_like(pts)
            for i in np.flatnonzero(weight > .001):
                point = Vector(pts[i])
                # The support overhangs its front edge. Intersect the
                # near-side skin of the cap in profile space; a nearest-
                # point pull would change the approved outer contour.
                hit = surface.ray_cast(Vector((point.x, -.14, point.z)), Vector((0, 1, 0)), .14)[0]
                if hit is None:
                    continue
                clearance = max(0., hit.y - point.y - .00024)
                travel = weight[i] * .0038 * np.tanh(clearance / .0040)
                if travel == 0:
                    continue
                # The cap enters the forehead beside its feathered rim.
                # Leave already buried ends alone and stop a free shaft
                # before its tube can cross into the skin.
                nearest, normal, _, _ = skin.find_nearest(point)
                if (point - nearest).dot(normal) <= .00006:
                    continue
                skin_hit = skin.ray_cast(point, Vector((0, 1, 0)), travel + .00025)[3]
                if skin_hit is not None:
                    travel = min(travel, max(0., skin_hit - .00025))
                delta[i, 1] = travel
            for start, count in zip(starts, counts):
                shaft = slice(start, start+count)
                if np.any(delta[shaft,1]):
                    delta[shaft,1] = drape_strand(pts[shaft], arc[shaft], delta[shaft,1])
            if np.any(delta):
                write_offset(obj, delta)
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        bpy.context.window.scene = previous
        bpy.context.view_layer.update()
