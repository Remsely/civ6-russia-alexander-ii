"""Build the Alexander II moustache and side whiskers on the current portrait.

Run in Blender 4.5 against alexander_foundation.blend. Each spline is an
editable strand with its own root, taper and colour. The standalone library
contains only the groom and can be appended as the Whiskers collection.
"""

import argparse
from bisect import bisect_right
from math import cos, exp, sin, sqrt, tau
from pathlib import Path
from random import Random
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


# Pixel coordinates follow the registered head planes. Rows use the frontal
# registration uniformly so the two sets of locks join at the same height.
FRONT_PIXEL = .249773115 / 724
PROFILE_PIXEL = .245332718 / 724
FRONT_CENTER_Z = .891672969
PROFILE_CENTER_X = .044
BODY = "Alexander II | Body"

# (start distance from midline, successive frontal points as (distance, row)).
# The shortest medial locks make the rounded part. Only the outer half of the
# root field supplies the longer ends that ride over the side whiskers.
MOUSTACHE_FLOW = (
    (.4, ((.4, 355), (1.5, 361), (2, 371), (4.5, 381), (10, 388), (16, 389))),
    (6,  ((6, 354), (8, 361), (11, 371), (20, 385), (32, 394), (42, 391))),
    (13, ((13, 354), (17, 358), (22, 370), (35, 388), (47, 398), (57, 396))),
    (23, ((23, 355), (29, 360), (35, 374), (47, 392), (60, 402), (71, 402))),
    (34, ((34, 357), (40, 365), (48, 381), (59, 397), (75, 409), (87, 412))),
    (44, ((44, 362), (50, 371), (58, 387), (72, 406), (92, 418), (110, 415))),
    (54, ((54, 368), (60, 376), (69, 393), (84, 414), (105, 421), (125, 410))),
    (66, ((66, 378), (73, 388), (84, 404), (100, 419), (122, 416), (134, 394))),
    (75, ((75, 387), (82, 395), (94, 410), (111, 418), (131, 409), (134, 389))),
)
MOUSTACHE_DEPTH = ((0, .1022), (17, .1027), (31, .0998), (47, .0966),
                    (66, .092), (79, .087), (93, .0835), (106, .079),
                    (119, .0756), (132, .074), (141, .074))

# Roots traced in profile, ahead of the ear, with a feathered cheek edge.
# (row, back boundary, front boundary). Long curls extend past these roots.
SIDEBURN_EDGE = (
    (236, 230, 252), (254, 232, 263), (273, 234, 271), (296, 234, 276),
    (319, 236, 285), (338, 237, 298), (357, 237, 317), (375, 237, 340),
    (392, 235, 359), (412, 240, 370), (427, 250, 370), (440, 268, 365),
    (449, 288, 357), (454, 311, 343),
)

# (profile pixel, row, direction forward, direction down, length, curl, loft).
# Overlapping locks of different dimensions avoid a row of matching ringlets.
SIDEBURN_LOCKS = (
    (242, 247,  2, 9, 18, 3.4, 2.5), (247, 263,  2, 9, 21, 4.0, 3.0),
    (240, 278, -1, 9, 17, 3.1, 3.0), (252, 285,  1, 9, 21, 4.5, 3.4),
    (245, 300,  1, 9, 22, 4.2, 3.2), (255, 309,  2, 8, 20, 5.3, 3.7),
    (239, 321, -1, 9, 23, 5.8, 3.7), (252, 329,  4, 9, 22, 6.8, 4.2),
    (260, 339,  5, 8, 21, 6.5, 4.6), (241, 346, -1, 9, 23, 6.0, 4.3),
    (255, 352,  5, 8, 23, 7.6, 5.0), (274, 358,  6, 7, 20, 6.6, 5.2),
    (251, 365,  3, 9, 24, 7.3, 5.7), (266, 374,  5, 8, 27, 7.2, 5.9),
    (286, 374,  6, 7, 24, 6.3, 5.1), (308, 379,  7, 6, 24, 7.8, 5.4),
    (252, 385,  2, 9, 25, 8.6, 5.7), (276, 388,  6, 7, 27, 8.5, 6.9),
    (297, 392,  5, 8, 28, 7.8, 6.6), (326, 395,  5, 8, 27, 8.8, 6.7),
    (342, 401,  3, 9, 20, 5.3, 6.8), (268, 404,  7, 8, 26, 8.9, 6.7),
    (287, 411,  7, 6, 26, 8.0, 7.7), (312, 415,  7, 6, 27, 8.3, 7.8),
    (334, 424,  3, 9, 25, 8.5, 7.4), (352, 419, -1, 9, 20, 6.0, 6.5),
    (289, 429,  8, 5, 25, 6.7, 6.1), (309, 441,  8, 5, 24, 7.4, 6.0),
    (330, 445,  4, 7, 19, 6.5, 6.1), (345, 436, -2, 9, 20, 5.8, 6.3),
)

