"""Model the lower orbital pad and the cheek turning over the nasolabial fold."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from face_sculpt import positions
from facial_pose import skin_surface, smoothstep
from portrait_brow_arch import PROFILE
from portrait_detail_cheeks import filtered_depth
from portrait_eye_registration import FRONT_Z, PIXEL
from portrait_groom_registration import bump
from portrait_motion_review import positions as strand_positions


MARKER = "1860s | Orbital pad and nasolabial bank"


def contact_tree(collection, graph):
    samples = []
    for obj in collection.all_objects:
        points, starts, _ = strand_positions(obj, graph)
        shafts = np.ones(len(points)-1, dtype=bool)
        shafts[starts[1:]-1] = False
        samples.extend((points, .5*(points[1:]+points[:-1])[shafts]))
    samples = np.vstack(samples)
    tree = KDTree(len(samples))
    for i, point in enumerate(samples):
        tree.insert(point, i)
    tree.balance()
    return tree


def keep_attachments(points, delta, tree, mask, inner, outer):
    ids = np.flatnonzero(mask & (np.linalg.norm(delta, axis=1) > 1e-8))
    distances = np.array([tree.find(points[i])[2] for i in ids])
    delta[ids] *= smoothstep(inner, outer, distances)[:,None]


def displacement(points, fair):
    x, y, z = points.T
    u = np.abs(y) / PIXEL
    row = 361.5 - (z - FRONT_Z) / PIXEL
    facing = smoothstep(.053, .079, x)
    # Work below the actual wet margin. The lid and the tissue resting
    # on the malar fat pad have different curvature and travel on blink.
    margin = 269.7 + 7.1 * bump(u, 58, 22)
    under = (smoothstep(22, 38, u) * (1-smoothstep(89, 107, u))
             * smoothstep(1.3, 5.2, row-margin) * (1-smoothstep(302, 314, row)))
    pad_center = 280 + 8.1*bump(u, 54, 22) - .07*(u-57)
    filtered = fair(points)
    # The medial and lateral pockets sit at different heights. The cheek
    # catches the outer end; a continuous tube here reads as a swollen lid.
    medial = bump(u, 41, 12)*bump(row, pad_center+1.4, 6.4)
    lateral_pad = bump(u, 69, 15)*bump(row, pad_center+3.4, 8.2)
    tear_trough = bump(u, 43, 16)*bump(row, pad_center+10.2, 6.7)
    depth = under * (.76*filtered + .00054*medial + .00062*lateral_pad - .00024*tear_trough)
    # A mature upper lid carries more skin under the lateral brow. Grow
    # the drape from the orbital roof and roll it away above the wet edge.
    upper_margin = 269.2 - 11.6*bump(u, 58, 24)
    hood = (bump(u, 70, 22)*bump(row, upper_margin-7.6, 4.9)
            *smoothstep(242, 249, row)*(1-smoothstep(-4.8, -2.0, row-upper_margin)))
    depth += .00082*hood
    # The upper cheek rolls over the oblique attachment next to the ala.
    # Its broad outer bank descends with the cheek. The fine crease lives
    # in the skin layer, so the control mesh never acquires a knife edge.
    fold = 34.0 + .50*(row-327) - .0025*(row-327)**2
    side = u-fold
    cheek = smoothstep(322, 342, row)*(1-smoothstep(363, 382, row))*smoothstep(37, 49, u)
    medial_bank = cheek * bump(side, 14, 11)
    depth += .00125*medial_bank - .00024*cheek*bump(side, .3, 5.3)
    # Smooth the stepped orbital edge outside the eye into the temple.
    corner = smoothstep(88, 98, u)*(1-smoothstep(109, 124, u))*bump(row, 273, 8.5)
    depth += .89*corner*filtered
    # Low, fleshy banks beside each corrugator are visible even when the
    # face is at rest. The overlying fine furrows are carried by the UVs.
    brow = (smoothstep(207, 220, row)*(1-smoothstep(238, 244, row))
            * (1-smoothstep(24, 32, u)))
    fold_axis = 18.4 - .23*(row-218)
    depth += brow * (.00068*bump(u, fold_axis+4.4, 4.6) - .00039*bump(u, fold_axis-1.1, 3.0))
    # Broad folds of the frontalis turn with the forehead. Each bank
    # loses relief at a different point before it meets the temple.
    for level, amplitude, phase in ((177,.00045,.35),(195,.00033,1.7),(207,.00048,2.4)):
        center = level + 8.9*(u/95)**2 + 1.65*np.sin(y/PIXEL/20 + phase)
        weight = (1-smoothstep(70, 111, u))*(.67+.33*np.cos(y/PIXEL/27-phase))
        depth += amplitude*weight*(bump(row, center-2.9, 3.6)-.90*bump(row, center+1.6, 3.1))
    depth *= facing
    # The outer eye fans out over the side of the skull. These rounded
    # folds change actual light-facing area as the head turns.
    outside = smoothstep(83, 96, u)*(1-smoothstep(113, 130, u))*smoothstep(.030, .065, x)
    branch = u-88
    for center, amplitude in ((267-.24*branch-.0009*branch**2,.00052),
                              (271+.12*branch-.0023*branch**2,.00047),
                              (275+.46*branch-.0013*branch**2,.00062)):
        depth += outside*amplitude*(bump(row, center+2.3, 2.45)-.78*bump(row, center-.9, 2.12))
    lateral = np.clip(y/.061, -.80, .80)
    return np.column_stack((depth, .72*lateral*depth,
                            -.00032*under*facing*bump(row, pad_center, 8) - .00034*hood*facing
                            -.00055*medial_bank*facing))


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    rig = work.objects["Alexander II | Audience rig"]
    window = bpy.context.window
    previous, frame, lod, pose = window.scene, work.frame_current, sculpt.levels, rig.data.pose_position
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        points, triangles = skin_surface(body, triangles=True)
        tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
        fair = filtered_depth(tree, 122, 389, 258, 328, 5.8)
        graph = bpy.context.evaluated_depsgraph_get()
        brows = contact_tree(work.collection.children["Brows"], graph)
        whiskers = contact_tree(work.collection.children["Whiskers"], graph)

        group = body.modifiers[PROFILE].node_group
        tables = {node.inputs["Object"].default_value.name: node.inputs["Object"].default_value.data
                  for node in group.nodes if node.bl_idname == "GeometryNodeObjectInfo"
                  and node.inputs["Object"].default_value}
        inverse = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])
        for level in range(sculpt.render_levels + 1):
            sculpt.levels = level
            bpy.context.view_layer.update()
            points = skin_surface(body)
            table = tables[f"{PROFILE} L{level}"]
            if len(points) != len(table.vertices):
                raise ValueError(f"Unregistered portrait surface at level {level}")
            delta = displacement(points, fair)
            # Retain the moving skin under existing hair, including the
            # clearance that the speech and brow keys require along a shaft.
            rows = 361.5 - (points[:,2]-FRONT_Z)/PIXEL
            keep_attachments(points, delta, whiskers, rows>302, .0034, .0062)
            keep_attachments(points, delta, brows, rows<266, .0008, .0026)
            coords = positions(table) + delta @ inverse.T
            table.vertices.foreach_set("co", coords.astype("f").ravel())
            table.update()
        body[MARKER] = True
    finally:
        rig.data.pose_position = pose
        sculpt.levels = lod
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
