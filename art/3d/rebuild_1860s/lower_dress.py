"""Tailor wool trousers and leather boots to the 1860s foundation in its A-pose.

Run in background Blender with alexander_foundation.blend open. The output
is a self-contained Lower dress collection with no dependency on the body.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from body_build import profile


BUILD = Path(__file__).resolve().parents[2] / "build/rebuild-1860s"
COUNT = 64
QUARTER = COUNT // 4
HALF = COUNT // 2
ANGLE = math.tau / COUNT

# z, longitudinal centre and anatomical lateral centre, front and rear ease
# radii and the half-width. Geometry is also eased over the evaluated body.
TROUSER = (
    (.038, .007, .074, .046, .039, .027),
    (.055, -.001, .074, .040, .036, .026),
    (.080, -.001, .073, .032, .034, .026),
    (.112, .001, .072, .036, .034, .029),
    (.150, .005, .071, .042, .039, .034),
    (.198, .004, .070, .046, .046, .043),
    (.230, .006, .070, .047, .043, .042),
    (.270, .013, .067, .056, .040, .042),
    (.310, .023, .061, .059, .039, .043),
    (.350, .028, .054, .064, .050, .045),
    (.385, .034, .054, .065, .059, .051),
    (.428, .041, .053, .066, .062, .056),
)

WAIST = (
    (.483, .036, .116, -.043, .111),
    (.503, .036, .115, -.043, .105),
    (.522, .038, .117, -.043, .101),
    (.546, .045, .120, -.037, .098),
    (.568, .051, .122, -.027, .092),
    (.590, .053, .123, -.019, .087),
    (.608, .054, .122, -.016, .085),
)

# Shaft and vamp sections. The long low forefoot becomes an ankle above the
# instep. y is measured on the anatomical left and mirrored for the right.
BOOT = (
    (.007, .044, .080, .081, .077, .029),
    (.012, .042, .080, .082, .075, .028),
    (.017, .037, .079, .081, .071, .026),
    (.022, .024, .077, .081, .057, .025),
    (.029, .015, .075, .062, .048, .023),
    (.038, .006, .074, .050, .038, .023),
    (.049, .000, .074, .037, .031, .023),
    (.064, -.001, .072, .030, .028, .022),
    (.089, -.001, .071, .024, .025, .021),
    (.130, .002, .070, .033, .028, .027),
    (.177, .003, .071, .039, .038, .033),
    (.212, .004, .070, .041, .041, .036),
)


def profiles(table):
    heights, *columns = zip(*table)
    return [profile(tuple(zip(heights, values))) for values in columns]


def eased_radius(tree, center, direction, radius, allowance):
    surface, _, _, distance = tree.ray_cast(center, direction, .18)
    return max(radius, distance + allowance) if surface is not None else radius


def section(tree, values, theta, side, allowance, power=1.0):
    z, x, y, front, back, width = values
    center = Vector((x, side * y, z))
    u, v = math.cos(theta), math.sin(theta)
    dx = math.copysign(abs(u) ** power, u) * (front if u > 0 else back)
    dy = side * math.copysign(abs(v) ** power, v) * width
    offset = Vector((dx, dy, 0))
    direction = offset.normalized()
    return center + direction * eased_radius(tree, center, direction, offset.length, allowance)


def near_angle(theta, center, width):
    delta = math.remainder(theta - center, math.tau)
    return math.exp(-(delta / width) ** 2)


def ridge(z, center, width):
    return math.exp(-((z - center) / width) ** 2)


def cloth_folds(z, theta, side):
    """Long grain, bent knee and three irregular breaks above the boot."""
    a = theta + side * .12
    radial = .0020 * near_angle(a, 0, .26) * ridge(z, .297, .166)
    radial += .0015 * near_angle(a, math.pi, .33) * ridge(z, .185, .124)
    radial -= .0012 * near_angle(theta, math.pi / 2, .12)
    radial += (.0055 * ridge(z, .063 + .006 * math.sin(a), .008)
               - .0018 * ridge(z, .078 + .007 * math.sin(a), .008)
               + .0042 * ridge(z, .098 - .014 * math.sin(a), .012)) * near_angle(a, .05, .85)
    radial += (.0040 * ridge(z, .054 + .010 * math.sin(a), .009)
               + .0028 * ridge(z, .082 - .006 * math.sin(a), .010)) * near_angle(a, 3.2, .89)
    radial += (.0040 * ridge(z, .212 + .020 * math.sin(a), .012)
               - .0018 * ridge(z, .232 + .018 * math.sin(a), .011)) * near_angle(a, 3.35, .99)
    radial += (.0033 * ridge(z, .249 + .019 * math.sin(a), .011)
               - .0018 * ridge(z, .266 + .023 * math.sin(a), .010)) * near_angle(a, -.26, .83)
    radial += .0013 * math.sin(4 * a + .8 * math.sin(29 * z)) * ridge(z, .254, .218)
    return radial


def mesh_object(collection, name, vertices, faces, materials, indices=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    for material in materials:
        mesh.materials.append(material)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
        if indices is not None:
            polygon.material_index = indices[polygon.index]
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    return obj


def connect(faces, lower, upper):
    for i in range(len(lower)):
        j = (i + 1) % len(lower)
        faces.append((lower[i], lower[j], upper[j], upper[i]))


def subdivide(obj, level):
    modifier = obj.modifiers.new("Smooth tailoring", "SUBSURF")
    modifier.levels = modifier.render_levels = level


def trousers(collection, tree, boots_by_side, wool, piping):
    leg_profile = profiles(TROUSER)
    waist_profile = profiles(WAIST)
    heights = [.039, .040] + [.044 + i * .0044 for i in range(88)]
    vertices, faces, outer_columns = [], [], {}

    def add_ring(points):
        ids = list(range(len(vertices), len(vertices) + len(points)))
        vertices.extend(points)
        return ids

    def ease_fly(point):
        if point.x > .062:
            skin, _, _, _ = tree.ray_cast(Vector((.149, point.y, point.z)), Vector((-1, 0, 0)), .090)
            if skin is not None:
                point.x = max(point.x, skin.x + .0055)
        return point

    leg_ends = {}
    for side in (1, -1):
        previous = None
        outer_columns[side] = []
        for z in heights:
            x, y, front, back, width = (f(z) for f in leg_profile)
            ring = []
            for i in range(COUNT):
                theta = i * ANGLE
                radial = cloth_folds(z, theta, side)
                point = section(tree, (z, x, y, front + radial, back + radial, width + radial),
                                theta, side, .0055 if z > .069 else .0065)
                # The front of the hem bears on the vamp; the sides and
                # back hang lower and remain round rather than pinched.
                point.z += .005 * near_angle(theta, 0, .93) * ridge(z, .039, .015)
                if point.z < BOOT[-1][0]:
                    center = Vector((x, side * y, point.z))
                    offset = point - center
                    direction = offset.normalized()
                    allowance = .003 + .0017 * ridge(point.z, .043, .010)
                    point = center + direction * eased_radius(boots_by_side[side], center, direction,
                                                               offset.length, allowance)
                point.y = side * max(.002, side * point.y)
                ring.append(point)
            current = add_ring(ring)
            if previous:
                connect(faces, previous, current)
            previous = current
            outer_columns[side].append(current[QUARTER])
        leg_ends[side] = previous

    crotch = []
    for i in range(HALF + 1):
        theta = i * ANGLE
        x = .036 + math.cos(theta) * (.080 if i < QUARTER else .078)
        z = .483 - .039 * math.sin(theta) ** .85
        lower_skin, _, _, _ = tree.ray_cast(Vector((x, 0, .440)), Vector((0, 0, 1)), .058)
        if lower_skin is not None:
            z = min(z, lower_skin.z - .004)
        crotch.append(len(vertices))
        vertices.append(Vector((x, 0, z)))

    hip_ring = {}
    for side in (1, -1):
        arc = [(.036 + math.cos(i * ANGLE) * (.080 if i < QUARTER else .078),
                 side * .110 * math.sin(i * ANGLE),
                 .483 - .019 * math.sin(i * ANGLE) ** 2) for i in range(1, HALF)]
        hip_ring[side] = [crotch[0], *add_ring([ease_fly(Vector(p)) for p in arc]), *crotch[:0:-1]]
        outer_columns[side].append(hip_ring[side][QUARTER])
        # Intermediate quad rings spread the fly and seat across the fork.
        previous = leg_ends[side]
        for t in (.23, .46, .70, .88):
            points = [ease_fly(vertices[a].lerp(vertices[b], t))
                      for a, b in zip(leg_ends[side], hip_ring[side])]
            current = add_ring(points)
            connect(faces, previous, current)
            previous = current
            outer_columns[side].insert(-1, current[QUARTER])
        connect(faces, previous, hip_ring[side])

    previous = hip_ring[1][:HALF + 1] + hip_ring[-1][HALF - 1:0:-1]
    for z in (.493, .503, .514, .525, .537, .548, .560, .572, .584, .597, .606, .608):
        x, front, back, width = (f(z) for f in waist_profile)
        points = [section(tree, (z, x, 0, front - x, x - back, width), i * ANGLE, 1, .0038)
                  for i in range(COUNT)]
        current = add_ring(points)
        connect(faces, previous, current)
        previous = current
        outer_columns[1].append(current[QUARTER])
        outer_columns[-1].append(current[-QUARTER])

    obj = mesh_object(collection, "Trousers | Dark green broadcloth", vertices, faces, [wool])
    # Open sewn edges receive cloth thickness and become closed volumes.
    subdivide(obj, 1)
    shell = obj.modifiers.new("Turned wool hems", "SOLIDIFY")
    shell.thickness = .00105

    # Derive the centre of the scarlet cord from the actual subdivided seam.
    graph = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(obj, graph)
    for side, label in ((1, "L"), (-1, "R")):
        name = f"Trousers | Scarlet outseam.{label}"
        outward = Vector((0, side, 0))
        centers = []
        for i in outer_columns[side][1:-1]:
            point = vertices[i]
            hit, _, _, _ = tree.ray_cast(point + .018 * outward, -outward, .036)
            centers.append(hit + .00023 * outward if hit is not None else point)
        cord_points, cord_faces = [], []
        tube = 8
        for row, center in enumerate(centers):
            tangent = (centers[min(row + 1, len(centers) - 1)] - centers[max(row - 1, 0)]).normalized()
            across = outward.cross(tangent).normalized()
            normal = tangent.cross(across)
            cord_points.extend(center + .00069 * (math.cos(a * math.tau / tube) * normal
                                                  + math.sin(a * math.tau / tube) * across)
                               for a in range(tube))
            if row:
                connect(cord_faces, list(range((row - 1) * tube, row * tube)),
                        list(range(row * tube, (row + 1) * tube)))
        cord_faces.extend((tuple(reversed(range(tube))),
                           tuple(range(len(cord_points) - tube, len(cord_points)))))
        cord = mesh_object(collection, name, cord_points, cord_faces, [piping])
        subdivide(cord, 1)
    return obj


def boots(collection, tree, leather, welt, outsole):
    boots = {}
    for side, label in ((1, "L"), (-1, "R")):
        vertices, faces, indices = [], [], []
        previous = None
        for step, row in enumerate(BOOT):
            z, x, y, front, back, width = row
            ring = [section(tree, row, a * ANGLE, side, .004 if z < .05 else .0023, .76)
                    for a in range(COUNT)]
            # Broaden the toe box, narrow the waist of the last and leave a
            # continuous, slightly asymmetrical sweep to the heel.
            for i, point in enumerate(ring):
                theta = i * ANGLE
                if z <= .022:
                    point.y += side * (-.0038 * math.cos(theta)
                                       + .0028 * math.sin(theta) * near_angle(theta, .2, 1.15))
                    point.y += side * (.0045 * near_angle(theta, 1.05, .45)
                                       * ridge(point.x, .080, .025))
                if .030 < z < .075:
                    point.x += .0014 * math.cos(theta) * math.sin(260 * z) * near_angle(theta, 0, .9)
            if step == 0:
                # Bottom sole lip, sole edge, welt, then the sprung upper.
                heel_line = x - .020
                for offset, level in ((.0011, -.0053), (.0024, -.0045), (.0024, .0015), (.0011, .0036)):
                    current = []
                    for point in ring:
                        radial = Vector((point.x - x, point.y - side * y, 0)).normalized()
                        arch = .0026 * ridge(point.x, heel_line + .011, .017)
                        heel_lift = .0038 * (1 - math.tanh((point.x - heel_line) / .009)) / 2
                        toe_lift = max(0, point.x - .106) * .13
                        current.append(len(vertices))
                        drafted = point + offset * radial
                        drafted.z = level + arch + heel_lift + toe_lift
                        vertices.append(drafted)
                    if previous is None:
                        faces.append(tuple(reversed(current)))
                        indices.append(2)
                    else:
                        connect(faces, previous, current)
                        indices.extend([2 if level < .003 else 1] * COUNT)
                    previous = current
            current = list(range(len(vertices), len(vertices) + COUNT))
            vertices.extend(ring)
            connect(faces, previous, current)
            indices.extend([1 if step == 0 else 0] * COUNT)
            previous = current
        obj = mesh_object(collection, f"Boot | Calfskin and welt.{label}", vertices, faces,
                          [leather, welt, outsole], indices)
        subdivide(obj, 1)
        shell = obj.modifiers.new("Leather lining", "SOLIDIFY")
        shell.thickness = .00072
        boots[side] = obj

        # Stacked heel under the leather sole. A squared breast begins just
        # behind the waist and the broad heel curve matches the last.
        vertices, faces = [], []
        for z, scale in ((-.0053, .91), (-.0047, 1), (-.0012, 1), (-.0005, .93)):
            for i in range(32):
                theta = i * math.tau / 32
                u, v = math.cos(theta), math.sin(theta)
                x = -.006 + scale * math.copysign(abs(u) ** .62, u) * (.0275 if u > 0 else .0280)
                y = side * (.081 + scale * .0248 * math.copysign(abs(v) ** .81, v))
                vertices.append((x, y, z))
        faces.append(tuple(reversed(range(32))))
        for row in range(3):
            connect(faces, list(range(row * 32, (row + 1) * 32)), list(range((row + 1) * 32, (row + 2) * 32)))
        faces.append(tuple(range(96, 128)))
        heel = mesh_object(collection, f"Boot | Stacked heel.{label}", vertices, faces, [outsole])
        subdivide(heel, 1)
    return boots


def material(name, hex_color, roughness, sheen=0, scale=0, relief=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    rgb = tuple(c / 3294.6 if c <= 10 else ((c / 255 + .055) / 1.055) ** 2.4
                for c in bytes.fromhex(hex_color))
    mat.diffuse_color = (*rgb, 1)
    tree = mat.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = mat.diffuse_color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Sheen Weight"].default_value = sheen
    if scale:
        coords = tree.nodes.new("ShaderNodeTexCoord")
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = 2
        bump = tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = .23
        bump.inputs["Distance"].default_value = relief
        tree.links.new(coords.outputs["Object"], noise.inputs["Vector"])
        tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def audit(tree, collection, trousers_obj, boots_by_side):
    graph = bpy.context.evaluated_depsgraph_get()
    result = {}
    for obj in collection.objects:
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        bm = bmesh.new()
        bm.from_mesh(mesh)
        own_tree = BVHTree.FromBMesh(bm)
        area = [f.calc_area() for f in bm.faces]
        pairs = own_tree.overlap(tree)
        bm.faces.ensure_lookup_table()
        result[obj.name] = {
            "faces": len(mesh.polygons),
            "edges_with_more_than_two_faces": sum(len(e.link_faces) > 2 for e in bm.edges),
            "boundary_edges": sum(e.is_boundary for e in bm.edges),
            "degenerate_faces": sum(a < 1e-14 for a in area),
            "body_clash_faces": len({a for a, _ in pairs}),
            "visible_body_clash_faces": len({a for a, _ in pairs if bm.faces[a].calc_center_median().z < .385}),
        }
        if pairs:
            locations = [bm.faces[a].calc_center_median() for a, _ in pairs]
            result[obj.name]["body_clash_bounds"] = [[min(p[i] for p in locations), max(p[i] for p in locations)]
                                                    for i in range(3)]
        if obj == trousers_obj:
            for side, boot in boots_by_side.items():
                clashes = own_tree.overlap(boot)
                result[obj.name][f"shaft_clash_faces_{side}"] = len({a for a, _ in clashes})
                if clashes:
                    locations = [bm.faces[a].calc_center_median() for a, _ in clashes]
                    result[obj.name][f"shaft_clash_bounds_{side}"] = [[min(p[i] for p in locations),
                                                                      max(p[i] for p in locations)] for i in range(3)]
        bm.free()
        evaluated.to_mesh_clear()
    return result


def render(scene, path):
    scene.render.resolution_x, scene.render.resolution_y = 480, 640
    scene.cycles.samples = 12
    scene.cycles.device = "CPU"
    camera = scene.camera
    camera.data.ortho_scale = .49
    focus = Vector((.025, 0, .198))
    for name, angle, elevation in (("front", 0, 0), ("right", -90, 0), ("back", 180, 0),
                                    ("left", 90, 0), ("three-quarter", -36, 7), ("soles", -35, -22)):
        radians = math.radians(angle)
        camera.location = focus + Vector((1.2 * math.cos(radians), 1.2 * math.sin(radians),
                                          1.2 * math.tan(math.radians(elevation))))
        camera.rotation_euler = (focus - camera.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(path / f"lower-{name}.png")
        bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=BUILD / "lower-dress.blend")
    parser.add_argument("--review", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    body = scene.objects["Alexander II | Body"]
    graph = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(body, graph)
    collection = bpy.data.collections.new("Lower dress")
    scene.collection.children.link(collection)
    wool = material("Lower dress | Dark green broadcloth", "252d25", .85, .23, 690, .00012)
    piping = material("Lower dress | Scarlet wool", "973d30", .72, .26, 670, .00007)
    leather = material("Lower dress | Black calfskin", "22201f", .43, scale=590, relief=.00008)
    welt = material("Lower dress | Burnished welt", "211918", .45)
    outsole = material("Lower dress | Stacked black leather", "191615", .62)
    boot_objects = boots(collection, tree, leather, welt, outsole)
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    boot_trees = {side: BVHTree.FromObject(boot, graph) for side, boot in boot_objects.items()}
    trousers_obj = trousers(collection, tree, boot_trees, wool, piping)
    bpy.context.view_layer.update()
    diagnostics = audit(tree, collection, trousers_obj, boot_trees)
    print(json.dumps(diagnostics, indent=2))

    output = args.output.resolve()
    if output == Path(bpy.data.filepath).resolve():
        raise ValueError("Use a separate path for the append library")
    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(output), {collection}, fake_user=True, compress=True)
    if args.review:
        path = args.review.resolve()
        path.mkdir(parents=True, exist_ok=True)
        (path / "geometry.json").write_text(json.dumps(diagnostics, indent=2), encoding="utf-8")
        render(scene, path)


if __name__ == "__main__":
    main()
