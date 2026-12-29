"""Soften the registered brow contours by reshaping their exposed fibers."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import coordinates, skin_surface, smoothstep
from portrait_motion_review import positions
from scalp_groom import BROW


MARKER = "1860s portrait brow finish"
NAMES = ("Brows | L | Arch fibers", "Brows | R | Arch fibers")


def finish(obj, skin):
    points, starts, ends = positions(obj, bpy.context.evaluated_depsgraph_get())
    size = ends - starts + 1
    owners = np.repeat(np.arange(len(starts)), size)
    order = np.arange(len(points)) - starts[owners]
    along = order / (size[owners] - 1)
    exposed = smoothstep(.10, .82, along)
    root = points[starts]
    sign = np.sign(np.median(root[:, 1]))
    lateral = sign * root[:, 1]
    arch_y, arch_z, half_width = np.asarray(BROW).T
    arch = np.interp(lateral, arch_y, arch_z)
    spread = (root[:, 2] - arch) / np.maximum(.00030, np.interp(lateral, arch_y, half_width))
    # The inner fan is irregular in the reference. Its finer, more vertical
    # fibers reach towards the glabella and make the start of the arch diffuse.
    head = 1 - smoothstep(.006, .014, lateral)
    tail = smoothstep(.024, .033, lateral)
    bottom = smoothstep(.03, .94, -spread)
    variation = np.sin(4380 * lateral + 3810 * root[:, 2])
    medial = head * (.52 + .48 * variation)
    # Keep the middle of the lower curve raised, with a soft return towards the
    # temple. Vary the reach of the tail so its outline has no common point.
    dy = -.00295 * medial + tail * (.00015 + .00059 * variation)
    dz = head * (-.00090 + .00085 * variation - .00035 * bottom)
    dz += .00110 * bottom * (1 - head) * (1 - tail)
    dz += tail * (.00085 + .00073 * variation)
    delta = np.zeros_like(points)
    delta[:, 1] = sign * dy[owners] * exposed
    delta[:, 2] = dz[owners] * exposed
    # Follow the actual skin as the shaft moves across it. The unchanged
    # first stations retain the anatomical seating and the existing pose keys.
    forward = Vector((-1, 0, 0))
    for i in np.flatnonzero(exposed):
        _, y, z = points[i]
        old, *_ = skin.ray_cast(Vector((.17, y, z)), forward, .12)
        new, *_ = skin.ray_cast(Vector((.17, y + delta[i, 1], z + delta[i, 2])), forward, .12)
        if old is not None and new is not None:
            delta[i, 0] = new.x - old.x + .00014 * exposed[i]
        else:
            delta[i] = 0

    matrix = np.asarray(obj.matrix_world)[:3, :3]
    delta = delta @ np.linalg.inv(matrix).T
    for key in obj.data.shape_keys.key_blocks:
        key.data.foreach_set("co", np.asarray(coordinates(key) + delta, dtype=np.float32).ravel())

    edge = smoothstep(.52, 1.12, np.abs(spread))
    fine = np.maximum.reduce((tail * .83, edge * .48 + bottom * .18, medial * .31))
    for i, spline in enumerate(obj.data.splines):
        start = starts[i]
        for j, point in enumerate(spline.points):
            point.radius *= 1 - fine[i] * (.70 + .30 * exposed[start + j])


def apply(scene):
    """Finish once on the assembled portrait after seating its follicles."""
    brows = scene.collection.children["Brows"].all_objects
    pending = [brows[name] for name in NAMES if not brows[name].get(MARKER)]
    if not pending:
        return
    window = bpy.context.window
    original_scene, frame = window.scene, scene.frame_current
    body = scene.objects["Alexander II | Body"]
    sculpt = next(modifier for modifier in body.modifiers if modifier.type == "MULTIRES")
    level = sculpt.levels
    try:
        window.scene = scene
        scene.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        vertices, triangles = skin_surface(body, triangles=True)
        x, _, z = vertices.T
        brow_area = (x > .061) & (z > .915) & (z < .955)
        skin = BVHTree.FromPolygons(vertices, triangles[brow_area[triangles].any(axis=1)], all_triangles=True)
        for obj in pending:
            finish(obj, skin)
            obj[MARKER] = True
    finally:
        sculpt.levels = level
        scene.frame_set(frame)
        window.scene = original_scene
        bpy.context.view_layer.update()
