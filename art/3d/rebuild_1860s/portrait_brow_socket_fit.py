"""Fair the bilateral transition from forehead through orbital rim to upper lid."""
from heapq import heapify, heappop, heappush

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from face_sculpt import positions
from facial_pose import STERN, SMILE, bind_roots, skin_surface
from portrait_brow_arch import DETAIL_BINDING, PROFILE, bind_material_roots
from portrait_brow_finish import NAMES
from portrait_brow_groom_fit import ENVELOPES, envelope
from portrait_groom_registration import write_offset
from portrait_lid_surface import lid_coordinates
from portrait_motion_review import positions as groom_positions
import portrait_brow_blink_shafts as shafts
import portrait_brow_lod_attachment as lod_attachment
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_oblique_orbit import carry_brows, chart, quintic, sample


MARKER = "1860s | Bilateral brow and orbital roof fit"


def blur(depth, sigma, axis):
    radius = int(np.ceil(3 * sigma))
    kernel = np.exp(-.5 * (np.arange(-radius, radius+1) / sigma)**2)
    kernel /= kernel.sum()
    padding = [(0, 0), (0, 0)]
    padding[axis] = (radius, radius)
    windows = np.lib.stride_tricks.sliding_window_view(
        np.pad(depth, padding, mode="edge"), len(kernel), axis=axis)
    return windows @ kernel


def roof_field(work, body, skin):
    stations = np.arange(-116, 117, 1)
    rows = np.arange(205, 278, 1)
    depth = np.zeros((len(rows), len(stations)))
    valid = np.zeros_like(depth)
    back = Vector((-1, 0, 0))
    for j, row in enumerate(rows):
        z = FRONT_Z + (361.5 - row) * PIXEL
        for i, station in enumerate(stations):
            hit = skin.ray_cast(Vector((.17, station * PIXEL, z)), back, .14)[0]
            if hit is not None:
                depth[j, i] = hit.x
                valid[j, i] = 1
    # Frontal rays inside the aperture see the posterior lid or the back
    # of the socket. Exclude these samples from both filter passes.
    points = skin_surface(body)
    mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    edges = np.empty((len(mesh.edges), 2), dtype="i")
    mesh.edges.foreach_get("vertices", edges.ravel())
    for side, sign in (("L", 1), ("R", -1)):
        eye = np.asarray(work.objects["Eye." + side].matrix_world.translation)
        level = body.modifiers["Portrait | Sculpt surface"].levels
        _, ring = lid_coordinates(points, edges, eye, sign, subdivision=level)
        _, lateral, height = chart(points[ring])
        for i, station in enumerate(stations):
            intersections = []
            for a, b in zip(range(len(ring)), np.roll(np.arange(len(ring)), -1)):
                if min(lateral[a], lateral[b]) <= station < max(lateral[a], lateral[b]):
                    t = (station - lateral[a]) / (lateral[b] - lateral[a])
                    intersections.append(height[a] + t * (height[b] - height[a]))
            if intersections:
                valid[rows >= min(intersections)-1, i] = 0
    depth *= valid
    # Fair the convex lip and the concave underside together. A wider
    # lateral footprint retains a continuous brow pad through the temple.
    coverage = blur(blur(valid, 10, 0), 6, 1)
    rounded = blur(blur(depth, 10, 0), 6, 1) / np.maximum(coverage, 1e-8)
    u = np.abs(stations)
    across = quintic(4, 25, u) * (1 - quintic(97, 116, u))
    vertical = quintic(205, 222, rows) * (1 - quintic(258, 277, rows))
    correction = .0028 * np.tanh((rounded - depth) / .0028)
    # A descending fleshy fold connects the outer third to the canthus.
    # Its broad upper slope supports the tapering hairs and its lower slope
    # returns to the existing lateral lid crease before the lid margin.
    center = 251 + .27 * (u - 74)
    bank = np.exp(-.5 * ((rows[:, None] - center[None, :]) / 8.5)**2)
    span = quintic(64, 89, u) * (1 - quintic(97, 116, u))
    correction += .0028 * bank * span[None, :]
    # The rear-oblique silhouette is tangent to the right outer crest.
    # Reduce the crest above the diagonal pad, without hollowing the pad.
    crest = np.exp(-.5 * ((stations + 80) / 18)**2)
    height = np.exp(-.5 * ((rows - 244) / 13)**2)

    correction *= valid * quintic(.75, .98, coverage) * across[None, :] * vertical[:, None]
    flank = quintic(45, 59, u) * (1 - quintic(101, 116, u))
    band = quintic(205, 217, rows) * (1 - quintic(266, 277, rows))
    silhouette = -.00265 * (height * band)[:, None] * (crest * flank)[None, :]
    return (stations, rows, correction), (stations, rows, silhouette)


