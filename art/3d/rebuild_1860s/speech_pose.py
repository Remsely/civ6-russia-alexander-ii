"""Editable open and rounded vowels on the portrait's existing oral cavity."""

import bpy
import numpy as np
from mathutils import Vector

from facial_pose import connect, coordinates, smoothstep
from portrait_skin import AGE, BODY


OPEN = "Speech | Open"
ROUND = "Speech | Round"
POSES = (OPEN, ROUND)
JAW = {OPEN: (.223, .0043), ROUND: (.095, .0021)}
UPPER_TEETH = "Mouth | Upper teeth"
TONGUE = "Mouth | Tongue"
ORAL_FILL = "Mouth | Soft fill"
ORAL_REVEAL = "Mouth | Speech clearance"
ORAL_OFFSETS = ((UPPER_TEETH, (.0016, 0, -.0030)), (TONGUE, (.0021, 0, .0019)))


def rotate_jaw(points, angle, glide):
    """Open around the jaw joint, including its forward slide."""
    x, _, z = points.T
    dx = x - .032
    dz = z - .911
    c, s = np.cos(angle), np.sin(angle)
    delta = np.zeros_like(points)
    delta[:, 0] = (c - 1) * dx + s * dz + glide
    delta[:, 2] = -s * dx + (c - 1) * dz
    return delta


def oral_sheets(points, edges):
    """Partition the central lip loops by connectivity across the neutral slit."""
    x, y, z = points.T
    interior = (x > .072) & (abs(y) < .014) & (z > .865) & (z < .892)
    neighbors = {i: [] for i in np.flatnonzero(interior)}
    for i, j in edges[interior[edges].all(axis=1)]:
        neighbors[i].append(j)
        neighbors[j].append(i)
    unseen = set(neighbors)
    sheets = []
    while unseen:
        pending = [unseen.pop()]
        component = []
        while pending:
            i = pending.pop()
            component.append(i)
            for j in neighbors[i]:
                if j in unseen:
                    pending.append(j)
                    unseen.remove(j)
        sheets.append(np.array(component))
    if len(sheets) != 2:
        raise ValueError("Expected the two separate central lip surfaces of the neutral portrait")
    lower, upper = sorted(sheets, key=lambda sheet: np.mean(z[sheet]))
    membership = np.zeros(len(points))
    membership[lower] = -1
    membership[upper] = 1
    return membership


def mouth_field(points, edges):
    """Relax jaw influence across the commissures along connected edge loops."""
    x, y, z = points.T
    side = abs(y)
    seam = .87904 + .00048 * np.exp(-((side - .006) / .005) ** 2)
    seam -= .00175 * (side / .018) ** 2
    height = z - seam
    rim = smoothstep(.077, .089, x) * (1 - smoothstep(.0138, .0198, side))
    transition = .00012 * rim + .011 * (1 - rim)
    baseline = smoothstep(-transition, transition, height)
    field = baseline.copy()
    sheets = oral_sheets(points, edges)
    anchors = (side < .0085) & (sheets != 0) & (x > .087)
    field[anchors] = .5 + .5 * sheets[anchors]
    free = ((x > .076) & (side < .026) & (height > -.014) & (height < .013)
            & ~anchors)
    directed = np.concatenate((edges, edges[:, ::-1]))
    i, j = directed[free[directed[:, 0]]].T
    influence = 1 / np.sqrt(np.linalg.norm(points[i] - points[j], axis=1) + .0004)
    denominator = np.bincount(i, weights=influence, minlength=len(points))[free]
    for _ in range(160):
        sums = np.bincount(i, weights=influence * field[j], minlength=len(points))
        field[free] = sums[free] / denominator
    # The skin sheet continues around each corner. Let both sides of the
    # rolled commissure share the broad jaw field as the slit closes there.
    return height, baseline + (field - baseline) * (1 - smoothstep(.009, .014, side))


