"""Seat the portrait brows along the registered frontal arch and fair the glabella."""
import bpy
import numpy as np
from mathutils import Vector

from face_sculpt import positions as mesh_positions
from facial_pose import skin_surface, smoothstep
from portrait_brow_arch import DETAIL_BINDING, PROFILE, bind_material_roots
from portrait_brow_finish import NAMES
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_groom_registration import write_offset
from portrait_motion_review import positions


MARKER = "1860s | Portrait brow and nasion fit"
ROOT_CONTACT = "1860s | Raised left brow follicle contact"


def seat_lifted_roots(work):
    """Seat exposed roots along the lifted left lower bank at their actual radius."""
    body = work.objects["Alexander II | Body"]
    if body.get(ROOT_CONTACT):
        return
    obj = work.objects[NAMES[0]]
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    window = bpy.context.window
    scene, frame, lod = window.scene, work.frame_current, sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        skin = brow_surface(*skin_surface(body, triangles=True))
        p, starts, ends = positions(obj, bpy.context.evaluated_depsgraph_get())
        offset = np.zeros_like(p)
        for i, (start, end) in enumerate(zip(starts, ends)):
            root = Vector(p[start])
            u, row = root.y / PIXEL, 361.5 - (root.z - FRONT_Z) / PIXEL
            if not (30 < u < 63 and 245 < row < 258):
                continue
            hit, normal, _, distance = skin.find_nearest(root)
            radius = obj.data.bevel_depth * obj.data.splines[i].points[0].radius
            if (root-hit).dot(normal) <= 0 or distance <= radius:
                continue
            strand = p[start:end+1]
            arc = np.r_[0., np.linalg.norm(np.diff(strand, axis=0), axis=1).cumsum()]
            # Sink just the root into the skin. Ease into the existing shaft
            # along its first third, leaving the exposed contour and tip in place.
            weight = 1 - smoothstep(0, arc[-1]/3, arc)
            offset[start:end+1] = weight[:, None] * np.asarray(hit - .5*radius*normal - root)
        write_offset(obj, offset)
        if DETAIL_BINDING in body:
            del body[DETAIL_BINDING]
        bind_material_roots(work, final_detail=True)
        body[ROOT_CONTACT] = True
    finally:
        sculpt.levels = lod
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()


def fair_glabella(body, sculpt):
    group = body.modifiers[PROFILE].node_group
    tables = {len(table.data.vertices): table.data for node in group.nodes
              if node.bl_idname == "GeometryNodeObjectInfo"
              for table in (node.inputs["Object"].default_value,)}
    for lod in range(sculpt.render_levels + 1):
        sculpt.levels = lod
        bpy.context.view_layer.update()
        p = skin_surface(body)
        x, y, z = p.T
        u = abs(y) / PIXEL
        row = 361.5 - (z - FRONT_Z) / PIXEL
        # The centre falls behind the banks ~1.4 mm above the nasal root.
        # Retain a shallow saddle and fade out before the nasal bridge.
        depth = (.00078 * np.exp(-.5 * ((row-235)/11)**2)
                 * (1-smoothstep(3, 19, u)) * smoothstep(.083, .091, x)
                 * (1-smoothstep(246, 254, row)))
        # Both the projecting skin and the shafts make the secondary peak in
        # profile. Round the medial shelf back into the root of the nose.
        shelf = (np.exp(-.5*((u-32)/12)**2 - .5*((row-243)/6.5)**2)
                 * smoothstep(9, 18, u) * smoothstep(.084, .092, x)
                 * (1-smoothstep(248, 254, row)))
        depth -= .00098*shelf
        field = np.zeros_like(p)
        field[:, 0] = depth
        mesh = tables[len(p)]
        delta = field @ np.linalg.inv(np.asarray(body.matrix_world)[:3, :3]).T
        mesh.vertices.foreach_set("co", (mesh_positions(mesh)+delta).astype("f").ravel())
        mesh.update()


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    window = bpy.context.window
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    scene, frame, lod = window.scene, work.frame_current, sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        before = brow_surface(*skin_surface(body, triangles=True))
        fair_glabella(body, sculpt)
        bpy.context.view_layer.update()
        after = brow_surface(*skin_surface(body, triangles=True))
        direction = Vector((-1, 0, 0))
        for side, name in zip(("L", "R"), NAMES):
            obj = work.objects[name]
            p = positions(obj, bpy.context.evaluated_depsgraph_get())[0]
            u = abs(p[:, 1])/PIXEL
            target = p.copy()
            if side == "R":
                # The lateral lock had a second high point at column 155.
                # Turn it towards the reference tail without dropping its tip.
                shift = (8.2*smoothstep(77, 101, u)*(1-smoothstep(101, 113, u))
                         - 1.6*np.exp(-.5*((u-72)/13)**2))
                target[:, 2] -= PIXEL*shift
            else:
                target[:, 2] += 2.4*PIXEL*np.exp(-.5*((u-54)/24)**2)
            for a,b in zip(p, target):
                old = before.ray_cast(Vector((.16, *a[1:])), direction, .13)[0]
                new = after.ray_cast(Vector((.16, *b[1:])), direction, .13)[0]
                if old is None or new is None:
                    raise ValueError(f"Missing registered brow surface under {name}")
                b[0] += new.x-old.x
            write_offset(obj, target-p)
        if DETAIL_BINDING in body:
            del body[DETAIL_BINDING]
        bind_material_roots(work, final_detail=True)
        body[MARKER] = True
    finally:
        sculpt.levels = lod
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()