def lid_margin(work, body, points, level):
    mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    edges = np.empty((len(mesh.edges), 2), dtype="i")
    mesh.edges.foreach_get("vertices", edges.ravel())
    weight = np.ones(len(points))
    lateral = np.ones(len(points))
    for side, sign in (("L", 1), ("R", -1)):
        eye = np.asarray(work.objects["Eye." + side].matrix_world.translation)
        distance, _ = lid_coordinates(points, edges, eye, sign, subdivision=level)
        # Leave the entire mobile upper lid intact. The roof rolls into
        # the stationary hood over a broad zone above the supratarsal fold.
        weight *= quintic(.005, .012, distance)
        lateral *= quintic(.003, .0075, distance)
    return weight, lateral


def smooth_right_fold(work, body, points, level):
    x, station, row = chart(points)
    outward = -station
    weight = (quintic(37, 54, outward) * (1 - quintic(72, 87, outward))
              * quintic(239, 247, row) * (1 - quintic(255, 266, row))
              * quintic(.062, .075, x))
    mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    edges = np.empty((len(mesh.edges), 2), dtype="i")
    mesh.edges.foreach_get("vertices", edges.ravel())
    center = np.asarray(work.objects["Eye.R"].matrix_world.translation)
    distance, _ = lid_coordinates(points, edges, center, -1, subdivision=level)
    weight *= quintic(.0018, .0048, distance)

    # The hood overhangs its crease. Diffuse along its actual mesh edges so
    # the two facing layers are never averaged across their air gap.
    neighbors = edges[(weight[edges] > 0).any(axis=1)]
    indices, remap = np.unique(neighbors, return_inverse=True)
    links = remap.reshape(-1, 2)
    source, target = np.concatenate((links, links[:, ::-1])).T
    degree = np.bincount(source, minlength=len(indices))
    surface = points[indices].copy()
    for _ in range((3, 10, 35)[level]):
        mean = np.column_stack([
            np.bincount(source, weights=surface[target, axis], minlength=len(indices))
            for axis in range(3)
        ]) / degree[:, None]
        surface += .45 * weight[indices, None] * (mean - surface)
    delta = np.zeros_like(points)
    delta[indices] = surface - points[indices]
    return delta


def register_crests(work, body, sculpt, tables, inverse):
    for level in range(sculpt.render_levels + 1):
        sculpt.levels = level
        bpy.context.view_layer.update()
        points, faces = skin_surface(body, triangles=True)
        x, station, row = chart(points)
        outward = np.abs(station)
        inner = (1 - quintic(40, 66, outward)) * quintic(12, 27, outward)
        outer = quintic(64, 78, outward) * (1 - quintic(98, 116, outward))
        lift = (2.8 + 1.5 * (station < 0)) * outer
        # The medial upper crest is high in both reference registrations.
        # Fade above its underside to keep the smooth bank in the low camera.
        lift -= 2.6 * inner * (1 - quintic(237, 251, row))
        lid, _ = lid_margin(work, body, points, level)
        dz = (PIXEL * lift * quintic(205, 224, row) * (1 - quintic(254, 270, row))
              * quintic(.052, .073, x) * lid)
        table = tables[len(points)]
        table.vertices.foreach_set("co", (positions(table) + dz[:, None] * inverse[:, 2]).astype("f").ravel())
        table.update()
    # Interpolate the actual offset at each fiber sample on the high-detail
    # surface. This also carries buried roots and the entire swept shaft.
    mask = (points[:, 0] > .045) & (points[:, 2] > .90) & (points[:, 2] < .97)
    skin_faces = faces[mask[faces].any(axis=1)]
    tree = BVHTree.FromPolygons(points, skin_faces, all_triangles=True)
    graph = bpy.context.evaluated_depsgraph_get()
    for name in NAMES:
        groom = work.objects[name]
        strands, _, _ = groom_positions(groom, graph)
        indices, weights = bind_roots(strands, tree, skin_faces, points)
        offsets = np.zeros_like(strands)
        offsets[:, 2] = (weights * dz[indices]).sum(axis=1)
        write_offset(groom, offsets)


