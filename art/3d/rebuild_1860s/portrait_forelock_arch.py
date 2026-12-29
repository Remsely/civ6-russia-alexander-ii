"""Turn the frontal wave around the right temple on its underlying scalp."""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import smoothstep
from portrait_forelock import contact_edge, seat_roots
from portrait_groom_registration import bump, write_offset
from portrait_hair_volume import pixel_projection
from portrait_motion_review import positions
from scalp_groom import ORIGIN, Skin


MARKER = "1860s | Forelock temple arch"


def temple_arc(work, points, skin):
    rel = points - np.asarray(ORIGIN)
    radius = np.linalg.norm(rel, axis=1)
    rays = rel / radius[:, None]
    x, y, z = rays.T
    bearing = np.degrees(np.arctan2(y, x))
    incline = np.degrees(np.arctan2(np.hypot(x, y), z))
    px, py = pixel_projection(work, "HEAD_RIGHT", points).T
    # The frontal drawing puts the high turn just outside the eye. In the
    # right profile and the oblique drawing it continues around the temple.
    # Turn the whole bank on the scalp so its support and fibers stay together.
    band = bump(incline, 36, 14) * smoothstep(13, 26, incline)
    band *= smoothstep(44, 75, py) * (1 - smoothstep(114, 147, py))
    band *= 1 - smoothstep(288, 318, px)
    turn = -8.7 * band * bump(bearing, -55, 24)
    lift = band * (-3.7 * bump(bearing, -69, 16) + 2.8 * bump(bearing, -42, 17))
    # In frontal view the outer bank was already too high. Lower the
    # temple-side tips without carrying the wave forward along the face.
    lift += 1.4 * bump(bearing, -81, 11) * bump(incline, 45, 8)
    # Both frontal and lateral sheets place the inner end of the bank
    # slightly lower over the forehead. Ease out before the central part.
    lift += 2.8 * bump(bearing, -32, 19) * bump(incline, 39, 9)
    left, row = pixel_projection(work, "HEAD_LEFT", points).T
    front_edge = (1-smoothstep(1.0, 12.0, left-contact_edge(row)))
    front_edge *= smoothstep(77, 93, row)*(1-smoothstep(122, 143, row))
    turn *= 1-front_edge
    lift *= 1-front_edge
    theta, phi = np.radians(bearing + turn), np.radians(incline + lift)
    mapped = np.column_stack((np.cos(theta)*np.sin(phi), np.sin(theta)*np.sin(phi), np.cos(phi)))
    offset = np.zeros_like(points)
    for i in np.flatnonzero(abs(turn) + abs(lift) > .0008):
        depth = skin.tree.ray_cast(ORIGIN, Vector(rays[i]), .17)[3]
        next_depth = skin.tree.ray_cast(ORIGIN, Vector(mapped[i]), .17)[3]
        if depth is None or next_depth is None:
            raise ValueError("Temple wave outside the scalp")
        offset[i] = mapped[i] * (radius[i] + next_depth - depth) - rel[i]
    return offset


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
        layers = {}
        for obj in work.collection.children["Scalp"].all_objects:
            points = positions(obj, graph)[0]
            layers[obj] = points, temple_arc(work, points, skin)
        carrier = work.objects["Scalp | Root bed"]
        write_offset(carrier, layers.pop(carrier)[1])
        bpy.context.view_layer.update()
        evaluated = carrier.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.data
        mesh.calc_loop_triangles()
        tree = BVHTree.FromPolygons([evaluated.matrix_world @ v.co for v in mesh.vertices],
                                   [tuple(t.vertices) for t in mesh.loop_triangles], all_triangles=True)
        for obj, (points, offsets) in layers.items():
            if np.any(offsets):
                write_offset(obj, seat_roots(obj, points, offsets, skin, tree))
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
