"""Refit the finished eyebrow fibers to the front head plate and brow skin."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import portrait_brow_lod_attachment
from facial_pose import SMILE, STERN, bind_roots, connect, root_motion, skin_surface, smoothstep, triangle_frames
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_motion_review import positions
from scalp_groom import surface_mat


MARKER = "1860s | Registered brow fiber sweep"
BODY = "Alexander II | Body"
LOD_ATTACHMENT = "Portrait | Coarse follicle attachment"

# Distance from the sagittal plane, upper edge, lower edge, in pixels of
# the registered 512 x 724 front head plate. The medial entries are rounded
# to allow a sparse fringe along the glabella.
ENVELOPES = {
    "L": ((20, 253, 254), (25, 246, 258), (34, 242, 257),
          (48, 241, 254), (61, 240, 252), (77, 240, 250),
          (90, 244, 251), (98, 249, 253), (104, 254, 254.8)),
    "R": ((19, 252, 253), (25, 247, 259), (35, 243, 257),
          (47, 243, 254), (60, 242, 251), (73, 241, 249.5),
          (85, 244, 251), (96, 250, 254), (102, 256.5, 257.3)),
}
PIGMENTS = (
    (.078, .043, .025), (.107, .063, .040), (.137, .085, .054),
    (.168, .109, .073), (.206, .142, .098), (.247, .175, .123),
    (.285, .208, .151),
)


def envelope(side, u):
    stations, *edges = np.array(ENVELOPES[side]).T
    # Round off the corners of the measured polyline within one plate pixel.
    return [(.25 * np.interp(u - 1, stations, edge) + .5 * np.interp(u, stations, edge)
             + .25 * np.interp(u + 1, stations, edge)) for edge in edges]


def rank_roots(lateral, heights):
    rank = np.empty(len(lateral))
    for i, u in enumerate(lateral):
        nearby = heights[np.abs(lateral - u) < 3.5]
        rank[i] = (np.count_nonzero(nearby < heights[i]) + .5) / len(nearby)
    return rank


def surface_depth(tree, points):
    ray = Vector((-1, 0, 0))
    depths = np.empty(len(points))
    for i, (_, y, z) in enumerate(points):
        hit, *_ = tree.ray_cast(Vector((.17, y, z)), ray, .125)
        if hit is None:
            raise ValueError(f"Missing brow surface at ({y:.5f}, {z:.5f})")
        depths[i] = hit.x
    return depths


def refit(obj, side, tree, graph, materials):
    points, starts, ends = positions(obj, graph)
    counts = ends - starts + 1
    owners = np.repeat(np.arange(len(starts)), counts)
    along = (np.arange(len(points)) - starts[owners]) / (counts[owners] - 1)
    sign = 1 if side == "L" else -1
    old_u = sign * points[starts, 1] / PIXEL
    old_row = 361.5 - (points[starts, 2] - FRONT_Z) / PIXEL
    rank = rank_roots(old_u, old_row)
    stations, _, _ = np.array(ENVELOPES[side]).T
    inner, outer = stations[0], stations[-1]
    # Keep the inner half full. The last few pixels are reached only by
    # the exposed ends, which thins the tail towards the temple.
    station = (old_u - old_u.min()) / (old_u.max() - old_u.min())
    root_u = inner + 1.2 + (outer - inner - 6.4) * station**1.07

    rng = np.random.default_rng(3162 if side == "L" else 3602)
    variation = rng.uniform(-1, 1, (4, len(starts)))
    medial = 1 - smoothstep(inner + 1, inner + 34, root_u)
    tail = smoothstep(outer - 56, outer - 5, root_u)
    extent = (8 + 4.5 * variation[0]) * (1 - .22 * medial) * (1 - .35 * tail)
    # A few fine medial hairs turn towards the bridge. The rest gradually
    # approach the direction of their neighbours across the whole inner bank.
    extent *= 1 - medial * (.67 + .49 * variation[1])
    extent = np.clip(extent, inner - root_u - .45 * variation[1],
                     outer - root_u + .65 * variation[1])
    u = root_u[owners] + extent[owners] * along ** (1 + .55 * medial[owners])

    # The lower roots feed upwards; the upper roots lie down towards the
    # centre. Their small directional variations leave a soft, broken edge.
    elevation = .30 * medial + .12 * rank - .075 + .20 * variation[1]
    spread = .055 + .91 * rank[owners] - elevation[owners] * along
    spread += .088 * variation[2, owners] * np.sin(along * np.pi)
    spread = np.clip(spread, -.025, 1.035)
    top, bottom = envelope(side, u)
    row = top + (bottom - top) * spread
    row -= (1.15 + .85 * variation[0, owners]) * medial[owners] * along
    new = points.copy()
    new[:, 1] = sign * u * PIXEL
    new[:, 2] = FRONT_Z + (361.5 - row) * PIXEL

    edge = smoothstep(.43, .97, np.abs(2 * rank - 1))
    thickness = (1.01 + .29 * variation[3]) * (1 - .68 * tail) * (1 - .67 * edge)
    thickness *= .38 + .62 * smoothstep(inner + 1, inner + 10, root_u)
    thickness *= 1 - .14 * medial
    # Start below the skin, clear it through the middle and finish very close
    # to the support so the oblique views retain a single natural silhouette.
    lift = (.115 + .043 * variation[2]) * (1 - .43 * tail)
    bed = .145 + medial * (.065 + .065 * variation[2])
    clearance = (lift[owners] * np.sin(.93 * np.pi * along)
                 - bed[owners] * (1 - along)**4 + .016 * along)
    new[:, 0] = surface_depth(tree, new) + .001 * clearance

    obj.data.materials.clear()
    for material in materials:
        obj.data.materials.append(material)
    for index, spline in enumerate(obj.data.splines):
        # The previous fades were tied to the old edge. Recompute the taper
        # on the new arch and retain small diameter and pigment differences.
        for point, t in zip(spline.points, along[starts[index]:ends[index] + 1]):
            point.radius = thickness[index] * (.035 + .965 * (1 - smoothstep(.25, 1, t)))
        pigment = .23 + .20 * variation[0, index] + .18 * edge[index] + .51 * tail[index]
        pigment += (.16 + .14 * edge[index]) * medial[index]
        spline.material_index = int(np.clip(pigment * len(materials), 0, len(materials) - 1))
    return new


def attach_motion(body, brows, neutral, faces, controls):
    """Track a skin triangle for each station through the facial controls."""
    tree = BVHTree.FromPolygons(neutral, faces, all_triangles=True)
    body_keys = body.data.shape_keys
    bindings = {}
    inverses = {}
    matrices = {}
    starts = {}
    for side, (brow, points) in brows.items():
        keys = brow.data.shape_keys
        # All existing keys belonged to the old follicle layout, including
        # the corrective blink release for its medial bank.
        for key in reversed(list(keys.key_blocks)[1:]):
            key.driver_remove("value")
            brow.shape_key_remove(key)
        bindings[side] = bind_roots(points, tree, faces, neutral)
        matrices[side] = np.asarray(brow.matrix_world)
        inverses[side] = np.linalg.inv(matrices[side][:3, :3]).T
        starts[side] = np.cumsum([0] + [len(strand.points) for strand in brow.data.splines])[:-1]

    # The crease changes fastest in the middle half of the motion.
    # Sample that interval more closely to limit interpolation error.
    grid = (0, .25, .375, .5, .625, .75, 1)
    poses = [(s, b, 0) for s in grid for b in grid if s or b]
    poses.append((0, 0, 1))
    offsets = []
    shallow = {side: np.zeros(len(starts[side]), dtype=bool) for side in brows}
    for stern, blink, smile in poses:
        for control, value in zip(controls, (stern, blink, blink, smile)):
            control.value = value
        bpy.context.view_layer.update()
        posed = skin_surface(body)
        skin_delta = posed - neutral
        contact = brow_surface(posed, faces)
        delta = {side: root_motion(bindings[side], skin_delta) for side in brows}
        offsets.append(delta)
        for side, (_, points) in brows.items():
            for index, station in enumerate(starts[side]):
                root = Vector(points[station] + delta[side][station])
                hit, normal, *_ = contact.find_nearest(root)
                shallow[side][index] |= (root - hit).dot(normal) > 0

    base = {}
    for side, (brow, points) in brows.items():
        # A small set of follicles crosses the fold as its tangent turns in
        # a wink. Put them on their material triangle so the old offset into
        # the skin cannot rotate outside it. Both endpoints and in-betweens
        # can then follow the same attachment, without a sudden correction.
        stations = starts[side][shallow[side]]
        ids, weights = (value[stations] for value in bindings[side])
        target = np.einsum("ni,nij->nj", weights, neutral[ids])
        target -= .000002 * triangle_frames(neutral, ids)[:, 2]
        points[stations + 1] += .24 * (target - points[stations])
        points[stations] = target
        base[side] = (points - matrices[side][:3, 3]) @ inverses[side]
        basis = brow.data.shape_keys.reference_key
        basis.data.foreach_set("co", base[side].astype("f").ravel())

    for (stern, blink, smile), delta in zip(poses, offsets):
        for side, (brow, _) in brows.items():
            label = SMILE if smile else f"Arch | {stern:g} stern {blink:g} blink"
            key = brow.shape_key_add(name=label, from_mix=False)
            key.data.foreach_set("co", (base[side] + delta[side] @ inverses[side]).astype("f").ravel())
            connect(key, body_keys, SMILE if smile else "Blink." + side)
            if not smile:
                driver = key.driver_add("value").driver
                variable = driver.variables.new()
                variable.name = "stern"
                variable.targets[0].id_type = "KEY"
                variable.targets[0].id = body_keys
                variable.targets[0].data_path = controls[0].path_from_id("value")
                driver.type = "SCRIPTED"
                driver.expression = pose_weight("stern", grid, stern) + "*" + pose_weight("pose", grid, blink)
    for control in controls:
        control.value = 0
    bpy.context.view_layer.update()


def pose_weight(control, grid, sample):
    index = grid.index(sample)
    left = grid[index - 1] if index else sample - (grid[1] - sample)
    right = grid[index + 1] if index < len(grid) - 1 else sample + (sample - grid[index - 1])
    return f"max(0,min(({control}-{left:g})/{sample-left:g},({right:g}-{control})/{right-sample:g}))"


def attach_coarse(body, sculpt, brows, detailed):
    """Keep the same station-level support on the editable multires meshes."""
    coarse = [portrait_brow_lod_attachment.surface(body, sculpt, level) for level in (1, 0)]
    for brow, points in brows.values():
        if brow.data.bevel_resolution or any(strand.type != "POLY" for strand in brow.data.splines):
            raise ValueError(f"Unsupported bevel topology on {brow.name}")
        count = len(points)
        table = portrait_brow_lod_attachment.make_table(
            brow, points, np.arange(count), np.ones(count, dtype=int), detailed, coarse)
        lengths = np.array([len(strand.points) for strand in brow.data.splines])
        starts = np.cumsum(lengths) - lengths
        # The coarse crease can rotate farther than the detailed one. Keep
        # its follicle on the table's triangle, and retain every shaft offset.
        residual = table.data.attributes["residual"].data
        values = np.empty((2, count, 3), dtype="f")
        residual.foreach_get("vector", values.ravel())
        values[:, starts] = 0
        residual.foreach_set("vector", values.ravel())
        modifier = portrait_brow_lod_attachment.attachment(
            brow, body, table, count, len(coarse[1][0]))
        for output, source in (("show_viewport", "levels"), ("show_render", "render_levels")):
            driver = modifier.driver_add(output).driver
            variable = driver.variables.new()
            variable.name = "level"
            variable.targets[0].id = body
            variable.targets[0].data_path = sculpt.path_from_id(source)
            driver.expression = "level < 2"


def apply(work):
    """Fit the groom on the final skin, then bind its relocated follicles."""
    body = work.objects[BODY]
    if body.get(MARKER):
        return
    window = bpy.context.window
    scene, frame = window.scene, work.frame_current
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    lod = sculpt.levels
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
        tree = brow_surface(neutral, faces)
        graph = bpy.context.evaluated_depsgraph_get()
        brows = {}
        materials = [surface_mat(f"Groom | Brow shade {i + 1}", pigment, .63, .18)
                     for i, pigment in enumerate(PIGMENTS)]
        for side in ENVELOPES:
            obj = work.objects[f"Brows | {side} | Arch fibers"]
            brows[side] = (obj, refit(obj, side, tree, graph, materials))
            if LOD_ATTACHMENT in obj.modifiers:
                modifier = obj.modifiers[LOD_ATTACHMENT]
                for setting in ("show_viewport", "show_render"):
                    modifier.driver_remove(setting)
                obj.modifiers.remove(modifier)
        attach_motion(body, brows, neutral, faces, controls)
        attach_coarse(body, sculpt, brows, tree)
        body[MARKER] = True
    finally:
        for key, value in zip(controls, values):
            key.value = value
        animation.action = action
        if slot:
            animation.action_slot = slot
        sculpt.levels = lod
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()