def support_closed_hood(work, body, sculpt, original):
    """Let the compressed right upper fold roll into its original closed shape."""
    group = body.modifiers[PROFILE].node_group
    nodes, link = group.nodes, group.links.new
    destinations = {}
    lookup = {len(node.inputs["Object"].default_value.data.vertices): node for node in nodes
              if node.bl_idname == "GeometryNodeObjectInfo"}
    index = next(node for node in nodes if node.bl_idname == "GeometryNodeInputIndex")
    control = body.data.shape_keys.key_blocks["Blink.R"]
    value = nodes.new("ShaderNodeValue")
    value.label = "Right hood release during closure"
    driver = value.outputs[0].driver_add("default_value").driver
    variable = driver.variables.new()
    variable.name = "blink"
    target = variable.targets[0]
    target.id_type, target.id = "KEY", control.id_data
    target.data_path = control.path_from_id("value")
    driver.expression = "blink*blink*(3-2*blink)"

    for level in range(sculpt.render_levels + 1):
        sculpt.levels = level
        bpy.context.view_layer.update()
        points = skin_surface(body)
        x, station, row = chart(points)
        outward = -station
        # The two colliding banks have rest stations 57..80 and rows
        # 244..251. Restore their pre-fit material offsets as Blink.R closes.
        mask = (quintic(37, 51, outward) * (1 - quintic(85, 101, outward))
                * quintic(228, 240, row) * (1 - quintic(254, 266, row))
                * quintic(.052, .073, x))
        source = lookup[len(points)]
        table = source.inputs["Object"].default_value.data
        relief = mask[:, None] * (original[len(points)] - positions(table))
        attribute = table.attributes.new("Right hood release", "FLOAT_VECTOR", "POINT")
        attribute.data.foreach_set("vector", relief.astype("f").ravel())
        table.update()

        profile = next(edge.to_node for edge in source.outputs["Geometry"].links
                       if edge.to_node.bl_idname == "GeometryNodeSampleIndex")
        move = next(edge.to_node for edge in profile.outputs["Value"].links
                    if edge.to_node.bl_idname == "GeometryNodeSetPosition")
        named = nodes.new("GeometryNodeInputNamedAttribute")
        named.data_type = "FLOAT_VECTOR"
        named.inputs["Name"].default_value = attribute.name
        sample = nodes.new("GeometryNodeSampleIndex")
        sample.data_type, sample.domain = "FLOAT_VECTOR", "POINT"
        link(source.outputs["Geometry"], sample.inputs["Geometry"])
        link(named.outputs["Attribute"], sample.inputs["Value"])
        link(index.outputs[0], sample.inputs["Index"])
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        link(sample.outputs["Value"], scale.inputs[0])
        link(value.outputs[0], scale.inputs["Scale"])
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        link(profile.outputs["Value"], add.inputs[0])
        link(scale.outputs[0], add.inputs[1])
        link(add.outputs[0], move.inputs["Offset"])


        destinations[len(points)] = (source, move)
    return destinations


def brow_footprint(points, faces, edges, side, sign, rim_distance):
    x, station, row = chart(points)
    local = ((x > .046) & (sign * station > 5) & (sign * station < 128)
             & (row > 200) & (row < 280))
    triangles = faces[local[faces].any(axis=1)]
    tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    seeds = set()
    inner, outer = ENVELOPES[side][0][0], ENVELOPES[side][-1][0]
    back = Vector((-1, 0, 0))
    for u in np.arange(inner - 1, outer + 1, .7):
        upper, lower = envelope(side, u)
        for v in np.arange(upper - 1, lower + 1.5, .7):
            origin = Vector((.17, sign * u * PIXEL, FRONT_Z + (361.5 - v) * PIXEL))
            hit, _, face, _ = tree.ray_cast(origin, back, .13)
            if hit is not None:
                seeds.update(triangles[face])

    # Distances follow connected skin. A nearby but opposing eyelid surface
    # therefore never becomes part of the brow simply by sharing a ray.
    neighbors = {}
    local_edges = edges[local[edges].all(axis=1)]
    lengths = np.linalg.norm(points[local_edges[:, 0]] - points[local_edges[:, 1]], axis=1)
    for (a, b), length in zip(local_edges, lengths):
        neighbors.setdefault(a, []).append((b, length))
        neighbors.setdefault(b, []).append((a, length))
    distance = np.full(len(points), np.inf)
    frontier = [(0., vertex) for vertex in seeds]
    heapify(frontier)
    distance[list(seeds)] = 0
    while frontier:
        value, vertex = heappop(frontier)
        if value > distance[vertex]:
            continue
        for neighbor, length in neighbors.get(vertex, ()):
            candidate = value + length
            if candidate < .011 and candidate < distance[neighbor]:
                distance[neighbor] = candidate
                heappush(frontier, (candidate, neighbor))
    return (1 - quintic(.0012, .008, distance)) * quintic(.00125, .0028, rim_distance)


