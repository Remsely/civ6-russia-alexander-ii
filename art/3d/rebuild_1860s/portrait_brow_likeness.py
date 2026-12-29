"""Shape the eyebrows against the approved front and oblique portraits."""

import bpy
import numpy as np
from mathutils import Vector

from facial_pose import SMILE, STERN, skin_surface, smoothstep
from portrait_brow_groom_fit import BODY, LOD_ATTACHMENT, attach_coarse, attach_motion, rank_roots, surface_depth
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_motion_review import positions
from scalp_groom import surface_mat


MARKER = "1860s | Portrait likeness brows"

# A soft perimeter rather than the edge of the darkest core. Stations are
# distances from the midline, with top and bottom rows on the 512 x 724 plate.
# The nearer brow in the approved oblique portrait has a heavier inner bank
# and a longer descending end. Keep the two sides independently shaped.
ARCH = {
    "R": ((17, 253, 257), (21, 248, 261), (31, 244, 261), (45, 242, 258),
          (59, 240, 254), (71, 240, 252), (83, 242, 254), (94, 247, 257),
          (102, 254, 261), (109, 260, 263)),
    "L": ((19, 252, 255), (23, 246, 260), (32, 242, 260), (45, 239, 257),
          (60, 237.8, 253.5), (72, 238.8, 252), (85, 242, 253),
          (96, 246, 255), (103, 252, 257.5), (109, 258, 261)),
}
SHADES = (
    (.085, .047, .029), (.107, .062, .041), (.132, .079, .053),
    (.158, .098, .066), (.189, .123, .085), (.224, .155, .112),
    (.261, .191, .144),
)


def outline(side, u):
    stations, *edges = np.array(ARCH[side]).T
    return [(.25 * np.interp(u - 1.4, stations, edge) + .5 * np.interp(u, stations, edge)
             + .25 * np.interp(u + 1.4, stations, edge)) for edge in edges]


def comb(obj, side, tree, graph, materials):
    points, start, end = positions(obj, graph)
    counts = end - start + 1
    owner = np.repeat(np.arange(len(start)), counts)
    t = (np.arange(len(points)) - start[owner]) / (counts[owner] - 1)
    sign = 1 if side == "L" else -1
    old_u = sign * points[start, 1] / PIXEL
    old_row = 361.5 - (points[start, 2] - FRONT_Z) / PIXEL
    row_rank = rank_roots(old_u, old_row)
    inner, outer = ARCH[side][0][0], ARCH[side][-1][0]
    rank = (old_u - old_u.min()) / (old_u.max() - old_u.min())
    u_root = inner + 1.2 + (outer - inner - 7) * rank**1.05
    rng = np.random.default_rng(1286 if side == "R" else 1901)
    variations = rng.uniform(-1, 1, (5, len(start)))
    head = 1 - smoothstep(inner + 2, inner + 36, u_root)
    tail = smoothstep(outer - 43, outer - 5, u_root)
    feather = smoothstep(-.1, .77, variations[4]) * head
    reach = (8.5 + 3.9 * variations[0]) * (1 - head * (.53 + .41 * variations[1]))
    reach -= head * (1.9 + .55 * variations[4])
    reach -= (2.6 + .8 * variations[0]) * feather
    reach = np.clip(reach, inner - u_root - .7 - 2.2 * feather, outer - u_root + .45)
    u = u_root[owner] + reach[owner] * t**(1.02 + .35 * head[owner])

    # The medial fan grows up and out from its lower bank. Rotation towards
    # the main arch is gradual, and the outer strands follow the descent of
    # the ridge towards the temple.
    root_spread = .08 + .87 * row_rank
    sweep = head * (.23 + .20 * row_rank) + (1 - head) * (.13 * row_rank - .075)
    sweep += .15 * variations[2]
    spread = root_spread[owner] - sweep[owner] * t
    spread += (.07 * variations[3, owner]) * np.sin(np.pi * t)
    upper, lower = outline(side, u)
    row = upper + np.clip(spread, -.06, 1.06) * (lower - upper)
    row -= (1.2 + .75 * variations[0, owner]) * head[owner] * t
    row -= (3.4 + 1.3 * variations[1, owner]) * feather[owner] * t
    crown = np.exp(-.5 * ((u - (64 if side == "R" else 72)) / 13)**2)
    row -= crown * np.clip(1 - spread, 0, 1) * (1.55 + .65 * variations[3, owner])

    points[:, 1] = sign * u * PIXEL
    points[:, 2] = FRONT_Z + (361.5 - row) * PIXEL
    loft = (.118 + .034 * variations[3]) * (1 - .34 * tail)
    depth = .153 + head * (.041 + .049 * variations[2])
    clearance = loft[owner] * np.sin(.94 * np.pi * t) - depth[owner] * (1 - t)**4 + .017 * t
    points[:, 0] = surface_depth(tree, points) + clearance * .001

    # Keep a softly feathered edge around a continuous inner body. The tail
    # thins gradually, preserving visible fibers along its turn in profile.
    edge = smoothstep(.54, 1, np.abs(2 * row_rank - 1))
    thickness = (1.12 + .28 * variations[4]) * (1 - .48 * tail) * (1 - .45 * edge)
    inner_fade = 1 - smoothstep(inner + 1, inner + 13, u_root)
    thickness *= (1 - .75 * inner_fade) * (1 - .51 * feather)
    pigment = .27 + .24 * variations[0] + .22 * edge + .44 * tail + .06 * head
    pigment += .20 * inner_fade + .19 * feather
    obj.data.materials.clear()
    for material in materials:
        obj.data.materials.append(material)
    for i, strand in enumerate(obj.data.splines):
        for point, position in zip(strand.points, t[start[i]:end[i] + 1]):
            point.radius = thickness[i] * (.035 + .965 * (1 - smoothstep(.27, 1, position)))
        strand.material_index = int(np.clip(pigment[i] * len(materials), 0, len(materials) - 1))
    return points


