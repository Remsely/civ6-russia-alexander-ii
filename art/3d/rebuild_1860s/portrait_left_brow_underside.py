"""Turn the left medial brow around its orbital shelf in the low camera."""
import bpy
import numpy as np
from mathutils import Vector

from facial_pose import skin_surface, smoothstep
from portrait_brow_arch import DETAIL_BINDING, bind_material_roots
from portrait_brow_finish import NAMES
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_groom_registration import write_offset
from portrait_motion_review import positions


MARKER = "1860s | Medial left brow on the orbital shelf"


def comb_head(groom, points, starts, ends, skin):
    offset = np.zeros_like(points)
    ray = Vector((-1, 0, 0))
    for index, (start, end) in enumerate(zip(starts, ends)):
        strand = points[start:end+1]
        root = strand[0]
        u = root[1] / PIXEL
        row = 361.5 - (root[2] - FRONT_Z) / PIXEL
        head = 1 - smoothstep(26, 45, u)
        if not head:
            continue
        medial = 1 - smoothstep(14, 32, u)
        low = smoothstep(247, 261, row)
        feather = 1 - smoothstep(13, 23, u)
        # Roots below the shelf form the vertical fringe in the low camera.
        # Slide the lowest ones farther, retaining the spread of the bank.
        rise = head * (.35 + (.29 + .27*medial)*np.logaddexp(0, row-250)) * PIXEL
        lateral = head * (2 + 4*medial) * (.55 + .45*low) * PIXEL + 2.8*PIXEL*feather
        relative = strand-root
        along = np.linspace(0, 1, len(strand))
        target = strand.copy()
        target[:, 1] += lateral + head*(.00045*along + .17*relative[:, 2]) - .21*feather*relative[:, 1]
        target[:, 2] += rise - head*(.46 + .12*medial)*relative[:, 2] - .12*feather*relative[:, 2]
        for old_point, new_point in zip(strand, target):
            old = skin.ray_cast(Vector((.17, old_point[1], old_point[2])), ray, .13)[0]
            new = skin.ray_cast(Vector((.17, new_point[1], new_point[2])), ray, .13)[0]
            if old is None or new is None:
                raise ValueError(f"No orbital shelf for strand {index} of {groom.name}")
            new_point[0] += new.x - old.x
        # The frontal depth alone does not ensure contact on a sloping bank.
        # Use the physical strand radius and taper the correction to the shaft.
        point = Vector(target[0])
        hit, normal, _, distance = skin.find_nearest(point)
        radius = groom.data.bevel_depth * groom.data.splines[index].points[0].radius
        if (point-hit).dot(normal) > 0 and distance > radius:
            adjustment = np.asarray(hit - .45*radius*normal - point)
            target += (1 - smoothstep(0, .35, along))[:, None] * adjustment
        offset[start:end+1] = target-strand
    return offset


def apply(work):
    groom = work.objects[NAMES[0]]
    if groom.get(MARKER):
        return
    body = work.objects["Alexander II | Body"]
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    window = bpy.context.window
    scene, frame, lod = window.scene, work.frame_current, sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        points, starts, ends = positions(groom, bpy.context.evaluated_depsgraph_get())
        skin = brow_surface(*skin_surface(body, triangles=True))
        write_offset(groom, comb_head(groom, points, starts, ends, skin))
        if DETAIL_BINDING in body:
            del body[DETAIL_BINDING]
        bind_material_roots(work, final_detail=True)
        groom[MARKER] = True
    finally:
        sculpt.levels = lod
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()
