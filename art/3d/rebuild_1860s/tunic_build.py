"""Tailor the 1860s dress tunic against the editable A-pose foundation.

Run Blender with the foundation open in background mode and pass this script
with --python. Use --review DIR for fitting images and --underlay PATH to
include the lower dress in the fit check.
The asset uses the foundation's axes and unit height. It has no references to
the fitting body, lights or other costume layers.
"""

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "art/build/rebuild-1860s"
TAU = math.tau
RING = 64

# Height, chest centre, forward/back depths, half width. The skirt relaxes
# outward from the seat and the chest closes inward above the armscye.
TRUNK = (
    (.385, .038, .081, .069, .122),
    (.389, .039, .081, .069, .122),
    (.410, .040, .081, .073, .121),
    (.439, .041, .079, .079, .118),
    (.465, .041, .080, .082, .115),
    (.485, .042, .082, .087, .113),
    (.514, .042, .082, .091, .110),
    (.544, .044, .082, .088, .106),
    (.570, .048, .082, .080, .100),
    (.594, .052, .076, .070, .091),
    (.609, .051, .076, .070, .089),
    (.625, .049, .076, .071, .089),
    (.647, .047, .078, .076, .093),
    (.669, .042, .081, .083, .098),
    (.685, .038, .083, .084, .101),
    (.700, .037, .083, .086, .108),
    (.714, .035, .083, .088, .111),
    (.728, .033, .083, .088, .116),
    (.742, .032, .082, .088, .121),
    (.756, .030, .080, .085, .124),
    (.769, .028, .078, .081, .124),
    (.781, .027, .070, .076, .125),
    (.791, .027, .065, .069, .123),
    (.802, .027, .059, .063, .117),
)
ARM_BOTTOM = 14
ARM_TOP = len(TRUNK) - 1
ARM_FRONT, ARM_BACK = 12, 20

# The sleeve sections follow the anatomical arm in A-pose. Depth, lateral
# radius and twist are specified in the plane perpendicular to the grain.
# The lower four sections give the cuff a tailored taper to the wrist.
SLEEVE = (
    (.674, .014, .143, .0375, .0345),
    (.650, .011, .155, .0325, .031),
    (.632, .012, .165, .032, .030),
    (.617, .014, .173, .0325, .031),
    (.601, .015, .180, .0325, .031),
    (.584, .017, .188, .0305, .029),
    (.568, .019, .194, .0275, .027),
    (.552, .023, .203, .024, .024),
    (.535, .029, .210, .022, .021),
    (.517, .033, .215, .023, .019),
)


def clamp(x):
    return min(1.0, max(0.0, x))


def mix(a, b, t):
    return a * (1.0 - t) + b * t


def smooth(x):
    t = clamp(x)
    return t * t * (3.0 - 2.0 * t)


def srgb(hex_value):
    channels = bytes.fromhex(hex_value)
    return tuple(c / 3294.6 if c < 11 else ((c / 255 + .055) / 1.055) ** 2.4 for c in channels) + (1.0,)