# Probe independent and combined eyelid and forehead motion. A coarse quad
# can change its tessellation even when the detailed skin stays well behaved.
COARSE_CONTACT_POSES = (
    (0, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0),
    (.375, .625, .375, 0), (.47, .35, .72, .57),
    (1, 1, 0, 1), (1, 0, 1, 1), (.5, .75, .75, 1),
)


def coarse_lookup(brow):
    group = brow.modifiers[LOD_ATTACHMENT].node_group
    for node in group.nodes:
        if node.bl_idname == "GeometryNodeObjectInfo":
            data = node.inputs["Object"].default_value.data
            if data.attributes.get("triangle"):
                return data
    raise ValueError(f"{brow.name} has no coarse root table")


def closest_edge(vertices, triangle, weights, edges):
    point = weights @ vertices[triangle]
    best_distance = np.inf
    best_weights = None
    for i, j in ((0, 1), (1, 2), (2, 0)):
        if tuple(sorted((triangle[i], triangle[j]))) not in edges:
            continue
        a, b = vertices[triangle[[i, j]]]
        along = b - a
        edge_length_squared = along @ along
        if edge_length_squared <= 1e-14:
            continue
        t = np.clip((point - a) @ along / edge_length_squared, 0, 1)
        distance = np.linalg.norm(point - a - t * along)
        if distance < best_distance:
            best_distance = distance
            best_weights = np.zeros(3)
            best_weights[i], best_weights[j] = 1 - t, t
    if best_weights is None:
        best_weights = np.eye(3)[np.argmin(np.linalg.norm(vertices[triangle] - point, axis=1))]
    return best_weights


