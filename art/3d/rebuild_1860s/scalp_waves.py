"""Rebuild the lateral and lower occipital waves on the 1860s portrait."""

import argparse
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scalp_groom import (
    LOCKS, ORIGIN, ScalpField, Skin, add_fiber, brow_palette, curve_layer,
    edge_fibers, eyebrow, lock_fibers, make_cap, new_collection, scalp_fibers,
    smoothstep, spline, surface_mat,
)


# Profiles traced on the registered 512 x 724 right profile. The left
# side follows the same combing pattern with a lightly staggered rhythm.
# Each row describes one lock, from its buried start to its tapered end.
# The three scalars are bed lift, chart half-width, and warm/ash tint.
PROFILE_LOCKS = (
    (.0037, 10, .50, ((265, 79), (238, 86), (220, 105), (212, 132), (197, 152),
                    (165, 156), (143, 174), (146, 194), (171, 200), (190, 193))),
    (.0028, 9, .28, ((202, 83), (161, 105), (133, 131), (114, 154), (112, 177),
                   (124, 199), (148, 208), (165, 201))),
    (.0035, 10, .19, ((146, 129), (106, 152), (91, 182), (94, 208), (112, 230),
                    (133, 232), (151, 221), (150, 206))),
    (.0042, 11, .49, ((225, 140), (202, 155), (189, 174), (195, 198), (218, 216),
                    (238, 222), (252, 214), (248, 199))),
    (.0044, 10, .31, ((204, 177), (181, 200), (185, 220), (207, 239), (228, 247),
                    (240, 239), (240, 226))),
    (.0034, 9.4, .64, ((166, 207), (151, 228), (151, 248), (168, 259), (185, 258),
                     (194, 246), (191, 235))),
    (.0043, 11, .44, ((118, 181), (94, 199), (80, 222), (88, 249), (109, 267),
                    (127, 265), (142, 252), (141, 235))),
    (.0044, 11, .24, ((88, 218), (73, 242), (79, 269), (97, 290), (118, 294),
                    (131, 283), (129, 271))),
    (.0037, 9, .50, ((119, 255), (106, 274), (113, 293), (131, 304), (145, 295),
                   (149, 280), (141, 269))),
    (.0041, 11, .51, ((85, 269), (79, 288), (90, 313), (109, 329), (126, 328),
                    (141, 315), (142, 302))),
    (.0038, 10, .39, ((98, 308), (93, 328), (101, 348), (116, 359), (132, 354),
                    (143, 341), (143, 326))),
    (.0034, 9.5, .54, ((107, 332), (105, 351), (116, 374), (132, 380), (145, 368),
                     (145, 351))),
    (.0030, 8.5, .34, ((116, 366), (119, 390), (131, 403), (144, 398), (150, 381))),
    (.0022, 8, .40, ((125, 390), (129, 408), (138, 419), (146, 416), (150, 406))),
)


# The rear view has independent crests. Several overlap the centre in
# opposite directions, with the lower tips turning into the nape.
BACK_LOCKS = (
    (.0033, 11, .41, ((264, 78), (285, 94), (288, 116), (272, 137),
                     (244, 157), (222, 182), (219, 206), (237, 224), (264, 228))),
    (.0032, 11, .32, ((217, 93), (220, 114), (198, 130), (175, 151),
                     (166, 172), (170, 201), (190, 219), (202, 215))),
    (.0038, 12.3, .47, ((301, 105), (317, 123), (316, 147), (293, 166), (269, 174),
                       (249, 197), (241, 223), (253, 246), (275, 260), (274, 276))),
    (.0035, 10, .39, ((340, 132), (343, 157), (328, 178), (303, 187),
                     (286, 206), (281, 231), (303, 247), (319, 244))),
    (.0030, 8.4, .31, ((368, 161), (382, 188), (379, 214), (362, 228),
                      (360, 246), (379, 253), (395, 241))),
    (.0033, 10, .31, ((142, 145), (135, 177), (146, 202), (155, 225), (152, 255),
                     (162, 279), (182, 286), (201, 281))),
    (.0041, 11.5, .48, ((184, 191), (185, 220), (213, 239), (240, 249),
                       (262, 269), (251, 290), (220, 302), (196, 296), (181, 282))),
    (.0043, 12, .39, ((329, 205), (327, 235), (312, 261), (288, 281), (259, 294),
                     (232, 311), (221, 335), (230, 356), (249, 363))),
    (.0037, 10.5, .40, ((381, 256), (362, 263), (337, 277), (315, 291), (294, 305),
                       (284, 329), (292, 349), (315, 356), (329, 346))),
    (.0032, 9.6, .30, ((156, 266), (151, 292), (160, 319), (183, 333),
                      (205, 339), (215, 353), (209, 367))),
    (.0032, 9.1, .36, ((364, 315), (352, 338), (333, 356), (313, 364),
                      (286, 365), (269, 381), (269, 398), (282, 410))),
    (.0034, 9.4, .39, ((190, 339), (189, 360), (208, 376), (229, 385),
                      (251, 396), (255, 414), (243, 434))),
    (.0025, 8.7, .45, ((329, 375), (316, 391), (304, 406), (282, 418),
                      (267, 426), (252, 434), (239, 430))),
    (.0024, 8.8, .35, ((176, 374), (184, 394), (198, 405), (216, 413), (224, 431))),
    (.0023, 7.3, .32, ((200, 397), (218, 405), (241, 408), (258, 421),
                      (253, 435), (243, 441))),
    (.0038, 13.2, .54, ((289, 346), (278, 366), (269, 386), (258, 395),
                       (237, 409), (218, 418), (199, 420))),
    (.0034, 9.8, .40, ((274, 398), (271, 410), (261, 419), (246, 427),
                      (227, 437), (213, 436))),
)


