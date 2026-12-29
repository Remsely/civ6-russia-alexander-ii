"""Build editable crown, temple and brow fibers on the 1860s foundation.

Run inside Blender, on the fitted foundation at Portrait=1. The chart is
an azimuthal map over the evaluated skin, in degrees. +U is forward and +V
is anatomical left. All saved geometry is in foundation world coordinates.
"""

import argparse
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


ORIGIN = Vector((.035, 0, .938))
BODY = "Alexander II | Body"
# From the centre of the visible hairline round the left side and nape,
# across the back, then round the right side and back to the forelock.
# Each pair is (azimuth, polar inclination). The narrow extensions in
# front of the ears are where the sideburns start.
HAIRLINE = (
    (0, 46), (18, 44), (38, 41), (53, 46), (65, 56), (75, 70),
    (77, 82), (74, 94), (77, 102), (79, 107), (83, 104),
    (89, 97), (103, 94), (113, 98), (120, 121), (131, 141),
    (140, 147), (149, 151.0), (162, 153.2), (172, 153.5), (181, 154.6),
    (189, 154.2), (200, 153.2), (211, 151.3), (220, 149.3),
    (230, 144), (240, 124), (247, 100), (257, 94), (270, 96),
    (276, 103), (282, 107), (286, 104), (285, 94), (284, 83),
    (281, 70), (289, 55), (307, 43), (327, 40), (345, 44),
)

# Path plus ridge height in H and spread in chart degrees. Tapered ridges
# share the same tangents as the fibers they support.
LOCKS = (
    # Broad forelock, running away from the part on his left.
    (.0046, 9, [(32, 26), (37, 11), (31, -6), (23, -21), (26, -38), (20, -56), (6, -68)]),
    (.0050, 9, [(24, 28), (28, 12), (22, -4), (13, -20), (17, -38), (9, -56), (-7, -69)]),
    (.0035, 8, [(15, 30), (18, 15), (12, 0), (4, -16), (4, -36), (-3, -55), (-21, -66)]),
    (.0035, 9, [(6, 29), (9, 14), (3, 2), (-5, -11), (-8, -31), (-16, -50), (-34, -61)]),
    (.0028, 9, [(-5, 28), (-2, 16), (-8, 4), (-14, -9), (-17, -26), (-27, -43), (-44, -51)]),
    # Smaller sweep on the far side of the part.
    (.0030, 8, [(34, 26), (25, 34), (17, 44), (18, 60), (13, 74), (-3, 79), (-14, 78)]),
    (.0037, 9, [(23, 28), (16, 36), (7, 46), (7, 62), (2, 73), (-17, 80), (-31, 75)]),
    (.0027, 9, [(11, 28), (3, 37), (-5, 47), (-4, 62), (-11, 72), (-31, 75), (-43, 70)]),
    (.0031, 9, [(-3, 28), (-11, 37), (-17, 49), (-18, 60), (-28, 69), (-46, 69)]),
    (.0025, 9, [(-16, 29), (-24, 38), (-29, 48), (-33, 57), (-43, 61), (-54, 59)]),
    # Over each temple. The ends turn down into the hair behind the ears.
    (.0048, 9, [(17, -54), (13, -67), (5, -75), (-10, -75), (-24, -70), (-35, -76)]),
    (.0043, 9, [(13, -66), (11, -76), (1, -84), (-12, -85), (-26, -80), (-38, -86)]),
    (.0045, 9, [(18, -83), (8, -92), (-5, -93), (-19, -89), (-33, -91), (-44, -100)]),
    (.0031, 9, [(13, -96), (2, -101), (-9, -98), (-24, -96), (-39, -104), (-52, -111)]),
    (.0040, 9, [(20, 52), (15, 66), (7, 75), (-10, 75), (-23, 69), (-33, 74)]),
    (.0046, 9, [(16, 65), (14, 76), (3, 86), (-12, 85), (-27, 78), (-39, 82)]),
    (.0045, 9, [(18, 82), (9, 91), (-5, 93), (-18, 87), (-34, 90), (-46, 102)]),
    (.0031, 9, [(15, 97), (5, 101), (-8, 99), (-25, 96), (-42, 105), (-55, 111)]),
    # Crown and occipital S waves. Stagger roots and turns across the midline.
    (.0046, 11, [(-15, 26), (-26, 20), (-42, 18), (-61, 9), (-74, -7), (-89, -12)]),
    (.0037, 11, [(-17, 7), (-32, -1), (-47, -5), (-58, -17), (-66, -34), (-79, -41)]),
    (.0040, 11, [(-26, -11), (-39, -23), (-48, -38), (-56, -54), (-71, -56), (-86, -48)]),
    (.0035, 11, [(-35, -36), (-44, -50), (-53, -65), (-66, -68), (-85, -61), (-99, -71)]),
    (.0038, 11, [(-46, -58), (-48, -73), (-57, -83), (-73, -86), (-91, -83), (-103, -91)]),
    (.0038, 11, [(-31, 33), (-48, 32), (-63, 22), (-72, 9), (-87, 4), (-105, 12)]),
    (.0050, 11, [(-36, 50), (-49, 44), (-65, 39), (-82, 32), (-92, 17), (-108, 12), (-125, 22)]),
    (.0043, 11, [(-47, 64), (-63, 59), (-82, 52), (-97, 39), (-106, 28), (-122, 31)]),
    (.0035, 11, [(-46, 85), (-56, 75), (-72, 67), (-90, 66), (-105, 59), (-119, 48)]),
    (.0042, 11, [(-49, 101), (-66, 91), (-86, 87), (-105, 79), (-118, 68)]),
    (.0044, 11, [(-74, -20), (-91, -21), (-106, -13), (-116, 1), (-135, 3), (-148, -5)]),
    (.0039, 11, [(-87, -37), (-99, -31), (-112, -31), (-126, -18), (-143, -13)]),
    (.0034, 11, [(-96, -53), (-111, -49), (-124, -41), (-138, -31)]),
    (.0033, 11, [(-101, -73), (-111, -65), (-126, -57), (-134, -52)]),
    (.0038, 11, [(-106, 31), (-117, 22), (-132, 22), (-145, 13)]),
    (.0037, 11, [(-112, 52), (-124, 45), (-139, 34), (-146, 25)]),
    (.0031, 11, [(-117, 67), (-124, 58), (-136, 52)]),
)