def material(name, colors, roughness, metallic=0.0, sheen=0.0, grain=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = srgb(colors[-1])
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = srgb(colors[-1])
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Sheen Weight"].default_value = sheen
    if len(colors) > 1:
        coords = nodes.new("ShaderNodeTexCoord")
        coords.location = (-660, 80)
        noise = nodes.new("ShaderNodeTexNoise")
        noise.label = "Fibre colour variation"
        noise.location = (-465, 95)
        noise.inputs["Scale"].default_value = 580
        noise.inputs["Detail"].default_value = 2
        links.new(coords.outputs["Object"], noise.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.location = (-245, 95)
        for stop, value, color in zip(ramp.color_ramp.elements, (.21, .80), colors):
            stop.position = value
            stop.color = srgb(color)
        links.new(noise.outputs["Fac"], ramp.inputs[0])
        links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
        if grain:
            bump = nodes.new("ShaderNodeBump")
            bump.label = "Short nap"
            bump.location = (-200, -170)
            bump.inputs["Distance"].default_value = grain
            bump.inputs["Strength"].default_value = .24
            links.new(noise.outputs["Fac"], bump.inputs["Height"])
            links.new(bump.outputs[0], bsdf.inputs["Normal"])
    return mat


def surface_tree(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    world = obj.evaluated_get(graph)
    mesh = world.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return BVHTree.FromPolygons(
            [world.matrix_world @ v.co for v in mesh.vertices],
            [tuple(t.vertices) for t in mesh.loop_triangles],
            all_triangles=True,
        )
    finally:
        world.to_mesh_clear()


def ease_over_body(body, point, clearance):
    nearest, normal, _, distance = body.find_nearest(point)
    if nearest is not None and distance < .025:
        deficit = clearance - (point - nearest).dot(normal)
        if deficit > 0:
            point = point + deficit * normal
    return point


def ease_after_smoothing(obj, body):
    """Keep ease through the sewn armscye after Catmull-Clark rounds the cage."""
    for _ in range(10):
        bpy.context.view_layer.update()
        controls = obj.data.vertices
        kd = KDTree(len(controls))
        for vertex in controls:
            kd.insert(vertex.co, vertex.index)
        kd.balance()
        graph = bpy.context.evaluated_depsgraph_get()
        delta = {}
        weights = {}
        strongest = {}
        for vertex in obj.evaluated_get(graph).data.vertices:
            p = vertex.co
            if not .647 < p.z < .786 or abs(p.y) < .072:
                continue
            q, normal, _, _ = body.find_nearest(p, .018)
            if q is None:
                continue
            shortage = .00305 - (p-q).dot(normal)
            if shortage <= .000015:
                continue
            for _, index, distance in kd.find_range(p, .020):
                if distance >= .020:
                    continue
                influence = (1 - (distance / .020)**2)**2
                correction = min(shortage, .006) * influence * normal
                delta[index] = delta.get(index, Vector()) + correction
                weights[index] = weights.get(index, 0.0) + influence
                strongest[index] = max(strongest.get(index, 0.0), influence)
        if not delta:
            return
        for index, movement in delta.items():
            controls[index].co += movement * (1.24 * strongest[index] / weights[index])
        obj.data.update()


def mesh_object(group, name, vertices, faces, mats, uvs=None, uv_faces=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    group.objects.link(obj)
    for mat in mats:
        mesh.materials.append(mat)
    for poly in mesh.polygons:
        poly.use_smooth = True
    if uvs is not None or uv_faces is not None:
        uv = mesh.uv_layers.new(name="Cloth grain")
        for poly in mesh.polygons:
            values = uv_faces[poly.index] if uv_faces is not None else [uvs[i] for i in poly.vertices]
            for loop, pair in zip(poly.loop_indices, values):
                uv.data[loop].uv = pair
    return obj


def patch(group, name, sample, nu, nv, mats, invert=False):
    uvs = [(i / nu, j / nv) for j in range(nv + 1) for i in range(nu + 1)]
    positions = [sample(u, v) for u, v in uvs]
    faces = []
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            face = (a, a + 1, a + nu + 2, a + nu + 1)
            faces.append(face[::-1] if invert else face)
    return mesh_object(group, name, positions, faces, mats, uvs)


def subdivide(obj):
    mod = obj.modifiers.new("Tailor's smoothing", "SUBSURF")
    mod.levels = mod.render_levels = 1


def thicken(obj, thickness, lining=0):
    mod = obj.modifiers.new("Turn of cloth", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = -1
    mod.material_offset = lining
    mod.material_offset_rim = lining
    return mod


def tube(group, name, points, radius, mat, cyclic=False):
    return stitched_paths(group, name, [(points, cyclic)], radius, mat)


def stitched_paths(group, name, paths, radius, mat):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 2
    curve.use_fill_caps = True
    for points, cyclic in paths:
        spline = curve.splines.new("POLY")
        spline.points.add(len(points) - 1)
        for control, p in zip(spline.points, points):
            control.co = (*p, 1)
        spline.use_cyclic_u = cyclic
    obj = bpy.data.objects.new(name, curve)
    obj.data.materials.append(mat)
    group.objects.link(obj)
    return obj


def armscye_phase(row, column):
    """The rectangular panel opening fans into the curved sleeve-cap seam."""
    top, bottom = 31, 29
    width = ARM_BACK - ARM_FRONT
    height = ARM_TOP - ARM_BOTTOM
    if row == ARM_TOP:
        return math.radians(90 - top + 2 * top * ((column - ARM_FRONT) / width))
    if row == ARM_BOTTOM:
        return math.radians(270 - bottom + 2 * bottom * ((ARM_BACK - column) / width))
    t = (row - ARM_BOTTOM) / height
    if column == ARM_FRONT:
        return math.radians(mix(270 + bottom, 450 - top, t))
    return math.radians(mix(270 - bottom, 90 + top, t))


def armhole_point(phase):
    side = math.sin(phase)
    x = .028 + .054 * math.cos(phase) + .006 * side
    y = .112 + .008 * side - .005 * (1 - side ** 2)
    z = .743 + .060 * side
    return Vector((x, y, z))


def trunk_point(data, theta):
    z, cx, front, back, width = data
    c, s = math.cos(theta), math.sin(theta)
    # A gently squared chest rather than a second-skin oval. The burden on
    # the cloth diminishes toward the hem, where two lengths hang freely.
    power = .78 if z > .56 else .70
    x = cx + math.copysign(abs(c) ** power * (front if c > 0 else back), c)
    y = math.copysign(abs(s) ** power * width, s)
    front_dart = math.exp(-((abs(s) - .66) / .24) ** 2)
    back_dart = math.exp(-((abs(s) - .53) / .19) ** 2)
    x += -.0020 * front_dart * math.exp(-((z - .611) / .06) ** 2) * max(0, c)
    x += .0012 * back_dart * math.exp(-((z - .61) / .18) ** 2) * max(0, -c)
    skirt = smooth((.58 - z) / .19)
    fold = .0021 * skirt * (math.cos(5 * theta + .27) + .53 * math.cos(8 * theta - .7))
    x += c * fold
    y += s * fold
    z += .0024 * skirt * (1 - abs(c)) + .0011 * skirt * math.sin(3 * theta)
    return Vector((x, y, z))


def front_x(tree, y, z):
    point, normal, _, _ = tree.ray_cast(Vector((.36, y, z)), Vector((-1, 0, 0)), .52)
    return point, normal


def collar_base_height(theta):
    return .824 - .016 * math.cos(theta) - .002 * math.sin(theta) ** 2


def neck_radius(body, theta, z, clearance):
    center = Vector((.030, 0, z))
    radial = Vector((math.cos(theta), math.sin(theta), 0))
    point, _, _, _ = body.ray_cast(center, radial, .15)
    if point is None:
        raise ValueError(f"Could not fit neck at height {z:.4f}")
    return point + radial * clearance


def make_trunk(group, body, mats):
    verts, faces, uv_faces = [], [], []
    vertex_ids = {}
    hole = {}
    for row, data in enumerate(TRUNK):
        for col in range(RING + 1):
            local = min(col, RING - col)
            if ARM_BOTTOM < row < ARM_TOP and ARM_FRONT < local < ARM_BACK:
                continue
            slit = col in (0, RING, RING // 2) and data[0] < .485
            duplicates = (0, 1) if col == RING // 2 and slit else (0,)
            for back_edge in duplicates:
                key = (row, col if slit else col % RING, back_edge)
                if key in vertex_ids:
                    continue
                theta = TAU * col / RING
                p = trunk_point(data, theta)
                on_horizontal = row in (ARM_BOTTOM, ARM_TOP) and ARM_FRONT <= local <= ARM_BACK
                on_vertical = ARM_BOTTOM <= row <= ARM_TOP and local in (ARM_FRONT, ARM_BACK)
                if on_horizontal or on_vertical:
                    phase = armscye_phase(row, local)
                    p = armhole_point(phase)
                    if col > RING // 2:
                        p.y *= -1
                elif row == ARM_TOP:
                    # Shoulder saddle and central rise to front and back neck.
                    p.z += .002 * abs(math.cos(theta))
                if slit:
                    opening = smooth((.485 - data[0]) / .100)
                    if col != RING // 2:
                        p.y += (.0002 + .0040 * opening) * (1 if col == 0 else -1)
                        p.x += .0023 * opening * (1 if col == 0 else -1)
                    else:
                        p.y += (.0002 + .0034 * opening) * (1 if back_edge == 0 else -1)
                        p.x += .0022 * opening * (1 if back_edge == 0 else -1)
                vertex_ids[key] = len(verts)
                verts.append(ease_over_body(body, p, .0040))
                if on_horizontal or on_vertical:
                    hole[(row, col)] = phase

    def index(row, col, side=0):
        slit = col in (0, RING, RING // 2) and TRUNK[row][0] < .485
        return vertex_ids[(row, col if slit else col % RING, side if slit else 0)]

    for row in range(len(TRUNK) - 1):
        for col in range(RING):
            if ARM_BOTTOM <= row < ARM_TOP and (
                ARM_FRONT <= col < ARM_BACK or RING - ARM_BACK <= col < RING - ARM_FRONT
            ):
                continue
            edge = int(col == RING // 2)
            faces.append((index(row, col, edge), index(row, col + 1),
                          index(row + 1, col + 1), index(row + 1, col, edge)))
            u0, u1 = col / RING, (col + 1) / RING
            v0, v1 = TRUNK[row][0], TRUNK[row + 1][0]
            uv_faces.append(((u0, v0), (u1, v0), (u1, v1), (u0, v1)))

    # Above the sleeve cap, the outer row turns into a sloped shoulder panel.
    last = [index(ARM_TOP, col) for col in range(RING)]
    for step in (.23, .47, .71, .89, 1):
        row = []
        for col in range(RING):
            theta = TAU * col / RING
            z = collar_base_height(theta)
            neck = neck_radius(body, theta, z, .0045)
            start = verts[index(ARM_TOP, col)]
            p = mix(start, neck, step)
            p.z += .0034 * math.sin(step * math.pi) * abs(math.sin(theta))
            row.append(len(verts))
            verts.append(ease_over_body(body, p, .0036))
        for col in range(RING):
            nxt = (col + 1) % RING
            faces.append((last[col], last[nxt], row[nxt], row[col]))
            uv_faces.append(((col/RING, .80), ((col+1)/RING, .80),
                             ((col+1)/RING, .80 + .06*step), (col/RING, .80 + .06*step)))
        last = row
    roots = {}
    for side, first, end in ((1, ARM_FRONT, ARM_BACK), (-1, RING-ARM_BACK, RING-ARM_FRONT)):
        ring = [(phase, index(row, col)) for (row, col), phase in hole.items() if first <= col <= end]
        roots[side] = sorted(ring)
    skirt_front = [[verts[index(row, col)].copy() for row in range(12) if row < 6 or col == 0] for col in (0, RING)]
    trunk_end = len(verts)
    panels = {}
    for side, root in roots.items():
        panels[side] = sew_sleeve(body, verts, faces, uv_faces, root, side)
    obj = mesh_object(group, "Tunic | Broadcloth body", verts, faces, mats, uv_faces=uv_faces)
    for name, ids in (
        ("Bodice and skirts", list(range(trunk_end))),
        ("Sleeve.L", panels[1]), ("Sleeve.R", panels[-1]),
    ):
        obj.vertex_groups.new(name=name).add(ids, 1, "REPLACE")
    sleeve_seam_edges = {
        tuple(sorted((root[i][1], root[(i+1) % len(root)][1])))
        for root in roots.values() for i in range(len(root))
    }
    for edge in obj.data.edges:
        if tuple(sorted(edge.vertices)) in sleeve_seam_edges:
            edge.use_seam = True
    # The underlining feathering keeps the thickness from folding through
    # itself inside the close-set, concave armscye.
    sleeve_seams = [verts[index] for root in roots.values() for _, index in root]
    seam_tree = KDTree(len(sleeve_seams))
    for i, point in enumerate(sleeve_seams):
        seam_tree.insert(point, i)
    seam_tree.balance()
    lining = obj.vertex_groups.new(name="Armscye lining ease")
    bending = obj.vertex_groups.new(name="Armscye curve")
    for i, vertex in enumerate(verts):
        _, _, distance = seam_tree.find(vertex)
        lining.add([i], smooth((distance-.006)/.020), "REPLACE")
        bending.add([i], 1 - smooth((distance-.010)/.024), "REPLACE")
    subdivide(obj)
    flow = obj.modifiers.new("Relax armscye curve", "SMOOTH")
    flow.factor = .47
    flow.iterations = 4
    flow.vertex_group = bending.name
    return obj, skirt_front


def sleeve_parameter(t):
    z, x, y, depth, radius = SLEEVE[0]
    for upper, lower in zip(SLEEVE, SLEEVE[1:]):
        if upper[0] >= t >= lower[0]:
            w = (upper[0] - t) / (upper[0] - lower[0])
            z, x, y, depth, radius = (mix(a, b, w) for a, b in zip(upper, lower))
            break
    return z, x, y, depth, radius


def sleeve_point(theta, height, side, extra=0):
    z, x, y, depth, radius = sleeve_parameter(height)
    a, b = math.cos(theta), math.sin(theta)
    # A small change of grain around the elbow guides the fold into the cuff.
    tilt = .44 - .13 * smooth((.56 - z) / .043)
    drape = .0018 * math.exp(-((z - (.637 + .007 * a)) / .020) ** 2) * (.25 + .75 * max(0, -a))
    drape *= math.sin((z - .622) * 296 + 1.4 * b)
    drape += .00135 * math.exp(-((z - (.566 + .009 * b)) / .038) ** 2) * math.cos(3*theta+.5)
    d, r = depth + extra + drape, radius + extra + drape
    return Vector((x + d * a, side * (y + math.sqrt(1 - tilt**2) * r * b), z + tilt * r * b))


def sew_sleeve(body, vertices, faces, uvs, root, side):
    phases = [phase for phase, _ in root]
    root_ids = [index for _, index in root]
    first = len(vertices)
    cap = []
    for step in (.16, .33, .50, .68, .85):
        ring = []
        for phase, index in root:
            start = vertices[index]
            target = sleeve_point(phase, SLEEVE[0][0], side)
            p = mix(start, target, step)
            cap_top = smooth((math.sin(phase) + .5) / 1.5)
            cap_sides = smooth((math.cos(phase)**2 - .30) / .70)
            cap_bottom = smooth((-math.sin(phase) - .38) / .62)
            arc = math.sin(step * math.pi)
            p.y += side * arc * (.0062 * cap_sides - .0045 * cap_bottom)
            p.z += .012 * arc * cap_top
            ring.append(ease_over_body(body, p, .0065))
        cap.extend(ring)
    body_points = [
        ease_over_body(body, sleeve_point(phase, h, side), .0048)
        for h in sorted({*(row[0] for row in SLEEVE), .529, .521, .518}, reverse=True)
        for phase in phases
    ]
    vertices.extend(cap + body_points)
    count = len(phases)
    ids = root_ids + list(range(first, len(vertices)))
    rows = len(ids) // count - 1
    for row in range(rows):
        for col in range(count):
            nxt = (col + 1) % count
            face = tuple(ids[i] for i in (row * count + col, (row+1) * count + col,
                                          (row+1) * count + nxt, row * count + nxt))
            coords = ((col/count, row/rows), (col/count, (row+1)/rows),
                      ((col+1)/count, (row+1)/rows), ((col+1)/count, row/rows))
            faces.append(face if side > 0 else face[::-1])
            uvs.append(coords if side > 0 else coords[::-1])
    return ids


def ray_patch(tree, y, z, offset):
    point, normal = front_x(tree, y, z)
    if point is None or point.x < .06:
        raise ValueError(f"Cannot lay the breast facing at Y={y:.5f}, Z={z:.5f}")
    return point + normal * offset


def front_facing(group, tree, scarlet, lining, gold):
    def xy(u, v):
        t = u * 2 - 1
        width = mix(.0375, .094, v**1.04)
        z = mix(.597, .8031 - .016 * abs(t)**2.8 + .0040 * abs(t), v)
        return width * t, z

    def sample(u, v):
        return ray_patch(tree, *xy(u, v), .00135)

    facing = patch(group, "Tunic | Scarlet breast facing", sample, 32, 32, (scarlet, lining))
    thicken(facing, .00082, 1)
    for u in (.0, 1.0):
        points = [sample(u, j / 75) + Vector((.00035, 0, 0)) for j in range(76)]
        tube(group, "Tunic | Breast facing piping", points, .00052, gold)
    tube(group, "Tunic | Upper breast piping",
         [sample(j/96, 1) + Vector((.0004, 0, 0)) for j in range(97)], .00050, gold)
    return xy


def make_collar(group, skin, cloth, scarlet, lining, gold):
    def sample(u, v, additional=0.0):
        # The front ends flare apart slightly below the beard.
        gap = mix(.020, .077, v)
        theta = gap + (TAU - 2*gap) * u
        lower = collar_base_height(theta) - .0006
        front_relief = (.5 + .5*math.cos(theta))**2
        upper = .850 - .008 * math.cos(theta) - .00525 * front_relief
        z = mix(lower, upper, v)
        # Leave a little more room where the jaw drops on the open vowel.
        ease = .0011 * front_relief * smooth((v-.56)/.44)
        p = neck_radius(skin, theta, z, mix(.0062, .0045, v) + ease + additional)
        return ease_over_body(skin, p, .0037 + additional)

    collar = patch(group, "Tunic | Scarlet standing collar", sample, 72, 16, (scarlet, lining))
    thicken(collar, .00175, 1)
    underlap = patch(
        group, "Tunic | Collar underlap",
        lambda u, v: neck_radius(skin, (u-.5)*.28, .807 + .030*v, .0034),
        7, 12, (cloth,),
    )
    thicken(underlap, .00065)
    tube(group, "Tunic | Collar braid",
         [sample(u/114, .035, .0004) for u in range(115)] +
         [sample(1, v/24, .0004) for v in range(1, 25)] +
         [sample(u/114, .982, .0004) for u in reversed(range(114))] +
         [sample(0, v/24, .0004) for v in reversed(range(1, 24))],
         .00068, gold, cyclic=True)
    return sample


def make_cuff(group, body, side, scarlet, lining, gold):
    label = "L" if side > 0 else "R"

    def sample(u, v, additional=0.0):
        height = mix(.5171, .558, v)
        theta = u * TAU
        build = .0024 + .0010 * math.cos(.6 * math.pi * v)
        return ease_over_body(body, sleeve_point(theta, height, side, build + additional), .0050 + additional)

    cuff = patch(group, f"Tunic | Scarlet cuff.{label}", sample, 56, 16, (scarlet, lining), invert=side < 0)
    # Weld the repeated UV seam before lining closes the two open rims.
    seam = cuff.modifiers.new("Continuous cuff", "WELD")
    seam.merge_threshold = .00001
    thicken(cuff, .00165, 1)
    for v in (.035, .952):
        tube(group, f"Tunic | Cuff braid.{label}", [sample(i/96, v, .0004) for i in range(96)],
             .00062, gold, cyclic=True)
    return sample


def embroidered_sprigs(group, name, surface, ornaments, gold, thread):
    """Lay stylized embroidered oak foliage onto the fitted cloth panels."""
    vertices, faces, paths, veins = [], [], [], []

    def point(u, v, lift):
        return surface(u % 1.0, v, lift)

    def leaf(origin, du, dv, width):
        u, v = origin
        # Work in a local leaf frame. Lobes are low and broad, like the gilt
        # leaves on the portrait rather than a smooth printed silhouette.
        cross_u, cross_v = -dv * .083, du / .083
        first = len(vertices)
        for j in range(11):
            t = j / 10
            w = max(.025, math.sin(math.pi*t)**.80) * (.82 + .18*math.cos(TAU*3.2*t))
            for lane in (-1, 0, 1):
                vertices.append(point(u+du*t+lane*w*width*cross_u,
                                      v+dv*t+lane*w*width*cross_v, .00048 if lane == 0 else .00024))
        for j in range(10):
            for k in range(2):
                a = first + 3*j + k
                faces.append((a, a+1, a+4, a+3))
        veins.append(([point(u+du*t/7, v+dv*t/7, .00050) for t in range(1, 7)], False))

    for start_u, direction, span, span_v, start_v in ornaments:
        def stem(t):
            return start_u + direction*span*t, start_v + span_v*t + .055*math.sin(math.pi*t)

        paths.append(([point(*stem(t/30), .00037) for t in range(31)], False))
        for t, offset_uv in (
            (.06, (-.011, .265)), (.11, (.036, -.065)),
            (.29, (-.006, .293)), (.35, (.034, -.083)),
            (.53, (.002, .249)), (.56, (.029, -.097)),
            (.75, (.012, .139)), (.78, (.027, -.070)),
        ):
            leaf(stem(t), offset_uv[0]*direction, offset_uv[1], .37)
        leaf(stem(.96), .029*direction, .089, .31)
    mesh_object(group, f"Tunic | {name} leaves", vertices, faces, (gold,))
    stitched_paths(group, f"Tunic | {name} stems", paths, .00035, gold)
    stitched_paths(group, f"Tunic | {name} leaf veins", veins, .000108, thread)


def make_buttons(group, tree, panel, brass, field, crest):
    """Model spun brass buttons with the raised centres legible at portrait scale."""
    vertices, faces, material_ids = [], [], []
    relief = []
    profile = ((.79, -.00018), (.96, .0001), (1., .00062), (.94, .00118),
               (.78, .00155), (.69, .00137), (.44, .00168), (.017, .00190))
    sides = 32

    for row in range(8):
        v = .955 - .122*row
        for u in (.108, .892):
            y, z = panel(u, v)
            center, normal = front_x(tree, y, z)
            center += .00144*normal
            axis_u = Vector((0, 0, 1)).cross(normal).normalized()
            axis_v = normal.cross(axis_u)
            button_radius = .00535 if row < 5 else .00505

            def p(x, y, depth):
                return center + button_radius*(x*axis_u + y*axis_v) + depth*normal

            first = len(vertices)
            for radius, depth in profile:
                for i in range(sides):
                    angle = TAU*i/sides
                    vertices.append(p(radius*math.cos(angle), radius*math.sin(angle), depth))
            for ring in range(len(profile)-1):
                for side in range(sides):
                    i, j = first + ring*sides + side, first + ring*sides + (side+1)%sides
                    faces.append((i, j, j+sides, i+sides))
                    material_ids.append(int(ring in (5, 6)))
            faces.append(tuple(range(first + (len(profile)-1)*sides, first + len(profile)*sides)))
            material_ids.append(1)

            for i in range(8):
                angle = TAU*i/8
                radial = Vector((math.cos(angle), math.sin(angle)))
                tangent = Vector((-radial.y, radial.x))
                coords = [.10*radial, .27*radial+.040*tangent, .48*radial+.064*tangent,
                          .59*radial+.019*tangent, .46*radial-.064*tangent, .25*radial-.04*tangent]
                relief.append(([p(x, y, .00202) for x, y in coords], True))
    obj = mesh_object(group, "Tunic | Turned gilt buttons", vertices, faces, (brass, field))
    for face, material_id in zip(obj.data.polygons, material_ids):
        face.material_index = material_id
    stitched_paths(group, "Tunic | Button relief", relief, .000205, crest)


def seam_finishing(group, tree, hem, gold, cloth):
    """Continue the closure down the real front slit and mark the back panels."""
    for side, edge in zip((1, -1), hem):
        samples = []
        for a, b in zip(edge, edge[1:]):
            for step in range(9):
                p = mix(a, b, step/9)
                point, normal = front_x(tree, p.y + side*.00082, p.z+.0025)
                if point and point.x > .076:
                    samples.append(point + .00023*normal)
        if side > 0:
            for step in range(10):
                z = mix(edge[-1].z, .599, step/9)
                samples.append(ray_patch(tree, .00082, z, .00023))
        else:
            samples = [p for p in samples if p.z < .484]
        tube(group, "Tunic | Centre opening braid", samples, .00059 if side > 0 else .00036, gold)

    def back_point(y, z):
        p, n, _, _ = tree.ray_cast(Vector((-.24, y, z)), Vector((1, 0, 0)), .4)
        return p + .00012*n

    side_seams = []
    for side in (-1, 1):
        points = []
        for i in range(85):
            t = i/84
            z = mix(.390, .764, t)
            y = .046 + .017*smooth((.61-z)/.22) + .030*smooth((z-.61)/.154)
            points.append(back_point(side*y, z))
        side_seams.append((points, False))
    side_seams.append(([back_point(0, mix(.489, .837, t/86)) for t in range(87)], False))
    stitched_paths(group, "Tunic | Back panel seams", side_seams, .00028, cloth)


def review(scene, group, output, body, underlay):
    output.mkdir(parents=True, exist_ok=True)
    companions = []
    if underlay:
        with bpy.data.libraries.load(str(underlay.resolve(strict=True)), link=False) as (_, requested):
            requested.collections = ["Lower dress"]
        lower = requested.collections[0]
        scene.collection.children.link(lower)
        companions = [obj for obj in lower.all_objects if obj.name.startswith("Trousers")]
    bpy.context.view_layer.update()
    tree = surface_tree(body)
    layers = {obj.name: surface_tree(obj) for obj in companions}
    audit = {}
    for obj in group.all_objects:
        world = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = world.to_mesh()
        mesh.calc_loop_triangles()
        poly = [tuple(t.vertices) for t in mesh.loop_triangles]
        shell = BVHTree.FromPolygons([v.co for v in mesh.vertices], poly, all_triangles=True)
        audit[obj.name] = {
            "vertices": len(mesh.vertices),
            "faces": len(mesh.polygons),
            "body_intersections": len(tree.overlap(shell)),
        }
        if obj.name == "Tunic | Broadcloth body":
            audit[obj.name]["self_intersections"] = sum(
                i < j and not set(poly[i]).intersection(poly[j])
                for i, j in shell.overlap(shell)
            )
        if layers:
            audit[obj.name]["trouser_intersections"] = sum(len(other.overlap(shell)) for other in layers.values())
        world.to_mesh_clear()
    (output / "fit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    camera = scene.camera
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 10
    scene.cycles.use_denoising = True
    camera.data.type = "ORTHO"
    camera.data.sensor_fit = "VERTICAL"
    for name, azimuth, elevation, center, scale, width, height in (
        ("front", 0, 1, (.038, 0, .683), .685, 630, 840),
        ("left", 90, 0, (.038, 0, .683), .685, 630, 840),
        ("right", -90, 0, (.038, 0, .683), .685, 630, 840),
        ("back", 179, 1, (.038, 0, .683), .685, 630, 840),
        ("portrayed", -19, 1, (.038, 0, .749), .535, 730, 840),
        ("collar", -23, -7, (.054, 0, .813), .164, 810, 620),
        ("hem", -24, -14, (.039, 0, .480), .355, 630, 630),
    ):
        az, el = math.radians(azimuth), math.radians(elevation)
        ray = Vector((math.cos(az)*math.cos(el), math.sin(az)*math.cos(el), math.sin(el)))
        camera.location = Vector(center) + 1.85 * ray
        camera.rotation_euler = (-ray).to_track_quat("-Z", "Y").to_euler()
        camera.data.ortho_scale = scale
        scene.render.resolution_x, scene.render.resolution_y = width, height
        scene.render.filepath = str(output / f"{name}.png")
        bpy.ops.render.render(write_still=True)


def write_library(group, path):
    """Save a standalone file that opens on the garment and supports Append."""
    path.parent.mkdir(exist_ok=True, parents=True)
    group.asset_mark()
    group.asset_data.description = "Editable dress tunic fitted to the Alexander II anatomical foundation"
    with tempfile.TemporaryDirectory(dir=path.parent, prefix="tunic-data-") as temporary:
        transfer = str(Path(temporary) / "collection.blend")
        bpy.data.libraries.write(transfer, {group}, fake_user=True, compress=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        with bpy.data.libraries.load(transfer, link=False) as (_, requested):
            requested.collections = ["Tunic"]
        scene = bpy.context.scene
        scene.name = "TUNIC"
        scene.collection.children.link(requested.collections[0])
        view_direction = Vector((1, -.22, .04))
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type != "VIEW_3D":
                    continue
                space = area.spaces.active
                space.clip_start = .002
                space.shading.color_type = "MATERIAL"
                space.overlay.show_floor = space.overlay.show_axis_x = space.overlay.show_axis_y = False
                view = space.region_3d
                view.view_perspective = "ORTHO"
                view.view_rotation = view_direction.to_track_quat("Z", "Y")
                view.view_location = (0, 0, .615)
                view.view_distance = .81
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--output", type=Path, default=BUILD / "tunic.blend")
    args.add_argument("--review", type=Path)
    args.add_argument("--underlay", type=Path, help="Lower dress library to append to the fitting renders")
    options = args.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    body = scene.objects["Alexander II | Body"]
    skin = surface_tree(body)
    group = bpy.data.collections.new("Tunic")
    group["source"] = "1860s Preobrazhensky dress; approved uniform turnaround and I. A. Tyurin costume details"
    group["fit"] = "+X forward / +Y anatomical left / +Z up; reference height 1"
    cloth = material("Tunic | Dark green broadcloth", ("202d24", "344035"), .86, sheen=.23, grain=.00020)
    red = material("Tunic | Scarlet cloth", ("871a19", "a02d22"), .78, sheen=.14, grain=.00014)
    lining = material("Tunic | Madder lining", ("4a1515",), .79, sheen=.09)
    gold = material("Tunic | Gilt braid", ("966027", "daad57"), .56, metallic=.60, grain=.00008)
    thread = material("Tunic | Gold embroidery highlights", ("ba8842", "f0c873"), .51, metallic=.58)
    brass = material("Tunic | Button rim", ("cb913b",), .30, metallic=.80)
    field = material("Tunic | Button centre", ("835626",), .48, metallic=.75)

    scene.collection.children.link(group)
    torso, skirt_front = make_trunk(group, skin, (cloth, lining))
    ease_after_smoothing(torso, skin)
    bpy.context.view_layer.update()
    torso_surface = surface_tree(torso)
    turn = thicken(torso, .00160, 1)
    turn.vertex_group = "Armscye lining ease"
    turn.thickness_vertex_group = .11
    panel = front_facing(group, torso_surface, red, lining, gold)
    make_buttons(group, torso_surface, panel, brass, field, thread)
    seam_finishing(group, torso_surface, skirt_front, gold, cloth)
    collar = make_collar(group, skin, cloth, red, lining, gold)
    embroidered_sprigs(
        group, "Collar embroidery", collar,
        ((.032, 1, .105, .235, .25), (.968, -1, .105, .235, .25),
         (.277, -1, .100, .200, .27), (.723, 1, .100, .200, .27),
         (.298, 1, .102, .215, .25), (.702, -1, .102, .215, .25),
         (.496, -1, .063, .160, .31), (.504, 1, .063, .160, .31)),
        gold, thread,
    )
    for side in (-1, 1):
        cuff = make_cuff(group, skin, side, red, lining, gold)
        embroidered_sprigs(
            group, f"Cuff embroidery.{('L' if side > 0 else 'R')}", cuff,
            tuple((.04 + i*.20, 1, .132, .30, .23) for i in range(5)),
            gold, thread,
        )
    if options.review:
        review(scene, group, options.review.resolve(), body, options.underlay)
    write_library(group, options.output.resolve())


if __name__ == "__main__":
    main()
