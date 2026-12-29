"""Shape the free shafts at the end of the anatomical left moustache."""

import bpy
import numpy as np
from mathutils import Vector

from facial_pose import coordinates, skin_surface, smoothstep
from portrait_groom_registration import bump, retain_shaft_spacing, write_offset
from portrait_hair_volume import pixel_projection
from portrait_motion_review import positions
from speech_pose import ROUND
from whisker_contact import lip_surface, shaft_lift, strand_layout


MARKER = "1860s portrait left moustache turn"


def turn_offset(work, obj, points):
    starts, counts, owners, arc = strand_layout(obj, points)
    tips = (starts + counts - 1)[owners]
    age = arc / arc[tips]
    front, front_row = pixel_projection(work, "HEAD_FRONT", points).T
    profile, row = pixel_projection(work, "HEAD_LEFT", points).T
    front_tip, profile_tip = front[tips], profile[tips]
    unit = work.objects["HEAD_LEFT"].empty_display_size / 724
    exposed = smoothstep(.004, .015, arc)

    # Bow each outer shaft along its own arc. The taper meets the rise
    # at the tip without an abrupt shift at a common image row.
    outer = smoothstep(122, 154, profile_tip) * smoothstep(354, 388, front_tip)
    t = np.clip((age - .46) / .54, 0, 1)
    bow = 16 * t**2 * (1 - t)**2
    forward = 8 * outer * bow
    forward += 1.5 * smoothstep(.55, .94, age) * bump(front, 374, 10)

    # Roll the lowest shafts inward and lift the ends of progressively
    # longer shafts. The middle sweep still covers the same cheek area.
    lower = (row - 425) * smoothstep(426, 435, row)
    rise = .72 * lower * smoothstep(328, 349, front) * smoothstep(103, 119, profile)
    rise += 8.2 * smoothstep(.68, 1, age) * smoothstep(145, 159, profile_tip)
    # The rising tips curl back into the cheek in front view. Keep the
    # width of the lower arm while turning its highest fibers inward.
    spread = smoothstep(385, 407, front_row - rise)
    outward = ((6.8 * spread - 2.8 * (1 - spread))
               * smoothstep(.51, .96, age) * smoothstep(352, 384, front_tip))
    offset = unit * exposed[:, None] * np.column_stack((forward, outward, rise))
    return retain_shaft_spacing(points, offset, starts, owners)


def seat_round_vowel(work, obj):
    """Lift only the free shafts embedded in the cheek in the rounded vowel."""
    body = work.objects["Alexander II | Body"]
    surface = body.modifiers["Portrait | Sculpt surface"]
    level = surface.levels
    try:
        surface.levels = surface.render_levels
        work.frame_set(127)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        matrix = np.array(obj.evaluated_get(graph).matrix_world)
        inverse = np.linalg.inv(matrix[:3, :3]).T
        skin, faces = skin_surface(body, triangles=True)
        points = (positions(obj, graph)[0] - matrix[:3, 3]) @ inverse
        tree = lip_surface((skin - matrix[:3, 3]) @ inverse, faces)
        layout = strand_layout(obj, points)
        starts, _, owners, _ = layout
        lift = shaft_lift(tree, points, layout)
        embedded = np.zeros(len(starts), dtype=bool)
        for index in np.flatnonzero(lift):
            point = Vector(points[index])
            nearest, normal, _, distance = tree.find_nearest(point)
            if distance > .00005 and (point - nearest).dot(normal) < 0:
                embedded[owners[index]] = True
        lift *= embedded[owners]
        key = obj.data.shape_keys.key_blocks[ROUND]
        if key.value < .85:
            raise ValueError("Expected the full rounded vowel at frame 127")
        adjusted = coordinates(key)
        adjusted[:, 0] += lift / key.value
        key.data.foreach_set("co", adjusted.ravel())
        obj.data.update_tag()
    finally:
        surface.levels = level


def apply(work):
    """Fit the neutral turn and carry the common offset through the existing keys."""
    obj = work.objects["Moustache.L"]
    if obj.get(MARKER):
        return
    window = bpy.context.window
    previous, frame = window.scene, work.frame_current
    try:
        window.scene = work
        work.frame_set(1)
        bpy.context.view_layer.update()
        points, _, _ = positions(obj, bpy.context.evaluated_depsgraph_get())
        write_offset(obj, turn_offset(work, obj, points))
        seat_round_vowel(work, obj)
        obj[MARKER] = True
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