def displacement(points, pose, field):
    """Displacements in normalized figure space (+X anterior, +Y left)."""
    x, y, z = points.T
    side = abs(y)
    height, upper = field
    neck = smoothstep(.817, .852, z)
    joint = smoothstep(.027, .072, x) * (1 - smoothstep(.039, .056, side))
    lower = (1 - upper) * neck * joint
    lip = smoothstep(.076, .091, x) * (1 - smoothstep(.012, .023, side))
    lip *= np.exp(-.5 * (height / .0075) ** 2)
    lip *= 1 - smoothstep(.897, .909, z)
    delta = rotate_jaw(points, *JAW[pose]) * lower[:, None]
    if pose == OPEN:
        delta[:, 2] += .0043 * upper * lip
        delta[:, 1] -= .04 * y * lip
    elif pose == ROUND:
        delta[:, 2] += .0022 * upper * lip - .0012 * (1 - upper) * lip
        # Orbicularis contraction reaches through the corners into the
        # cheeks. A wider falloff here preserves their continuous surface.
        muzzle = np.exp(-.5 * ((height / .010) ** 2 + (y / .027) ** 4))
        muzzle *= smoothstep(.071, .090, x)
        muzzle *= 1 - smoothstep(.898, .905, z)
        delta[:, 1] -= .57 * y * muzzle
        delta[:, 0] += .0067 * muzzle * (1 - smoothstep(.012, .029, side))
    return delta


def upper_teeth(body):
    """Seat the upper crowns inside the portrait cavity on a curved arch."""
    # The upper row is fixed to the cranium. The wet inside of the original
    # lips remains in front of it, including when the neutral lips are closed.
    vertices, faces = [], []
    segments = 24
    theta = np.arange(segments) * 2 * np.pi / segments
    for side in (-1, 1):
        for lateral, width, lowest, height, depth, inset in (
            (.00224, .00416, .8802, .0077, .00235, 0),
            (.00622, .00316, .8809, .0071, .00205, .0008),
            (.00968, .00276, .8805, .0067, .00192, .0028),
        ):
            y = side * lateral
            x = .0894 - .0075 * (lateral / .013) ** 2 - inset
            gradient = -.015 * y / .013 ** 2
            transverse = np.array((gradient, 1, 0))
            transverse /= np.linalg.norm(transverse)
            front = np.array((transverse[1], -transverse[0], 0))
            square = .62 if lateral < .008 else .87
            along = np.sign(np.sin(theta)) * abs(np.sin(theta)) ** square
            across = np.sign(np.cos(theta)) * abs(np.cos(theta)) ** square
            start = len(vertices)
            rim = along[:, None] * transverse * (width / 2)
            front_profile = across[:, None] * front * depth
            for h, w, d in ((0, .64, .39), (.055, .90, .70),
                            (.17, .99, .90), (.37, 1, 1),
                            (.65, .95, .98), (.87, .81, .80),
                            (1, .57, .53)):
                ring = np.array((x, y, lowest + height * h))
                vertices.extend(ring + w * rim + d * front_profile)
            for row in range(6):
                a, b = start + row * segments, start + (row + 1) * segments
                faces.extend((a + i, a + (i + 1) % segments,
                              b + (i + 1) % segments, b + i)
                             for i in range(segments))
            faces.extend((tuple(reversed(range(start, start + segments))),
                          tuple(range(start + 6 * segments, start + 7 * segments))))
    return oral_mesh(body, UPPER_TEETH, vertices, faces, "Mouth | Enamel",
                     (.56, .49, .39), .35, .025)


def oral_mesh(body, name, vertices, faces, material, color, roughness, subsurface):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
    mat = bpy.data.materials.new(material)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Subsurface Weight"].default_value = subsurface
    shader.inputs["Subsurface Scale"].default_value = .0008
    mesh.materials.append(mat)
    row = bpy.data.objects.new(name, mesh)
    for collection in body.users_collection:
        collection.objects.link(row)
    row.parent = body
    return row


def tongue(body):
    """A low tongue volume that follows the hinged lower jaw."""
    count = 40
    theta = np.arange(count) * 2 * np.pi / count
    lo, hi = .057, .088
    vertices = [(lo, 0, .8725)]
    faces = []
    for ring, phi in enumerate(np.linspace(0, np.pi, 19)[1:-1]):
        t = .5 * (1 - np.cos(phi))
        x = lo + (hi - lo) * t
        y = .012 * np.sin(phi) * np.cos(theta)
        underside = np.sin(theta) < 0
        z = .8725 - .0033 * t + np.sin(phi) * np.sin(theta) * np.where(underside, .0025, .0060)
        vertices.extend(np.column_stack((np.full(count, x), y, z)))
        a = 1 + count * ring
        if ring == 0:
            faces.extend((0, a + (i + 1) % count, a + i) for i in range(count))
        else:
            b = a - count
            faces.extend((b + i, b + (i + 1) % count, a + (i + 1) % count, a + i)
                         for i in range(count))
    end = len(vertices)
    vertices.append((hi, 0, .8692))
    faces.extend((end - count + i, end - count + (i + 1) % count, end)
                 for i in range(count))
    organ = oral_mesh(body, TONGUE, vertices, faces, "Mouth | Mucosa",
                      (.30, .083, .065), .51, .065)
    organ.shape_key_add(name="Basis")
    points = np.array(vertices)
    for name, (angle, glide) in JAW.items():
        key = organ.shape_key_add(name=name, from_mix=False)
        wanted = points + rotate_jaw(points, angle, glide)
        key.data.foreach_set("co", wanted.astype("f").ravel())
        connect(key, body.data.shape_keys, name)
    return organ


