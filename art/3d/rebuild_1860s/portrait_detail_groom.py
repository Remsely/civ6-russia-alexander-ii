"""Fit individual moustache turns, the forelock edge and the two temporal recessions."""
import bpy
import numpy as np
from mathutils import Vector

from facial_pose import coordinates, skin_surface, smoothstep
from portrait_groom_registration import bump, retain_shaft_spacing, write_offset
from portrait_hair_volume import pixel_projection
from portrait_motion_review import positions
from scalp_groom import ORIGIN, Skin
from speech_pose import OPEN, ROUND
from whisker_contact import lip_surface, shaft_lift, strand_layout


MARKER = "1860s lip sweeps and temporal edges"
BLENDED_CURL_CONTACTS = ((.62, .17), (.38, .52))


def moustache(work, obj, points):
    starts, counts, owners, arc = strand_layout(obj, points)
    front = pixel_projection(work, "HEAD_FRONT", points)
    u, row = front.T
    lateral = abs(u - 256)
    side = np.sign(np.median(points[starts, 1]))
    unit = work.objects["HEAD_FRONT"].empty_display_size / 724
    age = arc / np.maximum(arc[starts + counts - 1][owners], 1.e-8)
    free = smoothstep(.0014, .0055, arc)
    turn = smoothstep(88, 135, lateral)
    lobe = 1. - smoothstep(65, 98, lateral)

    # In profile the hairs leave the lip diagonally, swell forward below
    # the nostril, then roll underneath. Both upper and lower shoulders
    # recede from the fullest part without flattening the central section.
    rounded = -.9*bump(row, 378, 15) + 2.5*bump(row, 406, 10)
    forward = rounded*lobe - turn*(7.8 if side < 0 else 3.3)
    # Draw each slender point back towards its sideburn. Long outer fibers
    # turn around a common centre, and end with a continuous rising tangent.
    across = -side*turn*(5.0 + 3.0*smoothstep(.64, 1, age))
    rise = (2.7*bump(lateral, 47, 29) + 1.8*bump(lateral, 111, 16)
            - 5.1*turn*smoothstep(.70, 1, age))
    rim = smoothstep(392, 414, row)
    rise -= (7.8 if side < 0 else 3.7)*bump(lateral, 87, 25)*rim
    # The very back of the curl climbs towards the ear in profile.
    # Rotate its upper fibers while retaining the low sweep across the cheek.
    profile = pixel_projection(work, "HEAD_RIGHT", points)[:,0]
    rise += (6.5 if side < 0 else 8.4)*smoothstep(78,108,lateral)*(
        1-smoothstep(353,382,profile))*smoothstep(.59,.89,age)
    # Arc the two central fans apart under the septum, retaining the root
    # bed across the whole lip. Keep the slight variation between shafts.
    part = side*1.7*bump(lateral, 7, 6)*bump(row, 366, 10)
    across += part + side*1.25*np.sin(2*np.pi*age)*bump(lateral, 45, 30)
    delta = np.column_stack((forward, across, rise))*unit*free[:, None]
    # Round the shafts themselves in side view. A smooth half-ellipse
    # anchored by each strand's two ends preserves depth through the roll.
    # A displacement applied to a few common image rows creates a shelf.
    tips = starts+counts-1
    t = age
    root_x = points[starts,0]
    end_x = points[tips,0]
    half = starts+counts//2
    bulge = np.maximum(points[half,0]-.5*(root_x+end_x),.0010)
    arc_x = ((1-t)*root_x[owners]+t*end_x[owners]
             + bulge[owners]*np.sin(np.pi*t))
    delta[:,0] += .73*lobe*free*(arc_x-points[:,0])
    # Gather the ends around their curved cross-sectional centre. Leave
    # enough individual variation for the silhouette to break into hairs.
    stations = np.arange(90.,149.,4)
    for dim in (0,2):
        coord = points[:,dim]+delta[:,dim]
        centers = np.array([np.median(coord[abs(lateral-u)<3])
                            if np.any(abs(lateral-u)<3) else np.nan for u in stations])
        valid = np.isfinite(centers)
        guide = np.interp(lateral,stations[valid],centers[valid])
        delta[:,dim] += .60*smoothstep(98,140,lateral)*free*(guide-coord)
    write_offset(obj, retain_shaft_spacing(points,delta,starts,owners))


