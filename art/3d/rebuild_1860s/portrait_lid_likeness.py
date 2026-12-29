"""Register the mobile plates and lower eyelid pads to the accepted head drawings."""
from heapq import heappop, heappush
from collections import defaultdict, deque

import bpy
import numpy as np

from facial_pose import skin_surface
from portrait_brow_arch import PROFILE
from portrait_brow_groom_fit import envelope
from portrait_eye_registration import PIXEL, brow_surface
from portrait_brow_socket_fit import blur
from portrait_lid_surface import lid_coordinates
from portrait_oblique_orbit import chart, quintic, read_depth, sample

MARKER = "1860s | Registered lid plates"


def lid_field(points, side):
    x, signed, row = chart(points)
    sign = 1 if side == "L" else -1
    u = signed * sign
    stations = (23, 33, 40, 47, 54, 60, 67, 74, 81, 90, 100)
    # Measured wet margins and furrows on the registered neutral skin.
    upper = np.interp(u, stations, (269,269,266,262,259.2,258.4,260,264,269,270,270))
    lower = np.interp(u, stations, (271,271,273,274,275.1,275.7,275.2,274,272,271,271))
    crease = np.interp(u, stations, (265,264,261.3,257.2,255.1,254.7,255.7,257.4,259.5,264,269))
    bag = np.interp(u, stations, (279,282.3,283.1,284.5,285.2,285.4,284.1,281.6,277.8,275,275))
    across = quintic(24, 39, u) * (1 - quintic(77, 95, u))
    front = quintic(.047, .065, x)
    # The frontal and three-quarter traces agree on a higher medial crease,
    # but the right lateral fold descends further toward the outer canthus.
    rise = np.interp(u, stations, (0,4.7,5.1,3.8,2.4,1.3,0,-1.7,-3.3,-1,0)
                     if side == "R" else (0,4.7,5.2,4,3.2,2.5,2.4,2.1,1.15,.35,0))
    def band(line, width):
        return np.exp(-.5*((row-line)/width)**2)
    # A finite material band around the wet edge follows the eye tangentially.
    # Wider dry-side pads give the lower lid a convex cross-section in 3/4.
    upper_roll = (1.05 if side == "R" else .62) * np.exp(-.5*((u-55)/12)**2)
    lower_roll = .55 * np.exp(-.5*((u-56)/15)**2)
    dz = (0.49 * rise * band(crease, 4.4) * quintic(-.5, 3.8, upper-row) - upper_roll*band(upper, 2.4)
          - lower_roll*band(lower, 2.7))
    pad_lift = np.interp(u, stations, (0,3.8,2.4,1.3,.15,-.25,-.65,-.75,-.3,0,0))
    dz += pad_lift * band(bag,5.1) * quintic(1,5,row-lower)
    dx = (1.00*band(upper-1.6,2.3) - .32*band(crease,3.2)
          + 1.10*band(lower+3.3,4.0) + 3.40*band(bag+4,7.5))
    # Keep brow follicles stationary, and keep the orbital back wall out of
    # the material support. Eye opening is a hole in the anterior surface.
    _, bottom = envelope(side, u)
    visible = quintic(bottom+.5, bottom+4, row)
    strength = across*front*visible
    delta = np.zeros_like(points)
    delta[:,0] = dx * PIXEL * strength
    delta[:,2] = dz * PIXEL * strength
    return delta


def support(points, edges, seeds, reach):
    """Follow the material surface to taper a correction around a coarse patch."""
    centre = points[seeds].mean(axis=0)
    local = edges[(np.linalg.norm(points[edges]-centre, axis=2) < 2*reach+.004).all(axis=1)]
    graph = {}
    for (a, b), length in zip(local, np.linalg.norm(points[local[:,0]]-points[local[:,1]], axis=1)):
        graph.setdefault(a, []).append((b, length))
        graph.setdefault(b, []).append((a, length))
    distance = np.full(len(points), 1.)
    queue = []
    for seed in seeds:
        distance[seed] = 0
        heappush(queue, (0, seed))
    while queue:
        travelled, vertex = heappop(queue)
        if travelled > distance[vertex]:
            continue
        for neighbor, length in graph.get(vertex, ()):
            path = travelled + length
            if path < min(reach, distance[neighbor]):
                distance[neighbor] = path
                heappush(queue, (path, neighbor))
    t = np.clip(distance/reach, 0, 1)
    return 1-t*t*(3-2*t)


def closed_fold(posed, edges, protected, field, level):
    """Relax the two banks of the compressed right fold above the contact strip."""
    x, u, row = chart(posed)
    w = (quintic(247,254,row)*(1-quintic(264,268,row))*quintic(30,41,-u)
         *(1-quintic(78,89,-u))*protected*quintic(.059,.073,x))
    active = edges[(w[edges] > 0).any(axis=1)]
    ids, local = np.unique(active, return_inverse=True)
    links = local.reshape(-1, 2)
    a, b = np.concatenate((links,links[:,::-1])).T
    degree = np.bincount(a, minlength=len(ids))
    smoothed = posed[ids].copy()
    # Diffuse on the material manifold. A front ray only sees the foremost layer
    # where the centre of the hood folds back above the closed tarsal plate.
    for _ in range((5,18,70)[level]):
        mean = np.column_stack([np.bincount(a, weights=smoothed[b,k], minlength=len(ids))
                                for k in range(3)]) / degree[:,None]
        smoothed += .48*w[ids,None]*(mean-smoothed)
    delta = np.zeros_like(posed)
    delta[:,0] = .72*sample(field,u,row)*w
    delta[ids] += .82*(smoothed-posed[ids])
    return delta


