"""Two editable facial poses for the neutral portrait and its attached groom."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


SMILE = "Expression | Content"
STERN = "Expression | Stern"
POSES = (SMILE, STERN)


def smoothstep(lo, hi, v):
    t = np.clip((v - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def displacement(points, pose):
    """Muscle displacements in normalized figure space (+X anterior, +Y left)."""
    x, y, z = points.T
    lateral = np.abs(y)
    side = np.tanh(y / .006)
    delta = np.zeros_like(points)

    def area(cx, cy, cz, sx, sy, sz):
        return np.exp(-.5 * (((x - cx) / sx) ** 2 + ((lateral - cy) / sy) ** 2
                             + ((z - cz) / sz) ** 2))

    if pose == SMILE:
        corner = area(.090, .019, .877, .022, .0090, .010)
        cheek = area(.078, .032, .895, .023, .014, .015)
        # Zygomatic pull carries the corners up, out and slightly back.
        delta[:, 0] = -.0014 * corner + .0012 * cheek
        delta[:, 1] = side * (.0028 * corner + .0007 * cheek)
        delta[:, 2] = .0041 * corner + .0019 * cheek
        delta *= (1 - smoothstep(.909, .918, z))[:, None]
    elif pose == STERN:
        brow = area(.084, .014, .935, .021, .0115, .009)
        # Keep the moving brow ridge above the sliding eyelid and the globe.
        brow *= smoothstep(.930, .937, z)
        corner = area(.089, .019, .877, .021, .011, .010)
        delta[:, 0] = .0013 * brow - .0007 * corner
        delta[:, 1] = -side * (.0020 * brow + .0007 * corner)
        delta[:, 2] = -.0025 * brow - .0016 * corner
    else:
        raise ValueError(pose)
    delta *= smoothstep(.048, .063, x)[:, None]
    return delta


def coordinates(key):
    xyz = np.empty(3 * len(key.data), dtype=np.float32)
    key.data.foreach_get("co", xyz)
    return xyz.reshape(-1, 3)


def skin_surface(body, triangles=False):
    graph = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(graph)
    mesh = ev.to_mesh()
    try:
        coords = np.empty(len(mesh.vertices) * 3, dtype="f")
        mesh.vertices.foreach_get("co", coords)
        matrix = np.array(ev.matrix_world)
        world = coords.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        if not triangles:
            return world
        mesh.calc_loop_triangles()
        indices = np.empty(len(mesh.loop_triangles) * 3, dtype="i")
        mesh.loop_triangles.foreach_get("vertices", indices)
        return world, indices.reshape(-1, 3)
    finally:
        ev.to_mesh_clear()


def strand_roots(obj, evaluated=False):
    if evaluated:
        curve = obj.to_curve(bpy.context.evaluated_depsgraph_get(), apply_modifiers=True)
    else:
        curve = obj.data
    try:
        roots = np.array([s.points[0].co[:3] for s in curve.splines])
        m = np.array(obj.matrix_world)
        return roots @ m[:3, :3].T + m[:3, 3]
    finally:
        if evaluated:
            obj.to_curve_clear()


def bind_roots(roots, tree, triangles, vertices):
    tri_ids = []
    positions = []
    for root in roots:
        hit, _, face, _ = tree.find_nearest(root)
        tri_ids.append(triangles[face])
        positions.append(tuple(hit))
    ids = np.array(tri_ids)
    p = vertices[ids]
    a, b = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    v = np.array(positions) - p[:, 0]
    dot = lambda u, w: np.einsum("ij,ij->i", u, w)
    aa, ab, bb = dot(a, a), dot(a, b), dot(b, b)
    av, bv = dot(a, v), dot(b, v)
    denom = aa * bb - ab ** 2
    u, w = (bb * av - ab * bv) / denom, (aa * bv - ab * av) / denom
    return ids, np.column_stack((1 - u - w, u, w))


def root_motion(binding, delta):
    ids, weights = binding
    return np.einsum("ij,ijk->ik", weights, delta[ids])


def carry_rest_groom(objects, initial_skin, faces, fitted_skin):
    tree = BVHTree.FromPolygons(initial_skin, faces, all_triangles=True)
    skin_delta = fitted_skin - initial_skin
    for obj in objects:
        if obj.type != "CURVE":
            continue
        binding = bind_roots(strand_roots(obj), tree, faces, initial_skin)
        motion = root_motion(binding, skin_delta) @ np.linalg.inv(np.array(obj.matrix_world)[:3,:3]).T
        for spline, offset in zip(obj.data.splines, motion):
            if np.linalg.norm(offset) < 2e-7:
                continue
            points = np.empty(len(spline.points)*4, dtype="f")
            spline.points.foreach_get("co", points)
            points.reshape(-1,4)[:,:3] += offset
            spline.points.foreach_set("co", points)


def triangle_frames(vertices, triangle_ids):
    a, b, c = vertices[triangle_ids].transpose(1, 0, 2)
    tangent = b-a
    normal = np.cross(tangent, c-a)
    for direction in (tangent, normal):
        direction /= np.maximum(np.linalg.norm(direction,axis=1,keepdims=True),1e-18)
    return np.stack((tangent,np.cross(normal,tangent),normal), axis=1)


def strand_travel(obj, world, binding, neutral, posed):
    """Carry each shaft with the translation and rotation of its follicle."""
    if any(s.type != "POLY" for s in obj.data.splines):
        raise ValueError(f"{obj.name} has unsupported handles")
    lengths = np.array([len(s.points) for s in obj.data.splines], dtype="i")
    owner = np.repeat(np.arange(len(lengths)), lengths)
    starts = np.cumsum(lengths) - lengths
    offsets = world - world[starts][owner]
    initial = triangle_frames(neutral, binding[0])
    final = triangle_frames(posed, binding[0])
    rotation = initial.transpose(0,2,1) @ final
    turned = np.einsum("ni,nij->nj", offsets, rotation[owner])
    return root_motion(binding, posed-neutral)[owner] + turned-offsets


def add_pose(obj, name, binding=None, neutral=None, posed=None):
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis")
    if obj.data.shape_keys.key_blocks.get(name):
        raise ValueError(f"Pose already present on {obj.name}: {name}")
    basis = obj.data.shape_keys.reference_key
    key = obj.shape_key_add(name=name, from_mix=True)
    matrix = np.array(obj.matrix_world)
    linear = matrix[:3, :3]
    world = coordinates(key) @ linear.T + matrix[:3, 3]
    delta = strand_travel(obj, world, binding, neutral, posed) if binding is not None else displacement(world, name)
    if binding is not None and (not len(delta) or np.max(np.abs(delta)) < 1e-7):
        obj.shape_key_remove(key)
        return None
    local = coordinates(basis) + delta @ np.linalg.inv(linear).T
    key.data.foreach_set("co", np.asarray(local, dtype=np.float32).ravel())
    key.value = 0
    return key


def connect(key, body_keys, source):
    driver = key.driver_add("value").driver
    driver.type = "AVERAGE"
    variable = driver.variables.new()
    variable.name = "pose"
    variable.targets[0].id_type = "KEY"
    variable.targets[0].id = body_keys
    variable.targets[0].data_path = body_keys.key_blocks[source].path_from_id("value")


def build(scene, groom, extra_controls=()):
    body = scene.objects["Alexander II | Body"]
    for name in POSES:
        add_pose(body, name)
    vertices, triangles = skin_surface(body, triangles=True)
    tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
    bindings = {obj.name: bind_roots(strand_roots(obj), tree, triangles, vertices)
                for obj in groom if obj.type == "CURVE"}
    body_keys = body.data.shape_keys
    for name in (*POSES, *extra_controls):
        body_keys.key_blocks[name].value = 1
        bpy.context.view_layer.update()
        posed = skin_surface(body)
        body_keys.key_blocks[name].value = 0
        bpy.context.view_layer.update()
        for obj in groom:
            if obj.name in bindings:
                key = add_pose(obj, name, bindings[obj.name], vertices, posed)
                if key:
                    connect(key, body_keys, name)
    from whisker_contact import clear_speech_contacts
    clear_speech_contacts(body,groom,triangles)
    return body_keys