def to_chart(p):
    delta = p - ORIGIN
    theta = math.atan2(delta.y, delta.x)
    phi = math.degrees(math.atan2(math.hypot(delta.x, delta.y), delta.z))
    return phi * math.cos(theta), phi * math.sin(theta)


def projected_locks(skin, sign):
    zbase = 1 + .95 * (.88597154617 - 1)
    px = .95 * .25824496150 / 724
    pz = .95 * .26291906834 / 724
    locks = []
    for i, (height, width, tint, controls) in enumerate(PROFILE_LOCKS):
        points = []
        for j, (x, y) in enumerate(controls):
            left = sign > 0
            offset_x = 2.6 * math.cos(.84 * i + .53 * j) if left else 0
            offset_y = 3.8 * math.sin(.67 * i + .26 * j) if left else 0
            a = .044 + (x + offset_x - 256) * px
            z = zbase + (362 - y - offset_y) * pz
            for shift in range(0, 19, 2):
                origin = Vector((a + shift * px, sign*.17, z))
                p, _, _, _ = skin.tree.ray_cast(origin, Vector((0, -sign, 0)), .18)
                if p is not None and sign * p.y >= .004:
                    break
            else:
                raise ValueError(f"Profile lock {i} misses the skin at {(x, y)} on {sign}")
            points.append(to_chart(p))
        locks.append((height, width, tint, points))
    return locks


def back_locks(scene, skin):
    plane = scene.objects["HEAD_BACK"]
    center = plane.matrix_world.translation
    width, height = plane.data.size
    pixel = plane.empty_display_size / max(width, height)
    locks = []
    for loft, spread, tint, controls in BACK_LOCKS:
        points = []
        for x, y in controls:
            origin = Vector((-.15, center.y + (width / 2 - x) * pixel,
                             center.z + (height / 2 - y) * pixel))
            point, _, _, _ = skin.tree.ray_cast(origin, Vector((1, 0, 0)), .18)
            if point is None:
                raise ValueError(f"Back lock misses the scalp at {(x, y)}")
            points.append(to_chart(point))
        locks.append((loft, spread, tint, points))
    return locks


def registered_loft(u, v):
    """Round off the silhouette while retaining the waves around the ears."""
    forelock = smoothstep((u - 5) / 30) * (1 - smoothstep((abs(v) - 12) / 25))
    crown = math.exp(-((u - 7) / 25) ** 2 - ((v + 8) / 34) ** 2)
    temple = math.exp(-((u + 9) / 29) ** 2 - ((abs(v) - 49) / 24) ** 2)
    occiput = math.exp(-((u + 53) / 35) ** 2 - (v / 32) ** 2)
    temple_trim = .25 if v < 0 else .57
    return max(.34, 1 - .57*forelock - .25*crown - temple_trim*temple - .18*occiput)


def colors():
    names = (
        ("Dense brown", (.030, .014, .007)),
        ("Dark chestnut", (.057, .029, .015)),
        ("Warm chestnut", (.082, .045, .024)),
        ("Golden brown", (.124, .072, .041)),
        ("Ash brown", (.099, .070, .047)),
        ("Muted grey", (.155, .132, .103)),
    )
    return [surface_mat(f"Profile waves | {name}", rgb, .48 + i*.014, .37)
            for i, (name, rgb) in enumerate(names)]


