"""Round the lower lid pad and its transition into the upper cheek."""

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from facial_pose import skin_surface
from portrait_brow_arch import PROFILE
from portrait_lid_likeness import add_field
from portrait_lid_surface import lid_coordinates
from portrait_oblique_orbit import chart, quintic, read_depth, sample


MARKER_PREFIX = "1860s | Infraorbital volume "
MARKER = MARKER_PREFIX + "v4"

# The lower aperture, pad boundary and cheek transition on the registered
# frontal drawing. Both lower pads turn upward toward the nasal corner.
STATIONS = (25, 32, 38, 45, 52, 59, 66, 73, 80, 87, 94)
TRACES = {
    "R": ((270, 271, 272.5, 274.2, 275.4, 276, 275.4, 274.2, 272.5, 271, 271),
          (275, 276, 279, 282, 284, 285, 284, 282, 278, 275, 275),
          (273, 278, 283, 286, 290, 292, 291.5, 290, 288, 286, 285)),
    "L": ((270, 271, 272.5, 274, 275.6, 276, 275.5, 274.5, 273, 271, 271),
          (273, 276, 279, 282, 284.5, 286, 285, 283, 279, 275, 275),
          (273, 278, 283, 286.5, 290.5, 292, 292, 291, 289.5, 286, 284)),
}


def smooth_sections(values, sigma, axis):
    radius = int(np.ceil(3 * sigma))
    kernel = np.exp(-.5 * (np.arange(-radius, radius + 1) / sigma)**2)
    kernel /= kernel.sum()
    return np.apply_along_axis(
        lambda row: np.convolve(np.pad(row, radius, mode="edge"), kernel, "valid"), axis, values)


def cheek_planes(rows, columns, surface, pad, trough, side):
    """Set a falling infraorbital plane between the projected lid and cheek."""
    lateral = quintic(61, 81, columns)
    shoulder = pad + 2.45 + 3.3 * lateral
    toe = np.maximum(trough + 5.9, shoulder + 10.2)
    heel = toe + 17.0
    supports = np.array([np.interp([a, b], rows, profile)
                         for a, b, profile in zip(shoulder, heel, surface.T)]).T
    drop = (.00114 if side == "R" else .00103) + .00040 * lateral
    crest, upper_cheek = supports
    bottom = crest - drop
    rise = upper_cheek + .00031 * lateral
    y = rows[:, None]
    # A long descending bank faces away from the top light. The next plane
    # turns outward gradually into the cheek instead of cutting a sharp line.
    t = np.clip((y - shoulder) / (toe - shoulder), 0, 1)
    fall = crest + (bottom - crest) * t * t * (3 - 2*t)
    recovered = bottom + (rise - bottom) * quintic(toe, heel, y)
    target = np.where(y < toe, fall, recovered)
    bank = quintic(shoulder - 1.8, shoulder + 2.55, y) * (1 - quintic(heel - 1.6, heel + 5.8, y))
    width = quintic(43, 62, columns) * (1 - quintic(80, 98, columns))
    field = .80 * np.clip(target - surface, -.00126, .00083) * bank * width
    return smooth_sections(field, 5., 1) * (1 - quintic(96, 101, columns))