RINGLET = ((0., 0., 0.), (.24, -.13, .38), (.52, -.22, .82), (.78, -.10, 1.),
           (.86, .19, 1.), (.67, .44, .98), (.35, .38, .78), (.30, .13, .57), (.49, -.01, .47))

PALETTE = (
    ("Deep walnut", "39291e"), ("Brown umber", "493527"),
    ("Chestnut", "5a4230"), ("Warm chestnut", "684c39"),
    ("Bronze brown", "795b47"), ("Umber grey", "827264"),
    ("Weathered brown", "9d8b79"), ("Soft silver", "b2a694"),
)


def blend(a, b, weight):
    return a + (b - a) * weight


def smoothstep(value):
    t = min(1., max(0., value))
    return t * t * (3. - 2. * t)


def spline(controls, t):
    """Catmull–Rom interpolation over manually shaped guide stations."""
    u = min(t * (len(controls) - 1), len(controls) - 1.000001)
    i, fraction = int(u), u % 1.
    p0 = controls[max(0, i - 1)]
    p1, p2 = controls[i:i + 2]
    p3 = controls[min(len(controls) - 1, i + 2)]
    return tuple(.5 * ((2 * b) + (-a + c) * fraction
                        + (2 * a - 5 * b + 4 * c - d) * fraction ** 2
                        + (-a + 3 * b - 3 * c + d) * fraction ** 3)
                 for a, b, c, d in zip(p0, p1, p2, p3))


def station_interpolator(stations, value):
    i = min(len(stations) - 2, max(0, bisect_right(stations, value) - 1))
    t = (value - stations[i]) / (stations[i + 1] - stations[i])
    return i, min(1., max(0., t))


class PortraitSurface:
    def __init__(self, body):
        evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            matrix = evaluated.matrix_world
            points = [matrix @ vertex.co for vertex in mesh.vertices]
            faces = [tuple(poly.vertices) for poly in mesh.polygons
                     if any(points[i].z > .83 for i in poly.vertices)]
            self.bvh = BVHTree.FromPolygons(points, faces)
        finally:
            evaluated.to_mesh_clear()

    def front(self, distance, row, side):
        y = side * FRONT_PIXEL * distance
        z = FRONT_CENTER_Z + FRONT_PIXEL * (362 - row)
        return self.bvh.ray_cast(Vector((.18, y, z)), Vector((-1, 0, 0)), .22)[0]

    def profile(self, column, row, side):
        x = PROFILE_CENTER_X + PROFILE_PIXEL * (column - 256)
        z = FRONT_CENTER_Z + FRONT_PIXEL * (362 - row)
        return self.bvh.ray_cast(Vector((x, side * .11, z)), Vector((0, -side, 0)), .13)[:2]


def material_palette():
    def linear(component):
        return ((component + .055) / 1.055) ** 2.4

    materials = []
    for name, hex_color in PALETTE:
        color = tuple(linear(int(hex_color[i:i + 2], 16) / 255) for i in (0, 2, 4))
        name = "Whiskers | " + name
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.use_nodes = True
        mat.diffuse_color = (*color, 1)
        shader = mat.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = (*color, 1)
        shader.inputs["Roughness"].default_value = .50
        shader.inputs["Anisotropic"].default_value = .62
        shader.inputs["Specular IOR Level"].default_value = .36
        materials.append(mat)
    return materials


