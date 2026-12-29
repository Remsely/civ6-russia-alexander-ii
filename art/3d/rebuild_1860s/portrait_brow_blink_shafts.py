"""Ease closed eyebrow shafts through the skin without moving their follicles."""

import bpy
import numpy as np
from mathutils import Vector

from facial_pose import SMILE, STERN, coordinates, skin_surface, smoothstep
from portrait_eye_registration import brow_surface
from portrait_motion_review import positions
from whisker_contact import strand_layout


KEY = "Portrait | Blink shaft clearance"
OBJECTS = {"R": "Brows | R | Arch fibers", "L": "Brows | L | Arch fibers"}
INNER_BANK = {
    "R": (.0025, .006, .018, .023),
    "L": (.0030, .0056, .020, .0255),
}


def anterior_clearance(surface, points):
    clearance = np.full(len(points), np.nan)
    direction = Vector((-1, 0, 0))
    for index, (x, y, z) in enumerate(points):
        skin, _, _, _ = surface.ray_cast(Vector((.17, y, z)), direction, .125)
        if skin is not None:
            clearance[index] = x - skin.x
    return clearance


def release_shaft(obj, side, open_points, closed_points, open_skin, closed_skin):
    starts, counts, _, arc = strand_layout(obj, open_points)
    inner, full_inner, full_outer, outer = INNER_BANK[side]
    lateral = abs(open_points[:, 1])
    region = smoothstep(inner, full_inner, lateral)
    region *= 1 - smoothstep(full_outer, outer, lateral)
    free = smoothstep(.00060, .00165, arc) * region
    active = np.flatnonzero(free > .004)
    radii = np.concatenate([
        [point.radius * obj.data.bevel_depth for point in strand.points]
        for strand in obj.data.splines
    ])
    before = anterior_clearance(open_skin, open_points[active]) + radii[active]
    after = anterior_clearance(closed_skin, closed_points[active]) + radii[active]
    valid = np.isfinite(before) & np.isfinite(after)
    active, before, after = active[valid], before[valid], after[valid]

    # Correct the sections that emerge in the open pose and disappear
    # under the closed skin. Leave exposed sections and the roots fixed.
    emerged = smoothstep(0, .000085, before)
    buried = 1 - smoothstep(-.00007, 0, after)
    clearance = np.minimum(.00010, .45 * before)
    required = np.clip(1.1 * (clearance - after), 0, .00110)
    lift = np.zeros(len(open_points))
    lift[active] = required
    for start, count in zip(starts, counts):
        end = start + count
        samples = lift[start:end]
        if not samples.any():
            continue
        positions_along_shaft = arc[start:end]
        spacing = (positions_along_shaft[:, None] - positions_along_shaft) / .00058
        weight = np.exp(-.5 * spacing ** 2)
        lift[start:end] = .64 * samples + .36 * (weight @ samples) / weight.sum(axis=1)

    offset = np.zeros_like(open_points)
    offset[active, 0] = lift[active] * free[active] * emerged * buried
    return offset


def add_blink_key(obj, blink, offset):
    block = obj.shape_key_add(name=KEY, from_mix=False)
    basis = obj.data.shape_keys.reference_key
    block.relative_key = basis
    world_to_local = np.linalg.inv(np.asarray(obj.matrix_world)[:3, :3]).T
    local = coordinates(basis) + offset @ world_to_local
    block.data.foreach_set("co", np.asarray(local, dtype="f").ravel())

    driver = block.driver_add("value").driver
    driver.type = "SCRIPTED"
    variable = driver.variables.new()
    variable.name = "blink"
    target = variable.targets[0]
    target.id_type = "KEY"
    target.id = blink.id_data
    target.data_path = blink.path_from_id("value")
    driver.expression = "blink*blink*(3.0-2.0*blink)"


def apply(work):
    """Keep the original neutral curves and add release only during a blink."""
    pending = {side: work.objects[name] for side, name in OBJECTS.items()
               if KEY not in work.objects[name].data.shape_keys.key_blocks}
    if not pending:
        return
    window = bpy.context.window
    previous_scene, previous_frame = window.scene, work.frame_current
    window.scene = work
    work.frame_set(1)
    body = work.objects["Alexander II | Body"]
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    previous_level = sculpt.levels
    keys = body.data.shape_keys
    animation = keys.animation_data
    previous_action, previous_slot = animation.action, animation.action_slot
    key_names = (STERN, SMILE, "Blink.R", "Blink.L")
    controls = {name: keys.key_blocks[name] for name in key_names}
    previous_values = {name: key.value for name, key in controls.items()}

    try:
        sculpt.levels = sculpt.render_levels
        animation.action = None
        for control in controls.values():
            control.value = 0.0
        bpy.context.view_layer.update()
        open_skin = brow_surface(*skin_surface(body, triangles=True))
        graph = bpy.context.evaluated_depsgraph_get()
        for side, obj in pending.items():
            open_points = positions(obj, graph)[0]
            blink = controls["Blink." + side]
            blink.value = 1.0
            bpy.context.view_layer.update()
            closed_skin = brow_surface(*skin_surface(body, triangles=True))
            closed_points = positions(obj, graph)[0]
            offset = release_shaft(obj, side, open_points, closed_points, open_skin, closed_skin)
            blink.value = 0.0
            bpy.context.view_layer.update()
            add_blink_key(obj, blink, offset)
    finally:
        for name, key in controls.items():
            key.value = previous_values[name]
        animation.action = previous_action
        animation.action_slot = previous_slot
        sculpt.levels = previous_level
        work.frame_set(previous_frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()