def measured_brow_motion(work, body, sculpt):
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    controls = [keys.key_blocks[n] for n in (STERN, "Blink.L", "Blink.R", SMILE)]
    initial = [key.value for key in controls]
    fields = {}
    try:
        animation.action = None
        for key in controls:
            key.value = 0
        for level in range(sculpt.render_levels + 1):
            sculpt.levels = level
            bpy.context.view_layer.update()
            neutral, faces = skin_surface(body, triangles=True)
            mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            edges = np.empty((len(mesh.edges), 2), dtype="i")
            mesh.edges.foreach_get("vertices", edges.ravel())
            full = np.zeros((len(neutral), 3), dtype="f")
            halfway = np.zeros_like(full)
            for column, (side, sign, control, amount) in enumerate((
                    ("L", 1, controls[1], .56), ("R", -1, controls[2], .76))):
                eye = np.asarray(work.objects["Eye." + side].matrix_world.translation)
                rim_distance, _ = lid_coordinates(neutral, edges, eye, sign, subdivision=level)
                weight = amount * brow_footprint(neutral, faces, edges, side, sign, rim_distance)
                heights = []
                for value in (.5, 1.):
                    control.value = value
                    bpy.context.view_layer.update()
                    heights.append(weight * (neutral[:, 2] - skin_surface(body)[:, 2]))
                full[:, column] = heights[1]
                halfway[:, column] = heights[0] - .5 * heights[1]
                control.value = 0
                bpy.context.view_layer.update()
            fields[len(neutral)] = full, halfway
    finally:
        for control, value in zip(controls, initial):
            control.value = value
        animation.action = action
        if slot:
            animation.action_slot = slot
        bpy.context.view_layer.update()
    return fields


def support_brow_motion(work, body, sculpt, destinations):
    fields = measured_brow_motion(work, body, sculpt)
    group = body.modifiers[PROFILE].node_group
    nodes, link = group.nodes, group.links.new
    index = next(node for node in nodes if node.bl_idname == "GeometryNodeInputIndex")
    # Each vector stores the left and right correction separately. The second
    # bank matches the actual half-closed state while leaving both endpoints intact.
    coefficients = []
    for expression in ("blink", "4*blink*(1-blink)"):
        factor = nodes.new("ShaderNodeCombineXYZ")
        for axis, side in enumerate(("L", "R")):
            key = body.data.shape_keys.key_blocks["Blink." + side]
            driver = factor.inputs[axis].driver_add("default_value").driver
            variable = driver.variables.new()
            variable.name = "blink"
            target = variable.targets[0]
            target.id_type, target.id = "KEY", key.id_data
            target.data_path = key.path_from_id("value")
            driver.expression = expression
        coefficients.append(factor.outputs[0])
    up = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])[:, 2]
    for count, (source, move) in destinations.items():
        table = source.inputs["Object"].default_value.data
        heights = nodes.new("ShaderNodeMath")
        heights.operation = "ADD"
        for phase, (label, values) in enumerate(zip(("Closed brow support", "Half brow support"), fields[count])):
            attr = table.attributes.new(label, "FLOAT_VECTOR", "POINT")
            attr.data.foreach_set("vector", values.ravel())
            named = nodes.new("GeometryNodeInputNamedAttribute")
            named.data_type = "FLOAT_VECTOR"
            named.inputs["Name"].default_value = label
            sampler = nodes.new("GeometryNodeSampleIndex")
            sampler.data_type, sampler.domain = "FLOAT_VECTOR", "POINT"
            link(source.outputs["Geometry"], sampler.inputs["Geometry"])
            link(index.outputs[0], sampler.inputs["Index"])
            link(named.outputs["Attribute"], sampler.inputs["Value"])
            dot = nodes.new("ShaderNodeVectorMath")
            dot.operation = "DOT_PRODUCT"
            link(sampler.outputs["Value"], dot.inputs[0])
            link(coefficients[phase], dot.inputs[1])
            link(dot.outputs["Value"], heights.inputs[phase])
        table.update()
        direction = nodes.new("ShaderNodeVectorMath")
        direction.operation = "SCALE"
        direction.inputs[0].default_value = up
        link(heights.outputs[0], direction.inputs["Scale"])
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        link(move.inputs["Offset"].links[0].from_socket, add.inputs[0])
        link(direction.outputs[0], add.inputs[1])
        link(add.outputs[0], move.inputs["Offset"])