def make_object(collection, name, materials):
    curve = bpy.data.curves.new(name, type="CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = .0001
    curve.bevel_resolution = 1
    for material in materials:
        curve.materials.append(material)
    obj = bpy.data.objects.new(name, curve)
    collection.objects.link(obj)
    return obj


def add_strand(curve, points, radius, material, end_taper):
    if len(points) < 4:
        return
    strand = curve.splines.new("POLY")
    strand.points.add(len(points) - 1)
    strand.points.foreach_set("co", [value for point in points for value in (*point, 1.)])
    strand.material_index = material
    for index, point in enumerate(strand.points):
        t = index / (len(points) - 1)
        # Full shaft with a gentle root neck and a sharper natural tip.
        taper = blend(.73, 1., smoothstep(t * 8)) * (1 - .94 * t ** end_taper)
        point.radius = radius * taper / curve.bevel_depth


def moustache_controls(distance):
    starts = [d for d, _ in MOUSTACHE_FLOW]
    i, weight = station_interpolator(starts, distance)
    return tuple((blend(a, c, weight), blend(b, d, weight))
                 for (a, b), (c, d) in zip(MOUSTACHE_FLOW[i][1], MOUSTACHE_FLOW[i + 1][1]))


def moustache_depth(distance):
    i, t = station_interpolator([d for d, _ in MOUSTACHE_DEPTH], distance)
    return blend(MOUSTACHE_DEPTH[i][1], MOUSTACHE_DEPTH[i + 1][1], t)


def smooth_moustache_depth(points):
    """Bridge ray depth changes at the lips and where a tip leaves the skin."""
    for indices, neighbor in ((range(1, len(points)), -1), (range(len(points) - 2, 0, -1), 1)):
        for index in indices:
            point, previous = points[index], points[index + neighbor]
            step = sqrt((point.y - previous.y) ** 2 + (point.z - previous.z) ** 2)
            point.x = max(point.x, previous.x - 1.12 * step - .00044)
    # Keep the actual embedded root. A ray with an abrupt depth discontinuity
    # immediately alongside a nostril has no suitable strand in this patch.
    if len(points) > 1 and (points[1] - points[0]).length > .0026:
        points.clear()


def moustache(surface, curve, side, rng, density):
    clumps = 83
    for clump in range(clumps):
        # Different bundles have different widths, lengths and depths. The
        # roots overlap so they read as a groomed field with smaller sublocks.
        start = .4 + 74.6 * (clump + rng.uniform(0, 1)) / clumps
        controls = moustache_controls(start)
        sweep = smoothstep((start - 35) / 28)
        main_length = rng.uniform(.87, 1.03) + sweep * .025
        peak = sin(start / 7.2 + side * .8) + .32 * sin(start * .57)
        main_loft = rng.uniform(9.8, 15.5) + 2.7 * peak
        main_row = rng.uniform(-1.5, 1.5)
        for _ in range(max(1, round(density * rng.uniform(48, 78)))):
            d_root = rng.gauss(0, 2.2)
            row_root = rng.uniform(-3.0, 5.4) + main_row
            d_fan = rng.gauss(0, 3.9)
            row_fan = rng.gauss(0, 4.2) + main_row
            wiggle = rng.uniform(.38, 2.1)
            phase = rng.uniform(0, tau)
            strand_length = min(1., main_length * rng.uniform(.57 + sweep * .13, 1.10))
            loft = max(3.5, rng.gauss(main_loft, 2.7))
            tip_offset = rng.gauss(0, .0012)
            points = []
            count = 29
            for j in range(count):
                t = j / (count - 1)
                s = min(1., t * strand_length)
                d, row = spline(controls, s)
                spread = .43 + .57 * exp(-3.1 * t)
                hook_taper = 1. - .42 * smoothstep((d - 109.) / 24.)
                d = max(.08, d + d_root * spread + (d_fan + wiggle * sin(phase + 8 * t)) * t * hook_taper)
                row += blend(row_root, row_fan * hook_taper, smoothstep(t))
                row += (1.5 * side + wiggle * sin(phase + 5.7 * t)) * sin(tau * .5 * t)
                root_line = (351.8 + .12 * d + 1.6 * exp(-((d - 1) / 5) ** 2)
                             - 1.4 * exp(-((d - 13) / 7) ** 2) + side * .37)
                delta = row - root_line
                row = root_line + .5 * (delta + sqrt(delta * delta + 3.6))
                skin = surface.front(d, row, side)
                if skin is None and j == 0:
                    break
                roof = smoothstep(s * 4.2) * (1 - .52 * s)
                lift = FRONT_PIXEL * (loft * roof + 1.05 * t) - .000045
                floor = moustache_depth(d) + tip_offset * hook_taper
                if skin is None:
                    skin = Vector((floor, side * FRONT_PIXEL * d, FRONT_CENTER_Z + FRONT_PIXEL * (362 - row)))
                else:
                    x = skin.x + lift
                    skin.x = blend(x, max(x, floor), smoothstep(t * 4.))
                points.append(skin)
            # Rare light hairs remain within the main direction of the flow.
            shine = 1.1 + .39 * peak
            curl = 1. + .45 * sweep
            color = rng.choices(range(8), (9, 24, 27, 23, 13 * shine, 5.5 * shine * curl,
                                           3.2 * shine * curl, .63 * shine))[0]
            taper = blend(2.7, 1.74, sweep * smoothstep((strand_length - .70) / .28))
            smooth_moustache_depth(points)
            add_strand(curve, points, rng.uniform(.000037, .000075), color, taper)


def sideburn_bounds(row):
    rows = [row for row, _, _ in SIDEBURN_EDGE]
    i, weight = station_interpolator(rows, row)
    _, back_a, front_a = SIDEBURN_EDGE[i]
    _, back_b, front_b = SIDEBURN_EDGE[i + 1]
    return blend(back_a, back_b, weight), blend(front_a, front_b, weight)


def jaw_round_row(column, row, variation):
    # Round the bottom of each patch around the jaw. Receding fore and aft
    # edges make the tips curl into the mass instead of hanging in a point.
    cap = 455. - min(25., .0037 * (column - 306.) ** 2) + variation
    if row <= cap - 5.:
        return row
    return cap - 5. + 5. * (1 - exp(-(row - cap + 5.) / 5.))


def preauricular_limit(column, row):
    rear = sideburn_bounds(row)[0]
    if 315. < row < 392.:
        # Side projection otherwise grabs the outer surface of the earlobe
        # instead of the cheek where the two overlap in the orthographic view.
        fade = smoothstep((row - 315.) / 21.) * smoothstep((392. - row) / 16.)
        rear = blend(rear, max(247., rear), fade)
    rear -= 1.9
    delta = column - rear
    return rear + .5 * (delta + sqrt(delta * delta + 1.5))


def sideburn_guide(locks, column, row):
    """Interpolate the prevailing direction and loft at each follicle."""
    neighbors = sorted(locks, key=lambda guide: (column - guide[0]) ** 2 + (row - guide[1]) ** 2)[:4]
    weights = [1 / (36 + (column - guide[0]) ** 2 + (row - guide[1]) ** 2) for guide in neighbors]
    total = sum(weights)
    return tuple(sum(value * weight for value, weight in zip(values, weights)) / total
                 for values in zip(*(guide[2:] for guide in neighbors)))


def lifted_shaft(surface, side, projections, cap_variation):
    """Seat a curved shaft on the cheek, including its embedded root."""
    points = []
    for u, v, lift, t in projections:
        u = preauricular_limit(u, v)
        v = blend(v, jaw_round_row(u, v, cap_variation), smoothstep(t * 5.))
        skin, normal = surface.profile(u, v, side)
        if skin is None or abs(skin.y) < .011 or (t == 0 and normal.y * side < .23):
            break
        outward = normal * .62 + Vector((0, side, 0)) * .38
        point = skin + outward.normalized() * (FRONT_PIXEL * lift - .000045)
        if points and (point - points[-1]).length > .0028:
            break
        points.append(point)
    return points


def sideburn_ringlets(surface, curve, locks, side, rng, density):
    for p, row, dx, dy, length, _, loft in locks:
        if row < 273.:
            continue
        for _ in range(rng.choice((2, 3, 4))):
            column = p + rng.uniform(-3.5, 7.5)
            start_row = row + rng.uniform(-6.0, 4.2)
            handedness = rng.choice((-1, 1))
            span = length * rng.uniform(.69, 1.24)
            height = min(22., loft * rng.uniform(2.45, 3.35))
            tint = rng.uniform(.35, 2.65)
            for _ in range(max(1, round(density * rng.uniform(17, 34)))):
                u0 = column + rng.gauss(0, 1.8)
                v0 = start_row + rng.gauss(0, 1.8)
                back, front = sideburn_bounds(v0)
                if not back <= u0 <= front + 2. or preauricular_limit(u0, v0) - u0 > .35:
                    continue
                width = rng.uniform(.70, 1.22) * handedness * span
                spread = rng.uniform(-.14, .19)
                end = rng.uniform(.69, 1.)
                lift = height * rng.uniform(.85, 1.18)
                projections = []
                for j in range(24):
                    t = j / 23
                    along, across, arch = spline(RINGLET, t * end)
                    shift = across * width + spread * span * t
                    projections.append((u0 + dx * span * along - dy * shift,
                                        v0 + dy * span * along + dx * shift,
                                        lift * arch, t))
                points = lifted_shaft(surface, side, projections, rng.uniform(-2.5, 2.5))
                color = rng.choices(range(8), (4, 7, 11, 10, 9, 9 * tint, 14 * tint, 8 * tint))[0]
                add_strand(curve, points, rng.uniform(.000038, .000065), color, 2.35)


def sideburns(surface, curve, side, rng, density):
    locks = []
    for p, row, dx, dy, length, amplitude, loft in SIDEBURN_LOCKS:
        norm = sqrt(dx * dx + dy * dy)
        locks.append((p + rng.uniform(-2, 2), row + rng.uniform(-1.6, 1.6),
                      dx / norm, dy / norm, length, amplitude, loft))

    for _ in range(max(1, round(13400 * density))):
        row = rng.uniform(236., 454.)
        back, front = sideburn_bounds(row)
        front += (1.9 * sin(row * .125 + side * .76) + sin(row * .28)) * smoothstep((row - 258.) / 35.)
        p = rng.uniform(back - 2., front + 7.)
        root_column = preauricular_limit(p, row)
        if root_column - p > .35:
            continue
        edge = min(p - back, front - p, (454 - row) * 1.4)
        # Finer, sparse whiskers at the hairline break up the cheek edge.
        feather = smoothstep((edge + 4.) / 16.)
        fringes = .04 + .16 * smoothstep((edge + 7.) / 6.)
        if rng.random() > blend(fringes, 1., feather) * blend(.43, 1., smoothstep((row - 280) / 105)):
            continue
        dx, dy, length, amplitude, loft = sideburn_guide(locks, p, row)
        dx += rng.uniform(-.27, .29)
        dy += rng.uniform(-.17, .22)
        fullness = smoothstep((row - 277) / 132)
        loose = rng.random() < blend(.045, .09, fullness)
        short = rng.random() < .30 and not loose
        turn = rng.uniform(3.2, 5.6) + fullness * 1.6
        phase = rng.uniform(-2., 2.7)
        length *= rng.uniform(.77, 1.49) * blend(.61, 1., feather)
        amplitude *= rng.uniform(.62, 1.35) * rng.choice((-1, 1))
        loft *= rng.uniform(.91, 2.08) * blend(.62, 1.11, feather) + 1.2 * fullness
        if short:
            length *= .46
            amplitude *= .43
            loft *= .44
        if loose:
            length *= 1.06
            amplitude *= 1.20
            loft *= 1.37
        lower_variation = rng.uniform(-4.1, 3.6)
        end_shift = rng.uniform(-2., 2.)
        weave = rng.uniform(.35, 2.)
        projections = []
        for j in range(23):
            t = j / 22
            angle = phase + turn * t
            curl = amplitude * (sin(angle) - sin(phase)) * sqrt(t) + end_shift * t
            run = length * sin(1.96 * t) + abs(amplitude) * .83 * (cos(phase) - cos(angle)) * t
            u = root_column + dx * run - dy * curl
            v = row + dy * run + dx * curl
            arch = smoothstep(t * 3.6) * (1 - .26 * t)
            lift = loft * arch + (weave * sin(angle + 1.35) + 1.6) * t
            projections.append((u, v, lift, t))

        points = lifted_shaft(surface, side, projections, lower_variation)
        grey = blend(1.55, .59, fullness) * (2.9 if loose else 1.)
        color = rng.choices(range(8), (18, 31, 23, 10, 5.5, 2.4 * grey, 2.2 * grey, 1.2 * grey))[0]
        radius = rng.uniform(.000037, .000078) * blend(.65, 1., feather)
        add_strand(curve, points, radius, color, rng.uniform(1.8, 3.6))
    sideburn_ringlets(surface, curve, locks, side, rng, density)


def build(scene, *, seed=1860, density=1.):
    """Build from the evaluated portrait in its neutral H=1 frame."""
    if density <= 0:
        raise ValueError("Whisker density must be positive")
    body = scene.objects[BODY]
    previous = bpy.data.collections.get("Whiskers")
    if previous:
        for obj in tuple(previous.objects):
            curve = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if curve.users == 0:
                bpy.data.curves.remove(curve)
        bpy.data.collections.remove(previous)
    collection = bpy.data.collections.new("Whiskers")
    scene.collection.children.link(collection)
    collection["registration"] = "H=1, +X forward, +Y anatomical left"
    collection["source"] = "Alexander II, 1860s portrait and historical photographs"

    bpy.context.view_layer.update()
    surface = PortraitSurface(body)
    materials = material_palette()
    for side, suffix in ((1, "L"), (-1, "R")):
        rng = Random(seed + side * 71)
        for name, generator in (("Moustache", moustache), ("Side whiskers", sideburns)):
            obj = make_object(collection, f"{name}.{suffix}", materials)
            generator(surface, obj.data, side, rng, density)
            print(f"{obj.name}: {len(obj.data.splines)} strands", flush=True)
    return collection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--preview", type=Path)
    parser.add_argument("--density", type=float, default=1.)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    collection = build(bpy.context.scene, density=args.density)
    library = args.library.resolve()
    library.parent.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(library), {collection}, fake_user=True, compress=True)
    if args.preview:
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(args.preview.resolve()), compress=True)


if __name__ == "__main__":
    main()