def smoothstep(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def spline(points, per_segment=8):
    points = np.asarray(points, dtype=float)
    extended = np.vstack((2 * points[0] - points[1], points, 2 * points[-1] - points[-2]))
    values = []
    for a, b, c, d in zip(extended, extended[1:], extended[2:], extended[3:]):
        t = np.arange(per_segment)[:, None] / per_segment
        values.extend(b + .5 * t * ((c - a) + t * ((2*a - 5*b + 4*c - d) + t * (3*b - a - 3*c + d))))
    return np.vstack((values, points[-1]))


def closed_spline(points, per_segment):
    points = np.asarray(points)
    wrap = np.vstack((points[-1:], points, points[:2]))
    return spline(wrap, per_segment)[per_segment:-per_segment-1]


class Skin:
    def __init__(self, scene):
        body = scene.objects[BODY]
        sculpt = next((m for m in body.modifiers if m.type == "MULTIRES"), None)
        level = sculpt.levels if sculpt else None
        try:
            if sculpt:
                sculpt.levels = sculpt.render_levels
            bpy.context.view_layer.update()
            evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh = evaluated.to_mesh()
            points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
            mesh.calc_loop_triangles()
            polygons = [tuple(triangle.vertices) for triangle in mesh.loop_triangles]
            self.tree = BVHTree.FromPolygons(points, polygons, all_triangles=True)
            evaluated.to_mesh_clear()
        finally:
            if sculpt:
                sculpt.levels = level
            bpy.context.view_layer.update()

    def scalp(self, u, v):
        phi = math.radians(math.hypot(u, v))
        theta = math.atan2(v, u)
        direction = Vector((math.cos(theta) * math.sin(phi),
                            math.sin(theta) * math.sin(phi), math.cos(phi)))
        p, _, _, _ = self.tree.ray_cast(ORIGIN, direction, .17)
        if p is None:
            raise ValueError(f"Scalp ray missed the skin at {(u, v)}")
        return p, direction

    def front(self, y, z):
        p, n, _, _ = self.tree.ray_cast(Vector((.20, y, z)), Vector((-1, 0, 0)), .18)
        if p is None:
            raise ValueError(f"Brow ray missed the skin at {(y, z)}")
        return p, n


class ScalpField:
    """Sample the shared coverage, comb direction and lift in the scalp chart."""

    LOW = -162
    STEP = 1.3
    SIDE = 242

    def __init__(self, locks=LOCKS, front_root_falloff=0, loft_scale=None):
        self.loft_scale = loft_scale
        outline = [(phi * math.cos(math.radians(theta)), phi * math.sin(math.radians(theta)))
                   for theta, phi in HAIRLINE]
        self.outline = closed_spline(outline, 7)
        grid = self.LOW + self.STEP * np.arange(self.SIDE)
        u, v = np.meshgrid(grid, grid)
        locations = np.column_stack((u.ravel(), v.ravel()))
        inside = np.zeros(len(locations), dtype=bool)
        distance_sq = np.full(len(locations), np.inf)
        for a, b in zip(self.outline, np.roll(self.outline, -1, axis=0)):
            delta = b - a
            q = locations - a
            s = np.clip((q[:, 0] * delta[0] + q[:, 1] * delta[1]) / np.dot(delta, delta), 0, 1)
            offset = q - s[:, None] * delta
            np.minimum(distance_sq, np.sum(offset * offset, axis=1), out=distance_sq)
            if delta[1] != 0:
                ray = a[0] + (v.ravel() - a[1]) * delta[0] / delta[1]
                inside ^= ((a[1] > v.ravel()) != (b[1] > v.ravel())) & (u.ravel() < ray)
        edge = np.sqrt(distance_sq) * np.where(inside, 1, -1)

        vectors = np.zeros((len(locations), 2))
        relief = np.zeros(len(locations))
        for height, width, controls in locks:
            points = spline(controls)
            tangents = np.gradient(points, axis=0)
            tangents /= np.linalg.norm(tangents, axis=1)[:, None]
            # A batched per-lock nearest sample keeps ridges broad at the
            # crown and avoids summing many samples from the same lock.
            for start in range(0, len(locations), 4096):
                end = start + 4096
                query = locations[start:end]
                diff = query[:, None, :] - points
                sq = np.sum(diff * diff, axis=2)
                near = sq.argmin(axis=1)
                r = np.arange(len(query))
                along = near / (len(points) - 1)
                selection = np.exp(-sq[r, near] / (1.28 * width ** 2))
                vectors[start:end] += selection[:, None] * tangents[near]
                envelope = .17 + .83 * np.sin(math.pi * along) ** .62
                loft = height * envelope * np.exp(-sq[r, near] / (.42 * width ** 2))
                np.maximum(relief[start:end], loft, out=relief[start:end])
        vectors[:, 0] -= .045
        u_chart, v_chart = locations.T
        # Keep the short underlying fibers crossing the centre even where
        # the wide guides above them turn in opposite directions.
        nape_sweep = .90 * np.exp(-((u_chart + 135) / 19) ** 2 - ((v_chart + 3) / 16) ** 2)
        vectors[:, 1] += nape_sweep
        vectors /= np.maximum(1e-8, np.linalg.norm(vectors, axis=1)[:, None])

        front = np.clip((locations[:, 0] + 55) / 99, 0, 1)
        nape = np.clip((locations[:, 0] + 148) / 50, 0, 1)
        side = np.clip((abs(locations[:, 1]) - 40) / 45, 0, 1)
        part_line = 28 + 1.85 * np.sin(locations[:, 0] * .092)
        part_along = np.clip((locations[:, 0] + 26) / 35, 0, 1)
        part_valley = .0025 * part_along * np.exp(-((locations[:, 1] - part_line) / 2.6) ** 2)
        own_crown = np.clip(1 - np.hypot(locations[:, 0] + 2, locations[:, 1]) / 61, 0, 1)
        base = (.00230 + .00265 * front + .00065 * side + relief) * (.60 + .40 * nape)
        base = base * (1 - .31 * own_crown) - part_valley
        forehead = (np.clip((locations[:, 0] - 1) / 30, 0, 1)
                    * np.clip((94 - abs(locations[:, 1])) / 36, 0, 1))
        slope = np.clip((edge - 1.3 - front_root_falloff * forehead) / 9.2, 0, 1)
        lift = -.00065 + (base + .00065) * slope ** 2 * (3 - 2 * slope)
        self.grid = np.column_stack((edge, vectors, lift)).reshape(self.SIDE, self.SIDE, 4)

    def at(self, u, v):
        x = (u - self.LOW) / self.STEP
        y = (v - self.LOW) / self.STEP
        ix, iy = int(x), int(y)
        sx, sy = x - ix, y - iy
        a, b = self.grid[iy, ix:ix+2]
        c, d = self.grid[iy+1, ix:ix+2]
        return (1-sy) * ((1-sx)*a + sx*b) + sy * ((1-sx)*c + sx*d)

    def position(self, skin, u, v, rise):
        point, direction = skin.scalp(u, v)
        if self.loft_scale is not None and rise > 0:
            rise *= self.loft_scale(u, v)
        return point + direction * float(rise)


def surface_mat(name, color, roughness, anisotropy=0.0):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Specular IOR Level"].default_value = .145
    shader.inputs["Anisotropic"].default_value = anisotropy
    return material


def scalp_palette():
    # Legacy bevel curves evaluate as geometry. Use a surface BSDF for both
    # the editable curves and the mesh representation used during binding.
    colors = (
        ("Chestnut shadow", (.027, .0145, .0088)),
        ("Chestnut crown", (.052, .0280, .0162)),
        ("Warm chestnut", (.073, .040, .022)),
        ("Chestnut highlight", (.094, .053, .029)),
        ("Muted ash brown", (.070, .051, .034)),
        ("Silvered temple", (.135, .116, .086)),
    )
    return [surface_mat("Groom | " + name, rgb, .49 + i*.015, .36)
            for i, (name, rgb) in enumerate(colors)]


def make_cap(collection, skin, field):
    # Use the covered cells rather than a fan to the crown: the outline
    # has concave cutouts around the ears, and a fan would fold there.
    mesh_index = {}
    vertices, faces = [], []
    for iy in range(field.SIDE - 1):
        for ix in range(field.SIDE - 1):
            cell = ((ix, iy), (ix+1, iy), (ix+1, iy+1), (ix, iy+1))
            covered = [(x, y) for x, y in cell if field.grid[y, x, 0] > -.08]
            if len(covered) < 3:
                continue
            face = []
            for x, y in covered:
                key = x, y
                if key not in mesh_index:
                    u = field.LOW + field.STEP * x
                    v = field.LOW + field.STEP * y
                    mesh_index[key] = len(vertices)
                    vertices.append(field.position(skin, u, v, field.grid[y, x, 3]))
                face.append(mesh_index[key])
            faces.append(tuple(face))
    mesh = bpy.data.meshes.new("Scalp | Root bed")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    brown = surface_mat("Groom | Muted roots", (.037, .020, .011), .65)
    mesh.materials.append(brown)
    obj = bpy.data.objects.new(mesh.name, mesh)
    collection.objects.link(obj)
    for face in mesh.polygons:
        face.use_smooth = True
    return obj


def curve_layer(collection, name, palette, radius):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = radius
    data.bevel_resolution = 0
    data.resolution_u = 1
    for material in palette:
        data.materials.append(material)
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    return obj


def add_fiber(layer, points, radius_factors, color):
    strand = layer.data.splines.new("POLY")
    strand.material_index = color
    strand.use_smooth = True
    strand.points.add(len(points) - 1)
    for point, position, radius in zip(strand.points, points, radius_factors):
        point.co = (*position, 1.0)
        point.radius = radius


def streamline(field, u, v, length, curl, phase):
    samples = max(9, round(length / 1.9))
    step = length / (samples - 1)
    path = []
    for i in range(samples):
        edge, tx, ty, lift = field.at(u, v)
        if edge < -1.3:
            break
        path.append((u, v, lift))
        sway = curl * math.sin(phase + i * .39)
        _, mx, my, _ = field.at(u + tx*step*.5, v + ty*step*.5)
        u += step * (mx - my*sway)
        v += step * (my + mx*sway)
    return path


def scalp_fibers(collection, skin, field, rng, palette):
    layers = [curve_layer(collection, "Scalp | " + name, palette, .00017)
              for name in ("Swept crown", "Right temple", "Left temple", "Occiput and nape")]
    # Jittered equal-spacing roots. A thicker transverse band near the edge
    # makes the outline break up into individual short hair tips.
    spacing = 1.84
    for iy, v0 in enumerate(np.arange(-141, 143, spacing)):
        for u0 in np.arange(-152, 54, spacing):
            u = u0 + (.5 * (iy % 2) + rng.uniform(-.44, .44)) * spacing
            v = v0 + rng.uniform(-.50, .50) * spacing
            edge, _, _, _ = field.at(u, v)
            if edge < -.3:
                continue
            if edge < 5:
                length = rng.uniform(8, 21)
            else:
                length = rng.uniform(18, 37)
            if u > -10 and abs(v) < 65:
                layer = layers[0]
            elif u > -59:
                layer = layers[1 if v < 0 else 2]
            else:
                layer = layers[3]
            path = streamline(field, u, v, length, rng.uniform(.045, .23), rng.uniform(0, math.tau))
            if len(path) < 5:
                continue
            tuft = rng.uniform(.00018, .00132) + .00053 * (1 - smoothstep(edge / 4.8))
            thickness = rng.uniform(.68, 1.34)
            points, radii = [], []
            for i, (a, b, lift) in enumerate(path):
                progress = i / (len(path) - 1)
                rise = -.00034 + (tuft + .00034) * smoothstep(progress * 3.6)
                rise *= 1 - .51 * smoothstep((progress - .68) / .32)
                points.append(field.position(skin, a, b, lift + rise))
                radii.append(thickness * (.025 + .975 * (1 - smoothstep((progress - .44) / .56))))
            silver = .13 * smoothstep((abs(v) - 51)/28) * smoothstep((u + 50)/45)
            color = rng.choices(range(6), (.17, .35, .26, .12, .10 - .30*silver, silver))[0]
            add_fiber(layer, points, radii, color)
    return layers


def lock_fibers(collection, skin, field, rng, palette, groups=None):
    """Shape the higher interleaved ribbons with tapered, coordinated fibers."""
    if groups is None:
        groups = (
            (0, 5, "Forelock"), (5, 10, "Small sweep"),
            (10, 14, "Right waves"), (14, 18, "Left waves"),
            (18, 35, "Crown and nape waves"),
        )
    for first, last, name in groups:
        layer = curve_layer(collection, "Scalp | " + name, palette, .000143)
        for index in range(first, last):
            height, width, controls = LOCKS[index]
            guide = spline(controls, 8)
            tangent = np.gradient(guide, axis=0)
            tangent /= np.linalg.norm(tangent, axis=1)[:, None]
            across = np.column_stack((tangent[:, 1], -tangent[:, 0]))
            n = len(guide)
            for _ in range(138 if index < 18 else 113):
                start = rng.randrange(0, max(1, n // 3))
                end = rng.randrange(max(start + 12, n * 2 // 3), n + 1)
                indices = np.arange(start, end, 2)
                if len(indices) < 7:
                    continue
                offset = rng.uniform(-1, 1)
                scatter = rng.uniform(-.27, .27)
                depth = rng.uniform(.28, 1.08)
                radius = rng.uniform(.62, 1.22)
                jitter = rng.uniform(0, math.tau)
                points, radii = [], []
                for i, sample in enumerate(indices):
                    t = i / (len(indices) - 1)
                    k = sample / (n - 1)
                    spread = (.73 + .25 * math.sin(math.pi * k) - .12 * k) * width
                    taper = .24 + .76 * math.sin(math.pi * k) ** .56
                    drift = scatter * (t - .3) + .046 * math.sin(jitter + k * math.tau)
                    u, v = guide[sample] + across[sample] * spread * (offset + drift)
                    edge, _, _, floor = field.at(u, v)
                    if edge < -1.8:
                        if points:
                            break
                        continue
                    flank = max(0.0, 1 - abs(offset) ** 1.65)
                    envelope = smoothstep(t * 4.5) * (1 - .68 * smoothstep((t - .64) / .36))
                    amplification = (1.09, .78, 1.02, .71, .84)[index] if index < 5 else .91 if index < 18 else 1.30
                    loft = height * amplification * flank * taper
                    relief = loft * depth * envelope * smoothstep((edge + 1.4) / 9)
                    rise = floor + relief + .00018 + .00034 * depth - .00056 * (1 - envelope)
                    points.append(field.position(skin, u, v, rise))
                    radii.append(radius * (.025 + .975 * (1 - smoothstep((t - .58) / .42))))
                if len(points) < 6:
                    continue
                silver = .076 if index in (10, 11, 13, 14, 15, 17) else 0
                ridge_band = .13 * math.exp(-((offset + .30) / .25) ** 2)
                weights = (.08 - .25*ridge_band, .23 - .75*ridge_band, .37, .23 + ridge_band, .09 - .38*silver, silver)
                add_fiber(layer, points, radii, rng.choices(range(6), weights)[0])


def edge_fibers(collection, skin, field, rng, palette):
    layer = curve_layer(collection, "Scalp | Hairline feathering", palette, .000092)
    for i, a in enumerate(field.outline):
        b = field.outline[(i+1) % len(field.outline)]
        heading = (b - a) / np.linalg.norm(b - a)
        inward = np.array((-heading[1], heading[0]))
        nape = a[0] < -101 and abs(a[1]) < 45
        for _ in range(6 if nape else 8):
            q = a + rng.random() * (b-a) + inward * rng.uniform(-1.0, 3.4)
            u, v = q
            edge, _, _, _ = field.at(u, v)
            if edge < -.92:
                continue
            if nape:
                # Let individual ends turn out from under the lower locks.
                # The dense bed stays embedded where it meets the skin.
                q += rng.uniform(4.5, 8.0) * inward
                reach = rng.uniform(7.2, 12.6)
                curl = rng.uniform(-5.5, 6.5)
                path = []
                for t in np.linspace(0, 1, 9):
                    x, y = q - t * reach * inward + curl * t**1.55 * heading
                    coverage, _, _, floor = field.at(x, y)
                    if coverage < -2.7:
                        break
                    path.append((x, y, floor))
            else:
                if u < -95:
                    q += rng.uniform(3.8, 6.1) * inward
                path = streamline(field, *q, rng.uniform(7, 15), .16, rng.uniform(0, math.tau))
            if len(path) < 5:
                continue
            thickness = rng.uniform(.57, 1.20)
            points, radii = [], []
            for j, (x, y, floor) in enumerate(path):
                t = j / (len(path) - 1)
                above_skin = .00054 * smoothstep(t * 3.8) * (1 - .27 * t) - .000085
                lift = max(above_skin, floor + .0003 * t)
                points.append(field.position(skin, x, y, lift))
                radii.append(thickness * (.04 + .96 * (1 - smoothstep((t - .38)/.62))))
            add_fiber(layer, points, radii, rng.choices(range(6), (.15, .39, .23, .08, .11, .04))[0])


# The physical arch follows the front-view superciliary landmarks, with the
# outer tip dropping as the bony ridge runs towards each temple.
BROW = (
    (.0055, .93090, .00065),
    (.0079, .93129, .00255),
    (.0136, .93229, .00276),
    (.0201, .93285, .00248),
    (.0251, .93221, .00199),
    (.0301, .93053, .00124),
    (.0352, .92780, .0000),
)


def brow_palette():
    return [surface_mat("Groom | Brow " + name, rgb, .54, .22) for name, rgb in (
        ("warm shadow", (.082, .043, .023)),
        ("warm brown", (.106, .056, .031)),
        ("chestnut", (.132, .072, .040)),
        ("light brown", (.165, .093, .058)),
        ("muted fringe", (.181, .108, .069)),
    )]


def eyebrow(collection, skin, sign, rng, palette):
    side = "L" if sign > 0 else "R"
    layer = curve_layer(collection, f"Brows | {side} | Arch fibers", palette, .000074)
    arch_y, arch_z, half_width = np.asarray(BROW).T
    for _ in range(1220):
        y = rng.uniform(arch_y[0], arch_y[-1] - .001)
        spread = rng.uniform(-1.17, 1.12)
        width = float(np.interp(y, arch_y, half_width))
        fringe = smoothstep((abs(spread) - .34) / .79)
        tail = smoothstep((y - .026) / .009)
        lower_tail = smoothstep((y - .022) / .012) * smoothstep((-spread - .12) / .92)
        if rng.random() < .43 * fringe + .28 * lower_tail + .37 * tail:
            continue
        z = float(np.interp(y, arch_y, arch_z)) + width * spread
        medial = 1 - smoothstep((y - .0057) / .012)
        reach = rng.uniform(.0016, .0047) * (1 - .50 * medial)
        reach = min(reach, arch_y[-1] + rng.uniform(-.0011, .0008) - y)
        if reach < .0008:
            continue
        climb = medial * rng.uniform(.0012, .0027) - (.29 + .30 * spread) * width
        climb += rng.uniform(-.00038, .00040)
        nscale = rng.uniform(.00012, .00034)
        radius = rng.uniform(.60, 1.20) * (1 - .63 * tail)
        radius *= (.52 + .48 * smoothstep((y - arch_y[0]) / .0041)) * (1 - .51 * fringe - .20 * lower_tail)
        points, radii = [], []
        for i in range(8):
            t = i / 7
            yy = y + reach * t ** (1.13 + .67*medial)
            relative = float(np.interp(yy, arch_y, arch_z) - np.interp(y, arch_y, arch_z))
            zz = z + relative + climb * math.sin(1.21 * t)
            p, normal = skin.front(sign * yy, zz)
            points.append(p + normal * (-.00013*(1-t) + nscale*math.sin(.95*math.pi*t)))
            radii.append(radius * (.045 + .955 * (1 - smoothstep((t - .37)/.63))))
        fade = max(fringe, tail)
        weights = (.10 - .09*fade, .29 - .24*fade, .34, .18 + .10*fade, .09 + .23*fade)
        add_fiber(layer, points, radii, rng.choices(range(5), weights)[0])
    return layer


def new_collection(scene, name):
    existing = bpy.data.collections.get(name)
    if existing is not None:
        if not existing.get("built_by_scalp_groom"):
            raise ValueError(f"Collection {name} already exists and is not owned by scalp_groom")
        for obj in list(existing.objects):
            data = obj.data
            blocks = bpy.data.curves if obj.type == "CURVE" else bpy.data.meshes
            bpy.data.objects.remove(obj, do_unlink=True)
            if data.users == 0:
                blocks.remove(data)
        bpy.data.collections.remove(existing)
    result = bpy.data.collections.new(name)
    result["built_by_scalp_groom"] = True
    scene.collection.children.link(result)
    # The foundation shares the anatomy with its PORTRAIT scene.
    detail = bpy.data.scenes.get("PORTRAIT")
    if detail and detail != scene and scene.objects[BODY] == detail.objects.get(BODY):
        detail.collection.children.link(result)
    return result


def build(scene):
    """Return (Scalp, Brows), each linked in the supplied foundation scene."""
    bpy.context.window.scene = scene
    skin = Skin(scene)
    palette = scalp_palette()
    scalp = new_collection(scene, "Scalp")
    brows = new_collection(scene, "Brows")
    field = ScalpField()
    make_cap(scalp, skin, field)
    scalp_fibers(scalp, skin, field, random.Random(1864), palette)
    lock_fibers(scalp, skin, field, random.Random(1866), palette)
    edge_fibers(scalp, skin, field, random.Random(1868), palette)
    brow_colors = brow_palette()
    for side in (-1, 1):
        eyebrow(brows, skin, side, random.Random(1861 + side), brow_colors)
    return scalp, brows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    output = args.output.resolve()
    if output == Path(bpy.data.filepath).resolve():
        raise ValueError("Choose a separate output for the groomed foundation")
    build(bpy.data.scenes["WORK"])
    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True)


if __name__ == "__main__":
    main()