def add_field(group, source, move, field, label, key=None, expression=None, driver_name="blink"):
    nodes, link = group.nodes, group.links.new
    table = source.inputs["Object"].default_value.data
    attr = table.attributes.new(label, "FLOAT_VECTOR", "POINT")
    attr.data.foreach_set("vector",field.astype("f").ravel())
    table.update()
    named = nodes.new("GeometryNodeInputNamedAttribute")
    named.data_type = "FLOAT_VECTOR"
    named.inputs["Name"].default_value = attr.name
    sample_node = nodes.new("GeometryNodeSampleIndex")
    sample_node.data_type, sample_node.domain = "FLOAT_VECTOR", "POINT"
    index = next(n for n in nodes if n.bl_idname == "GeometryNodeInputIndex")
    link(source.outputs["Geometry"], sample_node.inputs["Geometry"])
    link(index.outputs[0], sample_node.inputs["Index"])
    link(named.outputs["Attribute"], sample_node.inputs["Value"])
    output = sample_node.outputs["Value"]
    if key is not None:
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        link(output, scale.inputs[0])
        driver = scale.inputs["Scale"].driver_add("default_value").driver
        variable = driver.variables.new()
        variable.name = driver_name
        target = variable.targets[0]
        target.id_type, target.id = "KEY", key.id_data
        target.data_path = key.path_from_id("value")
        driver.expression = expression
        output = scale.outputs[0]
    add = nodes.new("ShaderNodeVectorMath")
    add.operation = "ADD"
    link(move.inputs["Offset"].links[0].from_socket, add.inputs[0])
    link(output, add.inputs[1])
    link(add.outputs[0], move.inputs["Offset"])