def articulate_curls(work):
    """Seat only contacting free shafts in the two fully articulated speech poses."""
    body = work.objects["Alexander II | Body"]
    surface = body.modifiers["Portrait | Sculpt surface"]
    level, frame = surface.levels, work.frame_current
    try:
        surface.levels = surface.render_levels
        for at, name in ((109, OPEN), (127, ROUND)):
            work.frame_set(at)
            bpy.context.view_layer.update()
            graph = bpy.context.evaluated_depsgraph_get()
            vertices, faces = skin_surface(body, triangles=True)
            for label in ("Moustache.L", "Moustache.R"):
                obj = work.objects[label]
                key = obj.data.shape_keys.key_blocks[name]
                if key.value < .85:
                    raise ValueError("Expected the full speech control at its marked frame")
                matrix = np.array(obj.evaluated_get(graph).matrix_world)
                inverse = np.linalg.inv(matrix[:3,:3]).T
                points = (positions(obj,graph)[0] - matrix[:3,3]) @ inverse
                skin = (vertices - matrix[:3,3]) @ inverse
                tree = lip_surface(skin, faces)
                lift = shaft_lift(tree, points, strand_layout(obj,points))
                if lift.any():
                    adjusted = coordinates(key)
                    adjusted[:,0] += lift/key.value
                    key.data.foreach_set("co",adjusted.astype("f").ravel())
                    obj.data.update_tag()
        articulate_blended_curls(work)
    finally:
        surface.levels = level
        work.frame_set(frame)
        bpy.context.view_layer.update()


def articulate_blended_curls(work):
    """Seat the free shafts against the evaluated skin at mixed vowels."""
    body = work.objects["Alexander II | Body"]
    surface = body.modifiers["Portrait | Sculpt surface"]
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    level, frame = surface.levels, work.frame_current
    work.frame_set(1)
    body_keys = [keys.key_blocks[name] for name in (OPEN, ROUND)]
    values = [key.value for key in body_keys]
    try:
        surface.levels = surface.render_levels
        animation.action = None
        for sample in BLENDED_CURL_CONTACTS:
            for key, value in zip(body_keys, sample):
                key.value = value
            bpy.context.view_layer.update()
            graph = bpy.context.evaluated_depsgraph_get()
            vertices, faces = skin_surface(body, triangles=True)
            for label in ("Moustache.L", "Moustache.R"):
                obj = work.objects[label]
                pose_keys = [obj.data.shape_keys.key_blocks[name] for name in (OPEN, ROUND)]
                matrix = np.array(obj.evaluated_get(graph).matrix_world)
                inverse = np.linalg.inv(matrix[:3, :3]).T
                points = (positions(obj, graph)[0] - matrix[:3, 3]) @ inverse
                tree = lip_surface((vertices - matrix[:3, 3]) @ inverse, faces)
                lift = shaft_lift(tree, points, strand_layout(obj, points))
                if not lift.any():
                    continue
                weights = np.array([key.value for key in pose_keys])
                shares = weights / (weights @ weights)
                for key, share in zip(pose_keys, shares):
                    adjusted = coordinates(key)
                    adjusted[:, 0] += share * lift
                    key.data.foreach_set("co", adjusted.astype("f").ravel())
                obj.data.update_tag()
    finally:
        for key, value in zip(body_keys, values):
            key.value = value
        animation.action, animation.action_slot = action, slot
        surface.levels = level
        work.frame_set(frame)
        bpy.context.view_layer.update()


def scalp(work, points, skin):
    origin = np.asarray(ORIGIN)
    p = points - origin
    r = np.linalg.norm(p, axis=1)
    old = p/r[:, None]
    fx, row = pixel_projection(work, "HEAD_FRONT", points).T
    sx, _ = pixel_projection(work, "HEAD_RIGHT", points).T
    az = np.arctan2(p[:, 1],p[:, 0])
    tilt = np.arccos(np.clip(old[:, 2], -1, 1))
    # Separate the two projected corners; the right recession is broadest
    # below the first wave while the left turns forward higher on the head.
    right = (1 - smoothstep(148,174,fx))*bump(sx,258,29)
    left = smoothstep(329,354,fx)*bump(sx,267,28)
    turn = (-.050*bump(row,219,24)*right + .011*bump(row,149,15)*right
            +.044*bump(row,202,26)*left)
    # Raise the exposed edge at the short swept forelock without pulling
    # its crest or the nape. The cap and all its fibers share this mapping.
    edge = (-.032*bump(fx,204,30)*bump(row,110,15)*smoothstep(.032,.064,points[:,0])
            + .072*bump(row,146,20)*left)
    theta = az + turn
    phi = tilt + edge
    new = np.column_stack((np.cos(theta)*np.sin(phi),np.sin(theta)*np.sin(phi),np.cos(phi)))
    delta = np.zeros_like(points)
    for i in np.flatnonzero(abs(turn)+abs(edge) > .00015):
        old_depth = skin.tree.ray_cast(ORIGIN,Vector(old[i]),.17)[3]
        new_depth = skin.tree.ray_cast(ORIGIN,Vector(new[i]),.17)[3]
        if old_depth is None or new_depth is None:
            raise ValueError("Temporal edge moved beyond its support")
        delta[i] = new[i]*(new_depth+r[i]-old_depth)-p[i]
    return delta


def apply(work):
    if work.get(MARKER):
        return
    graph = bpy.context.evaluated_depsgraph_get()
    for name in ("Moustache.L", "Moustache.R"):
        obj = work.objects[name]
        moustache(work, obj, positions(obj,graph)[0])
    skin = Skin(work)
    for obj in work.collection.children["Scalp"].all_objects:
        points = positions(obj,graph)[0]
        write_offset(obj, scalp(work,points,skin))
    articulate_curls(work)
    work[MARKER] = True