def seat_roots(work, skin):
    graph = bpy.context.evaluated_depsgraph_get()
    for name in NAMES:
        groom = work.objects[name]
        points, starts, ends = groom_positions(groom, graph)
        offset = np.zeros_like(points)
        for start, end in zip(starts, ends):
            root = Vector(points[start])
            hit, normal, _, distance = skin.find_nearest(root)
            if (root-hit).dot(normal) <= 0:
                continue
            weight = 1 - quintic(0, .35, np.linspace(0, 1, end-start+1))
            offset[start:end+1] = -weight[:, None] * (distance + .000008) * np.asarray(normal)
        write_offset(groom, offset)


def rebind(work):
    """Refresh expression roots, the derived blink shafts and coarse follicle tables."""
    body = work.objects["Alexander II | Body"]
    for name in NAMES:
        groom = work.objects[name]
        key = groom.data.shape_keys.key_blocks.get(shafts.KEY)
        if key is not None:
            key.driver_remove("value")
            groom.shape_key_remove(key)
        attachment = groom.modifiers.get("Portrait | Coarse follicle attachment")
        if attachment is not None:
            attachment.driver_remove("show_viewport")
            attachment.driver_remove("show_render")
            groom.modifiers.remove(attachment)
    if DETAIL_BINDING in body:
        del body[DETAIL_BINDING]
    bind_material_roots(work, final_detail=True)
    shafts.apply(work)
    lod_attachment.apply(work)


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    window = bpy.context.window
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    previous_scene, frame, level = window.scene, work.frame_current, sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        before = brow_surface(*skin_surface(body, triangles=True))
        field, outer_crest = roof_field(work, body, before)
        group = body.modifiers[PROFILE].node_group
        tables = {len(table.data.vertices): table.data for node in group.nodes
                  if node.bl_idname == "GeometryNodeObjectInfo"
                  for table in (node.inputs["Object"].default_value,)}
        original = {count: positions(table) for count, table in tables.items()}
        inverse = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])
        anterior = inverse[:, 0]
        for lod in range(sculpt.render_levels + 1):
            sculpt.levels = lod
            bpy.context.view_layer.update()
            points = skin_surface(body)
            x, station, row = chart(points)
            weight, lateral = lid_margin(work, body, points, lod)
            delta = sample(field, station, row) * weight + sample(outer_crest, station, row) * lateral
            delta *= quintic(.055, .074, x)
            table = tables[len(points)]
            table.vertices.foreach_set("co", (positions(table) + delta[:, None] * anterior).astype("f").ravel())
            table.update()
            bpy.context.view_layer.update()
            fold = smooth_right_fold(work, body, skin_surface(body), lod)
            table.vertices.foreach_set("co", (positions(table) + fold @ inverse.T).astype("f").ravel())
            table.update()
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        after = brow_surface(*skin_surface(body, triangles=True))
        carry_brows(work, before, after)
        register_crests(work, body, sculpt, tables, inverse)
        bpy.context.view_layer.update()
        seat_roots(work, brow_surface(*skin_surface(body, triangles=True)))
        destinations = support_closed_hood(work, body, sculpt, original)
        support_brow_motion(work, body, sculpt, destinations)
        rebind(work)
        body[MARKER] = True
    finally:
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()