def sections(surface, side, sign):
    columns = np.arange(23., 101.5, .5)
    rows = np.arange(270., 326.5, .5)
    wet, pad, trough = [np.interp(columns, STATIONS, trace) for trace in TRACES[side]]
    depth = read_depth(surface, sign * columns, rows)

    # Keep the aperture and hidden socket out of the sectional smoothing.
    # Blend off the short ripples on the dry surface and concentrate the
    # anterior convexity nearer the lid, following the arc of the drawing.
    start = wet + 1.65
    dry = np.array([np.interp(np.maximum(rows, z), rows, col)
                    for z, col in zip(start, depth.T)]).T
    mean = smooth_sections(dry, 6.4, 0)
    rel = rows[:, None] - wet
    crown = np.exp(-.5 * ((rows[:, None] - (pad - 2.6)) / 4.9)**2)
    socket = np.exp(-.5 * ((rows[:, None] - (trough + 2.4)) / 6.25)**2)
    taper = quintic(1.7, 6.5, rel) * (1 - quintic(trough + 8, trough + 19, rows[:, None]))
    width = quintic(25, 45, columns) * (1 - quintic(73, 97, columns))
    strength = .00182 if side == "R" else .00170
    correction = (strength * crown - .00034 * socket + .92 * (mean - depth)) * taper * width
    # In the oblique view the iris projects over the temple half of this
    # chart. Carry the convex bank through that region before turning down
    # into the cheek, with a shallower continuation on the far eye.
    lateral_roll = np.exp(-.5 * ((columns - 72) / 11.6)**2) * quintic(48, 62, columns)
    lateral_roll *= 1 - quintic(86, 100, columns)
    roll = np.exp(-.5 * ((rows[:, None] - (pad + .6)) / 4.65)**2)
    correction += (.00066 if side == "R" else .00051) * roll * lateral_roll * taper

    # Carry the inner end into the side of the nose over several sections.
    # Smoothing the fitted surface here removes the vertical wall while
    # keeping the broader malar crest and the contact margin in place.
    correction += cheek_planes(rows, columns, dry + correction, pad, trough, side)
    fitted = dry + correction
    medial_fair = smooth_sections(fitted, 14.5, 1) - fitted
    inner = quintic(23, 33, columns) * (1 - quintic(41, 58, columns))
    fill = np.exp(-.5 * ((columns - 38) / 8.8)**2) * np.exp(-.5 * ((rel - 14) / 7.4)**2)
    correction += (.91 * medial_fair * inner + .00045 * fill * inner) * taper
    correction = np.clip(correction, -.00138, .00246)
    return (columns, rows, correction), (columns, rows, depth)


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    if any(name.startswith(MARKER_PREFIX) for name in body.keys()):
        raise ValueError("Apply the revised infraorbital fit to the original portrait surface")
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    rig = work.objects["Alexander II | Audience rig"]
    window = bpy.context.window
    previous_scene, frame = window.scene, work.frame_current
    level, pose = sculpt.levels, rig.data.pose_position
    group = body.modifiers[PROFILE].node_group
    lookup = {len(node.inputs["Object"].default_value.data.vertices): node for node in group.nodes
              if node.bl_idname == "GeometryNodeObjectInfo"}
    moves = {}
    for node in group.nodes:
        if node.bl_idname == "GeometryNodeSetPosition":
            condition = node.inputs["Selection"].links[0].from_node
            count = next(pin.default_value for pin in condition.inputs if pin.enabled and pin.name == "B")
            moves[count] = node
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        surface = BVHTree.FromPolygons(*skin_surface(body, triangles=True), all_triangles=True)
        sides = (("R", -1), ("L", 1))
        fields = {side: sections(surface, side, sign) for side, sign in sides}
        forward = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])[:, 0]
        for lod in range(sculpt.render_levels + 1):
            sculpt.levels = lod
            bpy.context.view_layer.update()
            points = skin_surface(body)
            mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            edges = np.empty((len(mesh.edges), 2), dtype="i")
            mesh.edges.foreach_get("vertices", edges.ravel())
            x, signed, row = chart(points)
            for side, sign in sides:
                centre = np.asarray(work.objects["Eye." + side].matrix_world.translation)
                dry, _ = lid_coordinates(points, edges, centre, sign, subdivision=lod)
                u = signed * sign
                correction, depth = fields[side]
                visible = 1 - quintic(.00065, .00265, abs(x - sample(depth, u, row)))
                skin = quintic(.00042, .00120, dry) * visible
                shift = sample(correction, u, row) * skin
                start = np.interp(u, STATIONS, TRACES[side][0])
                # The malar pad persists through a blink. The part nearest
                # the lower tarsal plate eases out before skin contact.
                mobile = (1 - quintic(4.5, 13, row - start)) * (1 - quintic(.0015, .0045, dry))
                static = (shift * (1 - mobile))[:, None] * forward
                moving = (shift * mobile)[:, None] * forward
                add_field(group, lookup[len(points)], moves[len(points)], static,
                          "Tear trough to cheek " + side)
                key = body.data.shape_keys.key_blocks["Blink." + side]
                add_field(group, lookup[len(points)], moves[len(points)], moving,
                          "Lower tarsal pad " + side, key, "max(0, 1-blink/.75)**2")
        body[MARKER] = True
    finally:
        sculpt.levels = level
        rig.data.pose_position = pose
        work.frame_set(frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()