def waves(collection, skin, field, palette, guides, side):
    rng = random.Random({"L": 1842, "R": 1848, "Nape": 1845}[side])
    layer = curve_layer(collection, f"Scalp | {side} | Profile wave fibers", palette, .000135)
    for index, (height, width, tint, controls) in enumerate(guides):
        center = spline(controls, 10)
        vectors = np.gradient(center, axis=0)
        vectors /= np.linalg.norm(vectors, axis=1)[:, None]
        cross = np.column_stack((vectors[:, 1], -vectors[:, 0]))
        size = len(center)
        for _ in range(198):
            start = rng.randrange(0, size // 3)
            end = rng.randrange(max(start + 18, size * 3 // 4), size + 1)
            samples = range(start, end, 2)
            offset = rng.uniform(-1, 1)
            drift = rng.uniform(-.20, .21)
            layer_depth = rng.uniform(.18, 1)
            radius = rng.uniform(.61, 1.30)
            phase = rng.uniform(0, math.tau)
            points, radii = [], []
            for j, k in enumerate(samples):
                t = j / (len(samples) - 1)
                along = k / (size - 1)
                swell = math.sin(math.pi * along) ** .67
                local_width = width * (.51 + .48 * swell)
                crosswise = offset + drift * (t - .27) + .078 * math.cos(phase + along * (4.2 + index % 4))
                u, v = center[k] + cross[k] * local_width * crosswise
                edge, _, _, bed = field.at(u, v)
                if edge < -1.1:
                    if points:
                        break
                    continue
                shoulder = 1 - min(1, (abs(offset + .12)/1.1) ** 2.0)
                taper_start = .52 + .1 * layer_depth
                seen = len(points) / (len(samples) - 1)
                envelope = smoothstep(seen * 4) * (1 - .80 * smoothstep((t - taper_start) / (1 - taper_start)))
                crest = height * (.45 + .55 * swell) * layer_depth
                visible = smoothstep((edge + 2.1) / 9)
                rise = bed + visible * shoulder * envelope * crest - .0005 * (1 - envelope)
                points.append(field.position(skin, u, v, rise))
                radii.append(radius * (.028 + .972 * (1 - smoothstep((t - .56) / .44))))
            if len(points) < 7:
                continue
            ridge = math.exp(-((offset + .22) / .52) ** 2)
            light = (.14 + .39 * tint) * ridge
            silver = .062 * ridge if side != "Nape" and index in (3, 4, 5) else .007 * ridge
            weights = (.13 - .10 * ridge, .42 - .33 * ridge, .37, .08 + .09*ridge + light,
                       .12 * ridge * tint, silver)
            add_fiber(layer, points, radii, rng.choices(range(6), weights)[0])


def forehead_fibers(collection, skin, field, palette):
    """Sparse, short transitional roots along the upper forehead."""
    rng = random.Random(1869)
    layer = curve_layer(collection, "Scalp | Fine frontal roots", palette, .000065)
    for i, a in enumerate(field.outline):
        b = field.outline[(i + 1) % len(field.outline)]
        if a[0] < 7 or abs(a[1]) > 79:
            continue
        tangent = (b - a) / np.linalg.norm(b - a)
        inward = np.array((-tangent[1], tangent[0]))
        for _ in range(10):
            start = a + (b - a) * rng.random() + inward * rng.uniform(-1.45, 3.4)
            _, dx, dy, _ = field.at(*start)
            flow = np.array((dx, dy))
            direction = flow + (1.2 - min(.8, np.dot(flow, inward))) * inward
            direction /= np.linalg.norm(direction)
            length = rng.uniform(4.5, 9.1)
            diameter = rng.uniform(.50, 1.18)
            points, radii = [], []
            for j in range(9):
                t = j / 8
                u, v = start + length * t * direction + 1.2 * t * (1 - t) * tangent
                p, n = skin.scalp(u, v)
                lift = -.000052 + .00041 * math.sin(.91 * math.pi * t)
                points.append(p + n * lift)
                radii.append(diameter * (.02 + .98 * (1 - smoothstep((t - .45)/.55))))
            shade = 1 if rng.random() > .28 else 4
            add_fiber(layer, points, radii, shade)


def build(scene):
    bpy.context.window.scene = scene
    skin = Skin(scene)
    sides = [(name, projected_locks(skin, sign)) for name, sign in (("R", -1), ("L", 1))]
    sides.append(("Nape", back_locks(scene, skin)))
    profile = tuple((height, width, guide) for _, locks in sides for height, width, _, guide in locks)
    field = ScalpField(LOCKS[:10] + profile, front_root_falloff=1.6, loft_scale=registered_loft)
    scalp = new_collection(scene, "Scalp")
    brows = new_collection(scene, "Brows")
    palette = colors()
    make_cap(scalp, skin, field)
    scalp_fibers(scalp, skin, field, random.Random(1864), palette)
    lock_fibers(scalp, skin, field, random.Random(1866), palette, (
        (0, 5, "Forelock"), (5, 10, "Small sweep"),
    ))
    for side, guides in sides:
        waves(scalp, skin, field, palette, guides, side)
    edge_fibers(scalp, skin, field, random.Random(1868), palette)
    forehead_fibers(scalp, skin, field, palette)
    brow_colors = brow_palette()
    for side in (-1, 1):
        eyebrow(brows, skin, side, random.Random(1861 + side), brow_colors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    output = args.output.resolve()
    if output == Path(bpy.data.filepath).resolve():
        raise ValueError("Choose a separate output for the updated waves")
    build(bpy.data.scenes["WORK"])
    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True)


if __name__ == "__main__":
    main()
