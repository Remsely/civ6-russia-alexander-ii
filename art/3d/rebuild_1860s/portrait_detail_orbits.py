"""Refine the orbital crests, eyelid folds and brow shafts in registered space."""

import bpy
import numpy as np

from face_sculpt import positions
from facial_pose import skin_surface, smoothstep
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_brow_finish import NAMES
from portrait_orbital_planes import LOWER_PAD
from portrait_groom_registration import write_offset
from portrait_motion_review import positions as strand_positions
from mathutils import Vector


MARKER = "1860s | Narrowed orbital cushion"


def bell(value, centre, width):
    return np.exp(-.5 * ((value - centre) / width) ** 2)


def refine(points):
    x, y, z = points.T
    u = np.abs(y) / PIXEL
    row = 361.5 - (z - FRONT_Z) / PIXEL
    skin = smoothstep(.066, .081, x)
    support = skin * smoothstep(21, 39, u) * (1 - smoothstep(75, 89, u))
    lower = np.zeros_like(points)
    # In the front plate the tear trough climbs toward the nasal end. The
    # evaluated surface breaks about seven pixels below that line centrally.
    trough = np.interp(u, (22, 33, 47, 57, 69, 77, 83), (286, 291, 297, 299, 299, 298, 291))
    rise = bell(row, trough, 7.3) * support
    lower[:, 2] = PIXEL * 5.5 * rise
    lower[:, 0] = .00043 * rise
    # Preserve the wet edge and make the rounded pad descend from it.
    pad = bell(row, 280.5, 3.8) * support * smoothstep(275, 279, row)
    lower[:, 2] -= 1.75 * PIXEL * pad
    # The upper fold sits above the independently registered aperture. Move
    # only the exposed upper bank; the open-fold field fades out during blink.
    upper = np.zeros_like(points)
    centre = 255.8 + .0058 * (u - 57) ** 2
    upper[:, 2] = (1.45 * PIXEL * skin * smoothstep(34, 46, u)
                   * (1 - smoothstep(72, 84, u)) * bell(row, centre, 2.75))
    return lower + upper


def bony_crest(points):
    """Round the right superciliary eminence above the old low central crest."""
    x, y, z = points.T
    u = -y / PIXEL
    row = 361.5 - (z - FRONT_Z) / PIXEL
    crest = 236.4 + .0028 * (u - 64) ** 2
    mask = smoothstep(38, 54, u) * (1 - smoothstep(83, 98, u)) * smoothstep(.065, .078, x)
    return .00057 * mask * (bell(row, crest, 4.8) - .65 * bell(row, crest + 8, 5.5))


def settle_brow_tips(work, body):
    """Comb exposed shafts toward the frontal hair envelope, retaining root seating."""
    vertices, faces = skin_surface(body, triangles=True)
    skin = brow_surface(vertices, faces)
    graph = bpy.context.evaluated_depsgraph_get()
    ray = Vector((-1, 0, 0))
    for side, name in zip(("L", "R"), NAMES):
        obj = work.objects[name]
        p, starts, ends = strand_positions(obj, graph)
        strand = np.repeat(np.arange(len(starts)), ends - starts + 1)
        t = (np.arange(len(p)) - starts[strand]) / (ends[strand] - starts[strand])
        u = np.abs(p[:, 1]) / PIXEL
        # The right eyebrow's descending outer third in the frontal plate
        # starts earlier. The left brow needs a smaller central adjustment.
        if side == "R":
            down = 3.8 * bell(u, 49, 14) + 2.3 * bell(u, 92, 12)
        else:
            down = 1.4 * bell(u, 65, 18)
        delta = np.zeros_like(p)
        delta[:, 2] = -down * PIXEL * smoothstep(.30, .88, t)
        for i in np.flatnonzero(np.abs(delta[:, 2]) > 1e-7):
            x, y, z = p[i]
            old = skin.ray_cast(Vector((.16, y, z)), ray, .13)[0]
            new = skin.ray_cast(Vector((.16, y, z + delta[i, 2])), ray, .13)[0]
            if old is not None and new is not None:
                delta[i, 0] = new.x - old.x
        delta[:, 0] += bony_crest(p + delta)
        write_offset(obj, delta)


def apply(work):
    body = work.objects["Alexander II | Body"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    if group.get(MARKER):
        return
    lookup = next(node for node in group.nodes if node.bl_idname == "GeometryNodeObjectInfo")
    table = lookup.inputs["Object"].default_value.data
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    window = bpy.context.window
    original, frame, level = window.scene, work.frame_current, sculpt.levels
    rig = work.objects["Alexander II | Audience rig"]
    pose = rig.data.pose_position
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        points = positions(body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data)
        if len(points) != len(table.vertices):
            raise ValueError("Orbital field requires the registered render subdivision")
        # Both banks move clear of the closing lids with the existing
        # independent left/right quadratic release.
        field = table.attributes["Open lid folds"]
        values = np.empty_like(points)
        field.data.foreach_get("vector", values.ravel())
        field.data.foreach_set("vector", (values + refine(points)).ravel())
        crest_field = table.attributes[LOWER_PAD]
        crest_field.data.foreach_get("vector", values.ravel())
        values[:, 0] += bony_crest(points)
        crest_field.data.foreach_set("vector", values.ravel())
        table.update()
        settle_brow_tips(work, body)
        group[MARKER] = True
    finally:
        rig.data.pose_position = pose
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = original
        bpy.context.view_layer.update()