def reseat_coarse_roots(body, sculpt, brows, controls):
    """Repair only coarse anchors that lose skin contact in a mixed pose."""
    values = [key.value for key in controls]
    level = sculpt.levels
    layout = {}
    for brow in brows:
        lengths = np.array([len(strand.points) for strand in brow.data.splines])
        starts = np.cumsum(lengths) - lengths
        radii = np.array([strand.points[0].radius for strand in brow.data.splines]) * brow.data.bevel_depth
        count = lengths.sum()
        table = coarse_lookup(brow)
        indices = np.empty((2, count, 3), dtype="f")
        weights = np.empty_like(indices)
        table.attributes["triangle"].data.foreach_get("vector", indices.ravel())
        table.attributes["weights"].data.foreach_get("vector", weights.ravel())
        layout[brow.name] = (table, starts, radii, indices.astype(int), weights)

    try:
        for bank, coarse in enumerate((1, 0)):
            sculpt.levels = coarse
            for key in controls:
                key.value = 0
            bpy.context.view_layer.update()
            graph = bpy.context.evaluated_depsgraph_get()
            mesh = body.evaluated_get(graph).data
            indices = np.empty((len(mesh.edges), 2), dtype="i")
            mesh.edges.foreach_get("vertices", indices.ravel())
            edges = set(map(tuple, np.sort(indices, axis=1)))
            neutral = skin_surface(body)
            failed = {name: np.zeros(len(data[1]), dtype=bool) for name, data in layout.items()}
            for pose in COARSE_CONTACT_POSES:
                for key, value in zip(controls, pose):
                    key.value = value
                bpy.context.view_layer.update()
                points, faces = skin_surface(body, triangles=True)
                contact = brow_surface(points, faces)
                for name, (_, starts, radii, indices, weights) in layout.items():
                    anchors = np.einsum("ni,nij->nj", weights[bank, starts], points[indices[bank, starts]])
                    for i, (anchor, radius) in enumerate(zip(anchors, radii)):
                        if failed[name][i]:
                            continue
                        location = Vector(anchor)
                        hit, normal, *_ = contact.find_nearest(location)
                        failed[name][i] = (location - hit).dot(normal) > .85 * radius
            for name, (table, starts, _, indices, weights) in layout.items():
                affected = starts[failed[name]]
                for i in affected:
                    weights[bank, i] = closest_edge(neutral, indices[bank, i], weights[bank, i], edges)
                if len(affected):
                    table.attributes["weights"].data.foreach_set("vector", weights.ravel())
                    table.update()
    finally:
        for key, value in zip(controls, values):
            key.value = value
        sculpt.levels = level
        bpy.context.view_layer.update()


def apply(work):
    """Apply once after brow support and eyelid geometry have been fitted."""
    body = work.objects[BODY]
    if body.get(MARKER):
        return
    window = bpy.context.window
    previous_scene, frame = window.scene, work.frame_current
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    previous_lod = sculpt.levels
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    controls = [keys.key_blocks[name] for name in (STERN, "Blink.L", "Blink.R", SMILE)]
    values = [key.value for key in controls]
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        animation.action = None
        for key in controls:
            key.value = 0
        bpy.context.view_layer.update()
        neutral, faces = skin_surface(body, triangles=True)
        surface = brow_surface(neutral, faces)
        graph = bpy.context.evaluated_depsgraph_get()
        materials = [surface_mat(f"Groom | Portrait brow {i + 1}", pigment, .66, .16)
                     for i, pigment in enumerate(SHADES)]
        brows = {}
        for side in ARCH:
            obj = work.objects[f"Brows | {side} | Arch fibers"]
            brows[side] = (obj, comb(obj, side, surface, graph, materials))
            if LOD_ATTACHMENT in obj.modifiers:
                modifier = obj.modifiers[LOD_ATTACHMENT]
                for property_name in ("show_viewport", "show_render"):
                    modifier.driver_remove(property_name)
                obj.modifiers.remove(modifier)
        attach_motion(body, brows, neutral, faces, controls)
        attach_coarse(body, sculpt, brows, surface)
        reseat_coarse_roots(body, sculpt, [obj for obj, _ in brows.values()], controls)
        body[MARKER] = True
    finally:
        for key, value in zip(controls, values):
            key.value = value
        animation.action = action
        if slot:
            animation.action_slot = slot
        sculpt.levels = previous_lod
        work.frame_set(frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()