def descendants(cage, edges, points, high_edges):
    """Match L1 and L2 skin by graph distance to the same original cage corners."""
    local = ((cage[:,0] > .044) & (abs(cage[:,1]) < .038)
             & (cage[:,2] > .903) & (cage[:,2] < .947))
    anchors = np.flatnonzero(local)

    def signatures(edge_list, subdivision_step):
        neighbors = defaultdict(list)
        for a, b in edge_list:
            neighbors[a].append(b)
            neighbors[b].append(a)
        result = defaultdict(list)
        for anchor in anchors:
            distance = {anchor: 0}
            queue = deque([anchor])
            while queue:
                vertex = queue.popleft()
                hops = distance[vertex]
                if hops % subdivision_step == 0:
                    result[vertex].append((anchor, hops // subdivision_step))
                if hops == 3*subdivision_step:
                    continue
                for other in neighbors[vertex]:
                    if other not in distance:
                        distance[other] = hops+1
                        queue.append(other)
        return result

    detail_by_path = {}
    for vertex, path in signatures(high_edges, 2).items():
        key = tuple(path)
        detail_by_path[key] = -1 if key in detail_by_path else vertex
    result = np.full(len(points), -1, dtype=int)
    for vertex, path in signatures(edges, 1).items():
        result[vertex] = detail_by_path.get(tuple(path), -1)
    return result

def coarse_closure(rest, closed, side, distance, level, high_delta):
    """Compress the wet upper/lower banks onto a common inclined contact strip."""
    sign = 1 if side == "L" else -1
    u = sign*rest[:,1]
    # Signed depth across the wet lip gives the touching plates a shallow
    # pitch. This blocks tangential views without passing one bank through
    # the other. The affine cross section survives the sparse L0 triangulation.
    target = rest.copy()
    target[:,0] += .0013 if level == 0 else .0009
    target[:,2] = .9226 + .22*(rest[:,0]-.0825+.50*(u-.020)) + .055*(rest[:,2]-.924)
    _, bottom = envelope(side, u/PIXEL)
    row = 361.5-(rest[:,2]-.891672969)/PIXEL
    weight = (quintic(.046,.060,rest[:,0])*quintic(.005,.010,u)*(1-quintic(.034,.042,u))
              *(1-quintic(.005,.011,abs(rest[:,2]-.924)))*quintic(bottom+.5,bottom+4,row))
    weight *= 1-quintic(.0011,.004,distance)
    dry = (quintic(.001,.002,distance)*(1-quintic(.004,.008,distance))
           *quintic(bottom+.5,bottom+4,row)*(1-quintic(.0025,.006,abs(distance))))
    gain = 1 if level == 0 else .5
    return (target-closed)*weight[:,None] + gain*high_delta*(dry*(1-weight))[:,None]


def apply(work):
    """Fit the independent lid plates after the orbital and eyebrow registration."""
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    previous_scene = bpy.context.window.scene
    previous_frame, previous_level = work.frame_current, sculpt.levels
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    group = body.modifiers[PROFILE].node_group
    lookup = {len(n.inputs["Object"].default_value.data.vertices): n for n in group.nodes
              if n.bl_idname == "GeometryNodeObjectInfo"}
    moves = {}
    for node in group.nodes:
        if node.bl_idname == "GeometryNodeSetPosition":
            count_test = node.inputs["Selection"].links[0].from_node
            count = next(pin.default_value for pin in count_test.inputs if pin.enabled and pin.name == "B")
            moves[count] = node
    inverse = np.linalg.inv(np.asarray(body.matrix_world)[:3,:3])
    right = keys.key_blocks["Blink.R"]
    left = keys.key_blocks["Blink.L"]
    previous_blink, previous_left = right.value, left.value
    try:
        bpy.context.window.scene = work
        work.frame_set(1)
        animation.action = None
        right.value = 0
        for level in range(sculpt.render_levels+1):
            sculpt.levels = level
            bpy.context.view_layer.update()
            rest = skin_surface(body)
            for side in ("R","L"):
                add_field(group, lookup[len(rest)], moves[len(rest)], lid_field(rest, side) @ inverse.T,
                          "Open lid silhouette "+side, keys.key_blocks["Blink."+side], "(1-blink)*(1-blink)")

        right.value = 1
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        surface = brow_surface(*skin_surface(body,triangles=True))
        stations, rows = np.arange(-94,-24,.5), np.arange(246,272,.5)
        depth = read_depth(surface,stations,rows)
        filtered = blur(blur(depth,7,0),2.5,1)
        field = (stations, rows, np.clip(filtered-depth,-.0022,.0027))
        for level in range(sculpt.render_levels+1):
            sculpt.levels = level
            right.value = 0
            bpy.context.view_layer.update()
            rest = skin_surface(body)
            source, move = lookup[len(rest)], moves[len(rest)]
            mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            edges = np.empty((len(mesh.edges),2), dtype="i")
            mesh.edges.foreach_get("vertices",edges.ravel())
            centre = np.asarray(work.objects["Eye.R"].matrix_world.translation)
            distance, _ = lid_coordinates(rest,edges,centre,-1,subdivision=level)
            _, u, row = chart(rest)
            _, bottom = envelope("R",-u)
            protected = quintic(.00115,.0028,distance)*quintic(bottom+.5,bottom+3.5,row)
            right.value = 1
            bpy.context.view_layer.update()
            relief = closed_fold(skin_surface(body),edges,protected,field,level)
            add_field(group, source, move, relief @ inverse.T, "Relaxed right closed fold", right, "blink**3")
            # The coarse medial hood is represented by two large opposing quads.
            # The next subdivision also needs a little more upper-plate travel at
            # its outer canthus to cover the last oblique sightline in a full wink.
            if level == 0:
                pad = support(rest,edges,[2265,2264],.0032) + support(rest,edges,[7398,7397],.0032)
                add_field(group, source, move, .00085*pad[:,None]*inverse[:,0], "Coarse lid exterior")
        sculpt.levels = sculpt.render_levels
        left.value = right.value = 1
        bpy.context.view_layer.update()
        high = skin_surface(body)
        mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        high_edges = np.empty((len(mesh.edges),2), dtype="i")
        mesh.edges.foreach_get("vertices",high_edges.ravel())
        cage = None
        for level in range(sculpt.render_levels):
            sculpt.levels = level
            left.value = right.value = 0
            bpy.context.view_layer.update()
            rest = skin_surface(body)
            left.value = right.value = 1
            bpy.context.view_layer.update()
            closed = skin_surface(body)
            mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            edges = np.empty((len(mesh.edges),2), dtype="i")
            mesh.edges.foreach_get("vertices",edges.ravel())
            if level == 0:
                cage = rest
                high_delta = high[:len(rest)] - closed
            else:
                index_map = descendants(cage,edges,rest,high_edges)
                valid = index_map >= 0
                high_delta = np.zeros_like(rest)
                high_delta[valid] = high[index_map[valid]] - closed[valid]
            for side, sign in (("R",-1),("L",1)):
                centre = np.asarray(work.objects["Eye."+side].matrix_world.translation)
                distance, _ = lid_coordinates(rest,edges,centre,sign,subdivision=level)
                delta = coarse_closure(rest,closed,side,distance,level,high_delta)
                add_field(group,lookup[len(rest)],moves[len(rest)],delta @ inverse.T,
                          "Coarse closed plate "+side, keys.key_blocks["Blink."+side], "blink")
        body[MARKER] = True
    finally:
        right.value, left.value = previous_blink, previous_left
        animation.action = action
        if slot:
            animation.action_slot = slot
        sculpt.levels = previous_level
        work.frame_set(previous_frame)
        bpy.context.window.scene = previous_scene
        bpy.context.view_layer.update()
