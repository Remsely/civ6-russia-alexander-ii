"""Constrain long whisker guide steps after the mandibular surface fit.

Run once on the neutral, jaw-fitted scene. The same offset is applied to
every shape key, retaining the existing root motion and pose deltas.
"""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from portrait_groom_registration import write_offset
from portrait_motion_review import positions
from facial_pose import skin_surface
from review_foundation import use_render_surface
from speech_pose import OPEN, ROUND


MARKER = "1860s | Jaw whisker step repair"
# Keep headroom for the existing animation and speech-key deltas. Only guides
# containing an overlong step are changed; the root itself remains fixed.
MAX_STEP = .00278


def repair_offsets(points, starts, ends, limit=MAX_STEP):
    """Follow each existing tangent while bounding its guide-point spacing."""
    lengths = np.linalg.norm(np.diff(points, axis=0, prepend=points[:1]), axis=1)
    lengths[starts] = 0
    counts = ends - starts + 1
    bad = np.maximum.reduceat(lengths, starts) > limit
    starts, counts = starts[bad], counts[bad]
    correction = np.zeros_like(points)
    for step in range(1, int(counts.max(initial=0))):
        eligible = step < counts
        index = starts[eligible] + step
        previous = index - 1
        target = points[index] - (points[previous] + correction[previous])
        size = np.linalg.norm(target, axis=1)
        factor = np.minimum(1, limit / np.maximum(size, 1e-12))
        correction[index] = points[previous] + correction[previous] + target * factor[:, None] - points[index]
    return correction


def speech_clearance(work):
    """Lift only penetrating free guides and their immediate neighbours."""
    body = work.objects["Alexander II | Body"]
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    controls = [keys.key_blocks[name] for name in (OPEN, ROUND)]
    values = [key.value for key in controls]
    levels = [(modifier, modifier.levels) for obj in work.objects for modifier in obj.modifiers
              if modifier.type in {"MULTIRES", "SUBSURF"}]
    use_render_surface(work)
    try:
        for case in (107, 127, "round"):
            if case == "round":
                work.frame_set(1)
                animation.action = None
                controls[0].value, controls[1].value = 0, 1
            else:
                work.frame_set(case)
            bpy.context.view_layer.update()
            vertices, triangles = skin_surface(body, triangles=True)
            tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
            graph = bpy.context.evaluated_depsgraph_get()
            for name in ("Moustache.L", "Moustache.R"):
                obj = work.collection.children["Whiskers"].all_objects[name]
                points, starts, ends = positions(obj, graph)
                counts = ends-starts+1
                owner = np.repeat(np.arange(len(starts)), counts)
                step = np.arange(len(points))-starts[owner]
                candidates = np.flatnonzero((step >= 2) & (points[:, 0] > .07)
                                            & (points[:, 2] > .85) & (points[:, 2] < .91))
                corrections = np.zeros_like(points)
                for idx in candidates:
                    for point in (points[idx], (points[idx]+points[idx-1])*.5):
                        nearest, normal, _, distance = tree.find_nearest(Vector(point), .00025)
                        if nearest is None:
                            continue
                        signed = (Vector(point)-nearest).dot(normal)
                        if signed >= -.00007:
                            continue
                        move = np.asarray(normal) * (-signed + .00008)
                        start, end = starts[owner[idx]], ends[owner[idx]]
                        for k in range(max(start+2, idx-2), min(end, idx+2)+1):
                            weight = np.exp(-.5*((k-idx)/1.2)**2)
                            if np.linalg.norm(move*weight) > np.linalg.norm(corrections[k]):
                                corrections[k] = move*weight
                if np.any(corrections):
                    write_offset(obj, corrections)
                    bpy.context.view_layer.update()
    finally:
        for modifier, level in levels:
            modifier.levels = level
        animation.action, animation.action_slot = action, slot
        for key, value in zip(controls, values):
            key.value = value
        work.frame_set(1)
        bpy.context.view_layer.update()


def apply(work):
    """Apply after portrait_jaw_contour.apply, before saving a review copy."""
    if work.get(MARKER):
        return
    previous, frame = bpy.context.window.scene, work.frame_current
    try:
        bpy.context.window.scene = work
        work.frame_set(1)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        for obj in work.collection.children["Whiskers"].all_objects:
            points, starts, ends = positions(obj, graph)
            write_offset(obj, repair_offsets(points, starts, ends))
        speech_clearance(work)
        speech_clearance(work)
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        bpy.context.window.scene = previous
        bpy.context.view_layer.update()