def drive_oral_clearance(obj, shift, body_keys, replace_static):
    if replace_static:
        for vertex in obj.data.vertices:
            vertex.co -= shift
        if obj.data.shape_keys:
            for key in obj.data.shape_keys.key_blocks:
                for vertex in key.data:
                    vertex.co -= shift
        obj.data.update()
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)
    base = obj.data.shape_keys.reference_key
    key = obj.shape_key_add(name=ORAL_REVEAL, from_mix=False)
    key.relative_key = base
    posed = coordinates(base) + np.asarray(shift, dtype="f")
    key.data.foreach_set("co", posed.ravel())
    driver = key.driver_add("value").driver
    driver.type = "MAX"
    for pose in POSES:
        control = driver.variables.new()
        control.name = pose.rsplit(" ", 1)[-1].lower()
        control.targets[0].id_type = "KEY"
        control.targets[0].id = body_keys
        control.targets[0].data_path = body_keys.key_blocks[pose].path_from_id("value")


def fit_portrait_mouth(scene, *, replace_static=False):
    """Fit the oral contents during speech while retaining their closed pose."""
    fill = bpy.data.objects.get(ORAL_FILL)
    objects = [scene.objects[name] for name, _ in ORAL_OFFSETS]
    if bool(fill) != replace_static or any(
            obj.data.shape_keys and ORAL_REVEAL in obj.data.shape_keys.key_blocks for obj in objects):
        raise ValueError("Expected an unfitted mouth or the previous static oral fit")
    body_keys = scene.objects[BODY].data.shape_keys
    for obj, (_, offset) in zip(objects, ORAL_OFFSETS):
        drive_oral_clearance(obj, Vector(offset), body_keys, replace_static)
    if fill:
        return fill

    # The moustache shadows the recessed palate from the studio key. A
    # softbox near the portrait direction lets its light reach the visible
    # enamel and tongue through the aperture with ordinary cast shadows.
    portrait = bpy.data.scenes.get("PORTRAIT") or scene
    receivers = bpy.data.collections.new("Mouth | Fill receivers")
    for obj in objects:
        receivers.objects.link(obj)
    lamp = bpy.data.lights.new(ORAL_FILL, type="AREA")
    lamp.energy = 3.8
    lamp.shape = "DISK"
    lamp.size = .115
    fill = bpy.data.objects.new(ORAL_FILL, lamp)
    studio = portrait.collection.children.get("Studio") or portrait.collection
    studio.objects.link(fill)
    fill.light_linking.receiver_collection = receivers
    target = Vector((.09, 0, .875))
    direction = portrait.camera.matrix_world.to_3x3().col[2]
    fill.location = target + direction * .43 + Vector((0, 0, .043))
    fill.rotation_euler = (target - fill.location).to_track_quat("-Z", "Y").to_euler()
    return fill


def build(scene):
    body = scene.objects[BODY]
    keys = body.data.shape_keys
    neutral = keys.key_blocks[AGE]
    if any(name in keys.key_blocks for name in POSES):
        raise ValueError("Speech shape keys already exist")
    points = coordinates(neutral).astype(np.float64)
    edge_data = np.empty(len(body.data.edges) * 2, dtype=np.int32)
    body.data.edges.foreach_get("vertices", edge_data)
    field = mouth_field(points, edge_data.reshape(-1, 2))
    for name in POSES:
        key = body.shape_key_add(name=name, from_mix=False)
        key.relative_key = neutral
        wanted = points + displacement(points, name, field)
        key.data.foreach_set("co", wanted.astype("f").ravel())
        key.value = 0
    upper_teeth(body)
    tongue(body)
    fit_portrait_mouth(scene)
    return keys
