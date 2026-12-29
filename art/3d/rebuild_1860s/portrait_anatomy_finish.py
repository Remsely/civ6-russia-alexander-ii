"""Finish the nasal sidewalls, anterior cheek and infraorbital transition."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from face_sculpt import positions
from facial_pose import (bind_roots, coordinates, root_motion, skin_surface,
                         smoothstep, strand_roots)
from portrait_skin import coordinates as front_coordinates
from portrait_lid_surface import lid_coordinates


KEY = "Alexander II | Nasal bridge and anterior cheeks"
CHIN = "Alexander II | Rounded lower chin"
ROOTS = "Alexander II | Follicle seating"


def facial_planes(points):
    u, row = front_coordinates(points)
    delta = np.zeros_like(points)

    def oval(x, y, width, height):
        return np.exp(-.5 * (((u-x)/width)**2 + ((row-y)/height)**2))

    # In profile the radix recedes below the glabella. In front the bridge
    # widens below it, with a separate nasal sidewall and a full medial cheek.
    nasal = ( .0017*oval(0, 289, 10, 23) - .0016*oval(0, 257, 11, 10)
             - .0020*oval(21, 302, 8, 21) + .0012*oval(17, 327, 8, 12))
    nasal *= (1-smoothstep(23, 32, u)) * smoothstep(245, 253, row)
    # Broad cheek support meets the bag from below. Release the lateral
    # malar crest so it turns toward the sideburn instead of forming a shelf.
    cheek = (.0029*oval(58, 310, 23, 15) + .0016*oval(46, 335, 17, 15)
             - .0019*oval(91, 319, 16, 20))
    cheek *= smoothstep(293, 303, row) * (1-smoothstep(344, 355, row))
    delta[:, 0] = nasal + cheek
    delta[:, 1] = np.sign(points[:, 1]) * (.00095*oval(13, 308, 6, 18)
                                           - .00065*oval(89, 320, 15, 17))
    delta *= (smoothstep(.054, .074, points[:, 0]) *
              (1-smoothstep(98, 113, u)) * (1-smoothstep(345, 356, row)))[:, None]
    return delta


def lid_transition(mesh, scene):
    p = positions(mesh)
    edges = np.empty(2*len(mesh.edges), dtype=np.int32)
    mesh.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    u, row = front_coordinates(p)
    distance = np.ones(len(p))
    arch = np.zeros_like(p)
    for side, sign in (("L", 1), ("R", -1)):
        centre = np.array(scene.objects["Eye."+side].location)
        d, ring = lid_coordinates(p, edges, centre, sign)
        distance = np.minimum(distance, d)
        upper = ring[np.r_[72:96, 0:21]]
        lower = ring[20:73][::-1]

        def edge_row(indices):
            order = indices[np.argsort(u[indices])]
            return np.interp(u, u[order], row[order])

        high, low = edge_row(upper), edge_row(lower)
        fraction = (row-high)/np.maximum(low-high, .4)
        top = 1-smoothstep(.24,.79,fraction)
        span = smoothstep(29,36,u)*(1-smoothstep(81,89,u))
        face = (np.sign(p[:,1]) == sign) * span
        band = np.exp(-.5*(np.maximum.reduce((high-row,row-low,np.zeros(len(p))))/5.8)**2)
        band *= (1-smoothstep(.0028,.0055,np.maximum(-d,0))) * smoothstep(.0005,.003,p[:,0]-centre[0])
        # Keep the densely folded lacrimal corner fixed while the medial hood
        # drapes over it. Lift the arc slightly above the iris and taper laterally.
        inner = np.exp(-.5*((u-36)/7.5)**2)
        dy = -sign*.00036*inner
        dz = top*(.00023*np.exp(-.5*((u-58)/9)**2) - .00062*inner
                  - .00053*np.exp(-.5*((u-77)/8)**2))
        dz += (1-top)*(.00048*np.exp(-.5*((u-78)/7)**2)
                       - .00014*np.exp(-.5*((u-59)/10)**2) - .00032*inner)
        band *= smoothstep(36,44,u)
        dy *= face*band
        dz *= face*band
        # Preserve globe clearance while its covering moves tangentially.
        x, y, z = (p-centre).T
        xr = np.sqrt(np.maximum(x*x*.5, x*x+y*y+z*z-(y+dy)**2-(z+dz)**2))
        arch[:,0] += np.where((x>0)&((dy!=0)|(dz!=0)), xr-x, 0)
        arch[:,1] += dy
        arch[:,2] += dz
        above = high-row
        hood = np.exp(-.5*((u-41)/12)**2) * np.exp(-.5*((above-7)/4.5)**2)
        arch[:,0] += (.00140*hood*face*smoothstep(35,41,u)*
                      smoothstep(.0010,.0035,d)*smoothstep(.064,.078,p[:,0]))
    mask = (smoothstep(.0012,.0031,distance) * smoothstep(275,282,row) *
            (1-smoothstep(300,310,row)) * smoothstep(23,34,u) *
            (1-smoothstep(86,98,u)) * smoothstep(.065,.076,p[:,0]))
    # Relax the sharp undercut on the existing sculpt along front depth
    # only. The intrinsic margin mask also excludes the internal orbital wall.
    source, adjacent = np.concatenate((edges, edges[:, ::-1])).T
    take = mask[source] > 0
    source, adjacent = source[take], adjacent[take]
    idx = np.flatnonzero(mask > 0)
    degree = np.bincount(source, minlength=len(p))
    depth = p[:,0].copy()
    for _ in range(32):
        total = np.bincount(source, weights=depth[adjacent], minlength=len(p))
        depth[idx] += .77*mask[idx]*(total[idx]/degree[idx]-depth[idx])
    delta = np.zeros_like(p)
    delta[:,0] = depth - p[:,0]
    return delta + arch


def finish_orbit(scene):
    """Apply once to the shared portrait body in its assembled neutral pose."""
    body = scene.objects["Alexander II | Body"]
    keys = body.data.shape_keys
    if KEY in keys.key_blocks:
        return
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    lookup = next(n for n in group.nodes if n.bl_idname == "GeometryNodeObjectInfo")
    table = lookup.inputs["Object"].default_value.data
    field = table.attributes["Open lid folds"]
    sculpt = next(m for m in body.modifiers if m.type == "MULTIRES")
    level = sculpt.levels
    arms = [m for m in body.modifiers if m.type == "ARMATURE" and m.show_viewport]
    frame = scene.frame_current
    window = bpy.context.window
    original_scene = window.scene
    try:
        window.scene = scene
        scene.frame_set(1)
        sculpt.levels = sculpt.render_levels
        for modifier in arms:
            modifier.show_viewport = False
        bpy.context.view_layer.update()
        mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        if len(mesh.vertices) != len(field.data):
            raise ValueError("Portrait anatomy requires the two-level sculpt")
        delta = lid_transition(mesh, scene)
        old = np.empty(len(delta)*3, dtype="f")
        field.data.foreach_get("vector", old)
        origin = coordinates(keys.reference_key)
        p = coordinates(keys.key_blocks["Alexander II | Adult facial planes"])
        planes = np.asarray(origin+facial_planes(p), dtype="f").ravel()
        key = body.shape_key_add(name=KEY, from_mix=False)
        try:
            key.data.foreach_set("co", planes)
            key.value = 1
            field.data.foreach_set("vector", (old.reshape(-1,3)+delta).ravel())
            table.update()
        except Exception:
            field.data.foreach_set("vector", old)
            table.update()
            body.shape_key_remove(key)
            raise
    finally:
        for modifier in arms:
            modifier.show_viewport = True
        sculpt.levels = level
        scene.frame_set(frame)
        window.scene = original_scene
        bpy.context.view_layer.update()


def finish_chin(body):
    keys = body.data.shape_keys
    if CHIN in keys.key_blocks:
        return
    p = coordinates(keys.key_blocks["Alexander II | Adult facial planes"])
    u, row = front_coordinates(p)
    # Both registered profiles share the camera height and scale below.
    # Preserve the chin's foremost point at row 448. Raise the underside
    # gradually, extending just behind the pad to round its lower tangent.
    profile_row = 362 + (.89427650-p[:, 2])/(.24533272/724)
    width = 1-smoothstep(49,89,u)
    forward = smoothstep(.045,.078,p[:,0])
    lower = (smoothstep(449,486,profile_row) *
             (1-smoothstep(498,527,profile_row))*width*forward)
    lower *= .50 + .20*smoothstep(.074,.090,p[:,0])
    delta = np.zeros_like(p)
    delta[:,2] = .00322*lower
    delta[:,0] = -.00155*lower*smoothstep(.064,.082,p[:,0])
    delta[:,0] -= (.00130*np.exp(-.5*((profile_row-461)/8)**2) *
                   smoothstep(449,456,profile_row)*width*forward)
    # Blend the two mentalis pads through the anterior midline below the lip.
    delta[:,0] += (.00078*np.exp(-.5*(u/14)**2) -
                   .00028*np.exp(-.5*((u-27)/13)**2)) * np.exp(-.5*((row-451)/10)**2)*forward
    key = body.shape_key_add(name=CHIN, from_mix=False)
    key.data.foreach_set("co", (coordinates(keys.reference_key)+delta).ravel())
    key.value = 1


def seat_follicles(scene, initial, faces, delta):
    tree = BVHTree.FromPolygons(initial, faces, all_triangles=True)
    for collection in ("Brows", "Whiskers"):
        for obj in scene.collection.children[collection].all_objects:
            if obj.type != "CURVE":
                continue
            binding = bind_roots(strand_roots(obj), tree, faces, initial)
            travel = root_motion(binding, delta)
            if np.max(np.abs(travel)) < 2e-7:
                continue
            local = travel @ np.linalg.inv(np.array(obj.matrix_world)[:3,:3]).T
            lengths = [len(spline.points) for spline in obj.data.splines]
            offsets = np.repeat(local, lengths, axis=0)
            blocks = obj.data.shape_keys.key_blocks
            key = blocks.get(ROOTS) or obj.shape_key_add(name=ROOTS, from_mix=False)
            key.data.foreach_set("co", np.asarray(coordinates(key)+offsets, dtype="f").ravel())
            key.value = 1


def apply(scene):
    """Fit the neutral portrait and carry its brows and whiskers with the skin."""
    body = scene.objects["Alexander II | Body"]
    keys = body.data.shape_keys.key_blocks
    if KEY in keys and CHIN in keys:
        return
    window = bpy.context.window
    original_scene, frame = window.scene, scene.frame_current
    multires = next(m for m in body.modifiers if m.type == "MULTIRES")
    level = multires.levels
    try:
        window.scene = scene
        scene.frame_set(1)
        multires.levels = multires.render_levels
        bpy.context.view_layer.update()
        initial, faces = skin_surface(body, triangles=True)
        finish_orbit(scene)
        finish_chin(body)
        bpy.context.view_layer.update()
        seat_follicles(scene, initial, faces, skin_surface(body)-initial)
    finally:
        multires.levels = level
        scene.frame_set(frame)
        window.scene = original_scene
        bpy.context.view_layer.update()

def bind_performance(scene):
    """Refit driven strand translations to the final skin for each facial pose."""
    from facial_pose import SMILE, STERN, connect
    from speech_pose import OPEN, ROUND

    window = bpy.context.window
    original_scene, frame = window.scene, scene.frame_current
    body = scene.objects["Alexander II | Body"]
    keys = body.data.shape_keys
    controls = ("Blink.L", "Blink.R", SMILE, STERN, OPEN, ROUND)
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    multires = next(m for m in body.modifiers if m.type == "MULTIRES")
    level = multires.levels
    curves = [obj for group in ("Brows", "Whiskers")
              for obj in scene.collection.children[group].all_objects if obj.type == "CURVE"]
    try:
        window.scene = scene
        scene.frame_set(1)
        animation.action = None
        multires.levels = multires.render_levels
        for name in controls:
            keys.key_blocks[name].value = 0
        bpy.context.view_layer.update()
        base, faces = skin_surface(body, triangles=True)
        tree = BVHTree.FromPolygons(base, faces, all_triangles=True)
        rest = {obj: strand_roots(obj, evaluated=True) for obj in curves}
        anchors = {obj: bind_roots(roots, tree, faces, base) for obj, roots in rest.items()}
        for name in controls:
            # The L2 hood unfolds quadratically. Fit one additional midpoint
            # so the brow follows its material point during partial closure.
            for amount in ((1.0, .5) if name.startswith("Blink.") else (1.0,)):
                keys.key_blocks[name].value = amount
                bpy.context.view_layer.update()
                skin_delta = skin_surface(body)-base
                for obj in curves:
                    target = rest[obj]+root_motion(anchors[obj], skin_delta)
                    error = target-strand_roots(obj, evaluated=True)
                    if np.max(np.linalg.norm(error,axis=1)) < 2e-6:
                        continue
                    blocks = obj.data.shape_keys.key_blocks
                    label = name if amount == 1 else name+" | Midpoint attachment"
                    key = blocks.get(label)
                    if key is None:
                        key = obj.shape_key_add(name=label, from_mix=False)
                        connect(key, keys, name)
                        if amount != 1:
                            drv = key.driver_add("value").driver
                            drv.type = "SCRIPTED"
                            drv.expression = "4*pose*(1-pose)"
                    local = error @ np.linalg.inv(np.array(obj.matrix_world)[:3,:3]).T
                    offsets = np.repeat(local,[len(s.points) for s in obj.data.splines],axis=0)
                    key.data.foreach_set("co", np.asarray(coordinates(key)+offsets,dtype="f").ravel())
            keys.key_blocks[name].value = 0
        bpy.context.view_layer.update()
    finally:
        animation.action = action
        if slot:
            animation.action_slot = slot
        multires.levels = level
        scene.frame_set(frame)
        window.scene = original_scene
        bpy.context.view_layer.update()
