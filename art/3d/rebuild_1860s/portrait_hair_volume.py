"""Fit the 1860s scalp outline and sculpt the registered groom's wave masses."""

import numpy as np
import bpy
from mathutils import Vector

from facial_pose import smoothstep
from portrait_groom_registration import bump, write_offset
from portrait_motion_review import positions
from scalp_groom import ORIGIN, Skin, spline
from whisker_contact import strand_layout


MARKER = "1860s portrait scalp volume"
# The profile axes point forward on both sides. Values are image rows
# followed by the signed forward correction, in matching reference pixels.
RIGHT_TEMPLE = ((90, 0), (103, -4), (126, -24), (150, -24), (174, -11),
                (198, 1), (224, 11), (246, 9), (262, 0))
LEFT_TEMPLE = ((89, 0), (103, -8), (127, -17), (150, -15), (176, -6),
               (199, 6), (224, 9), (245, 5), (264, 0))

# Crests drawn in the four registered scalp projections. Each ridge has
# its own taper, width and opposing groove on the inside of the turn.
FRONT = (
    (1.75, 12, ((145, 108), (173, 80), (198, 73), (225, 93), (253, 105), (292, 94), (321, 89))),
    (1.52, 11, ((100, 154), (124, 131), (144, 104), (163, 86), (186, 73))),
    (1.50, 12, ((335, 116), (361, 132), (375, 155), (386, 183), (404, 197), (423, 190))),
    (1.68, 11, ((80, 189), (96, 210), (115, 213), (127, 197))),
    (1.18, 10, ((84, 226), (97, 244), (111, 249), (123, 240))),
    (1.34, 11, ((376, 214), (387, 235), (403, 243), (419, 227))),
)
RIGHT = (
    (2.12, 13, ((253, 78), (228, 91), (217, 121), (203, 146), (179, 163), (161, 166))),
    (2.28, 13, ((184, 153), (163, 176), (167, 199), (188, 216), (215, 214), (229, 199))),
    (2.14, 13, ((135, 178), (121, 202), (134, 222), (157, 228), (180, 217))),
    (2.16, 12, ((108, 230), (91, 258), (100, 283), (124, 291), (144, 281))),
    (1.81, 12, ((87, 283), (85, 311), (102, 333), (125, 335), (144, 320))),
    (1.62, 11, ((105, 332), (102, 357), (118, 380), (139, 386), (149, 376))),
)
LEFT = (
    (2.70, 14, ((299, 83), (292, 112), (303, 143), (301, 171), (284, 190), (270, 191))),
    (2.86, 13, ((251, 183), (244, 205), (259, 224), (280, 226), (304, 213))),
    (2.23, 11, ((249, 219), (248, 239), (261, 252), (279, 251), (296, 239))),
    (2.15, 14, ((352, 142), (366, 163), (367, 189), (349, 209), (326, 218))),
    (2.37, 14, ((385, 212), (401, 240), (390, 267), (365, 283), (344, 285))),
    (2.22, 13, ((425, 257), (418, 286), (400, 308), (375, 320), (355, 315))),
    (1.91, 12, ((414, 321), (401, 344), (378, 360), (354, 368))),
    (1.56, 11, ((394, 370), (380, 394), (359, 403))),
)
BACK = (
    (2.10, 15, ((277, 67), (296, 91), (292, 119), (271, 148), (241, 164), (225, 188))),
    (2.05, 16, ((204, 111), (182, 138), (174, 164), (183, 189), (206, 212))),
    (2.40, 15, ((345, 161), (342, 187), (319, 207), (287, 222), (271, 246), (275, 267))),
    (2.26, 14, ((199, 212), (205, 244), (232, 258), (253, 275), (251, 298), (226, 315), (198, 312))),
    (2.21, 16, ((361, 240), (341, 263), (313, 282), (292, 304), (294, 326), (320, 342))),
    (1.90, 15, ((164, 274), (168, 303), (188, 325), (218, 343), (231, 366), (228, 390))),
    (1.61, 14, ((305, 353), (291, 374), (266, 391), (240, 413), (209, 422))),
)


def pixel_projection(scene, plane_name, points):
    plane = scene.objects[plane_name]
    width, height = plane.data.size
    unit = plane.empty_display_size / max(width, height)
    relative = points - np.array(plane.matrix_world.translation)
    axes = {"HEAD_FRONT": (1, 1), "HEAD_RIGHT": (0, 1),
            "HEAD_LEFT": (0, -1), "HEAD_BACK": (1, -1)}
    index, sign = axes[plane_name]
    return np.column_stack((width/2 + sign*relative[:, index]/unit,
                            height/2 - relative[:, 2]/unit))


def wave_field(pixels, guides, comb=None):
    relief = np.zeros(len(pixels))
    for height, width, controls in guides:
        crest = spline(controls, 5)
        tangent = np.gradient(crest, axis=0)
        tangent /= np.linalg.norm(tangent, axis=1)[:, None]
        lo, hi = crest.min(axis=0)-3*width, crest.max(axis=0)+3*width
        active = np.flatnonzero(((pixels > lo) & (pixels < hi)).all(axis=1))
        for start in range(0, len(active), 8192):
            rows = active[start:start+8192]
            vector = pixels[rows, None, :] - crest
            distance = np.einsum("ijk,ijk->ij", vector, vector)
            index = distance.argmin(axis=1)
            normal = tangent[index, ::-1]*[-1, 1]
            side = np.sum(normal*vector[np.arange(len(rows)), index], axis=1)/width
            core = distance[np.arange(len(rows)), index]/width**2
            envelope = np.sin(np.pi*index/(len(crest)-1))**.7
            relief[rows] += height*envelope*np.exp(-.5*core)*(1-.96*side**2)
            if comb is not None:
                # A direction without arrow sign. The strand chooses the
                # direction that retains the order of its own samples.
                tx, ty = tangent[index].T
                weight = height*envelope*np.exp(-.70*core)
                comb[rows] += weight[:, None]*np.column_stack((tx*tx-ty*ty, 2*tx*ty))
    return .001 * np.clip(relief, -1.4, 3.1)


def temple_direction(scene, points):
    x, y, z = points.T
    azimuth = np.arctan2(y, x-ORIGIN.x)
    tilt = np.arctan2(np.hypot(x-ORIGIN.x, y), z-ORIGIN.z)
    # Recess the upper corners, then turn the lower temples forward
    # through the wave above the ear. Rotating on the scalp preserves
    # the forehead under the newly exposed portions of the hairline.
    shift = np.zeros(len(x))
    for side, rows, center in ((-1, RIGHT_TEMPLE, 255), (1, LEFT_TEMPLE, 511-246)):
        view = "HEAD_RIGHT" if side < 0 else "HEAD_LEFT"
        px, py = pixel_projection(scene, view, points).T
        forward = px if side < 0 else 511-px
        heights, moves = np.asarray(rows).T
        correction = np.interp(py, heights, moves)
        correction *= bump(forward, center, 40) * smoothstep(.016, .042, side*y)
        shift -= side * .0083 * correction
    front_x, front_y = pixel_projection(scene, "HEAD_FRONT", points).T
    # Draw the cut-off stump at the right corner up into the sweeping edge.
    # The turn relaxes well before the loose tips along the ear rim.
    tilt += .044*bump(front_x, 179, 18)*bump(front_y, 111, 17)*smoothstep(.048,.072,x)
    # Turn the lower occipital locks inward between the mastoids. This
    # leaves the front and the hair immediately above either ear intact.
    rear = (1-smoothstep(-.017, .007, x))*smoothstep(327, 378, front_y)
    rear *= (1-smoothstep(420, 453, front_y))*smoothstep(.008, .032, abs(y))
    shift += np.sign(y)*.115*rear
    azimuth += shift
    return np.column_stack((np.sin(tilt)*np.cos(azimuth), np.sin(tilt)*np.sin(azimuth), np.cos(tilt)))


def loft(scene, points, directions):
    dx, dy, _ = directions.T
    front = smoothstep(.12, .63, dx)
    right = smoothstep(.20, .79, -dy)
    left = smoothstep(.20, .79, dy)
    back = smoothstep(.15, .80, -dx)
    u, v = pixel_projection(scene, "HEAD_FRONT", points).T
    # The raised sweep has two shoulders and a flattened portion at the
    # part, so the highest point occupies a span instead of a cone.
    broad = (
        -.0017*bump(u, 217, 30)*bump(v, 50, 12)
        +.0022*bump(u, 247, 22)*bump(v, 53, 12)
        +.0016*bump(u, 173, 32)*bump(v, 76, 19)
        +.0070*bump(u, 98, 24)*bump(v, 160, 32)
        +.0032*bump(u, 412, 22)*bump(v, 180, 32)
        -.0014*bump(u, 425, 16)*bump(v, 235, 21)
    )*(1-back)
    broad -= .0024*back*bump(v, 231, 53)
    # Front and back agree on narrower upper temples and a fuller band
    # below the high turn. Keep the curve asymmetric along the right ear.
    heights = (85, 105, 125, 145, 165, 185, 205, 225, 241, 255, 273)
    right_profile = np.interp(v, heights, (0, -2.5, -3, -1.1, .6, 1.3, 1.8, 3.0, 4.0, 3.7, 0))
    left_profile = np.interp(v, heights, (0, -2.2, -3, -3.8, -4.3, -3.6, -1.2, .5, 2.8, 2.8, 0))
    broad += .001*(right*right_profile + left*left_profile)
    # The opposite orthographic views share their horizontal extrema.
    # Fit only the two bands where their silhouette corrections agree.
    rear_x, rear_y = pixel_projection(scene, "HEAD_BACK", points).T
    upper = bump(rear_y, 120, 17)*(1-smoothstep(143, 157, rear_y))
    broad -= .0025*right*bump(rear_x, 407, 24)*upper
    broad += .0041*left*bump(rear_x, 100, 24)*bump(rear_y, 250, 13)
    sources = ((front, "HEAD_FRONT", FRONT), (right, "HEAD_RIGHT", RIGHT),
               (left, "HEAD_LEFT", LEFT), (back, "HEAD_BACK", BACK))
    return broad, sources


def comb_shafts(scene, points, sources, layout):
    starts, counts, owners, arc = layout
    lengths = arc[starts+counts-1][owners]
    along = arc / np.maximum(.000001, lengths)
    normal = (points - np.array(ORIGIN))/np.array([.069, .058, .061])**2
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    exposed = smoothstep(.0015, .007, arc)*(1 - .56*smoothstep(.82, 1, along))
    warp = np.zeros_like(points)
    for facing, name, guides in sources:
        pixels = pixel_projection(scene, name, points)
        comb = np.zeros((len(points), 2))
        wave_field(pixels, guides, comb)
        strength = smoothstep(.05, 1.5, np.linalg.norm(comb, axis=1))
        angle = .5*np.arctan2(comb[:, 1], comb[:, 0])
        direction = np.column_stack((np.cos(angle), np.sin(angle)))
        accumulated = np.zeros_like(pixels)
        for step in range(1, int(counts.max())):
            ids = starts[counts>step]+step
            previous = ids-1
            old = pixels[ids] - pixels[previous]
            aim = direction[ids].copy()
            alignment = np.sum(old*aim, axis=1)
            length = np.linalg.norm(old, axis=1)
            aim *= np.where(alignment < 0, -1, 1)[:, None]
            compatible = smoothstep(.19, .62, abs(alignment)/np.maximum(length, 1e-7))
            difference = length[:, None]*aim - old
            accumulated[ids] = .86*accumulated[previous] + difference*(strength[ids]*compatible)[:, None]
        size = np.linalg.norm(accumulated, axis=1)
        accumulated *= (6.7/np.maximum(6.7,size))[:, None]
        plane = scene.objects[name]
        unit = plane.empty_display_size / max(plane.data.size)
        projected = np.zeros_like(points)
        axis, sign = {"HEAD_FRONT": (1,1), "HEAD_RIGHT": (0,1),
                      "HEAD_LEFT": (0,-1), "HEAD_BACK": (1,-1)}[name]
        projected[:, axis] = sign*unit*accumulated[:, 0]
        projected[:, 2] = -unit*accumulated[:, 1]
        projected -= np.sum(projected*normal,axis=1)[:,None]*normal
        warp += projected*(.82*exposed*facing)[:,None]
    warp[starts] = 0
    return warp


def temple_overlap(scene, obj, points, arc):
    """Tuck the crossing layer into the underside of each visible lock."""
    px, py = pixel_projection(scene, "HEAD_LEFT", points).T
    shows_left = smoothstep(.036, .052, points[:, 1])
    if obj.name == "Scalp | L | Profile wave fibers":
        # Crown fibers run diagonally under the part. Leave the separate
        # curl next to the hairline and tuck the crosswise ends behind it.
        fade = bump(px, 347, 29)*bump(py, 129, 27)
        fade *= smoothstep(295, 332, px)
        depth = .0032
    elif obj.name in ("Scalp | Left temple", "Scalp | Swept crown"):
        # Lower down the profile curl covers the base layer. Its ends
        # return into the crown before the start of the occipital sweep.
        fade = bump(px, 331, 27)*bump(py, 205, 35)*smoothstep(285, 311, px)
        depth = .0029
    else:
        return np.zeros(len(points))
    return depth * fade * shows_left * smoothstep(.0004, .0045, arc)


def change_volume(scene, obj, points, skin):
    relative = points - np.array(ORIGIN)
    radii = np.linalg.norm(relative, axis=1)
    before = relative/radii[:, None]
    after = temple_direction(scene, points)
    broad, sources = loft(scene, points, before)
    waves = sum(mask*wave_field(pixel_projection(scene, name, points), guides)
                for mask, name, guides in sources)
    active = np.flatnonzero((np.linalg.norm(after-before, axis=1) > .0001)
                            | (np.abs(broad)+np.abs(waves) > .000025))
    offset = np.zeros_like(points)
    for index in active:
        ray = Vector(before[index])
        new_ray = Vector(after[index])
        _, _, _, old_skin = skin.tree.ray_cast(ORIGIN, ray, .17)
        _, _, _, new_skin = skin.tree.ray_cast(ORIGIN, new_ray, .17)
        if old_skin is None or new_skin is None:
            raise ValueError("Hair mass adjustment leaves the scalp")
        lift = radii[index]-old_skin
        # Keep the scalp/skin contact point and the buried roots continuous.
        # The raised fibers receive more relief than the supporting bed.
        base = smoothstep(.00015, .0037, lift)
        crest = smoothstep(.00025, .0058, lift)
        change = max(-.59*max(lift, 0), broad[index]*base + waves[index]*crest)
        offset[index] = after[index]*(new_skin+lift+change)-relative[index]
    if obj.type == "CURVE":
        layout = strand_layout(obj, points)
        arc = layout[3]
        if not obj.name.endswith(("roots", "feathering")):
            offset += comb_shafts(scene, points, sources, layout)
        offset -= temple_overlap(scene, obj, points, arc)[:, None]*after
        # The cap is tessellated while this map is continuous. Seat each
        # root into the same support with clearance for the tessellation.
        seating = .00012*(1-smoothstep(0, .0026, arc))
        offset -= seating[:, None]*after
    return offset


def apply(work):
    """Reshape the scalp cap and editable curves, preserving the pose keys."""
    if work.get(MARKER):
        return
    window = bpy.context.window
    previous, frame = window.scene, work.frame_current
    try:
        window.scene = work
        work.frame_set(1)
        bpy.context.view_layer.update()
        skin = Skin(work)
        graph = bpy.context.evaluated_depsgraph_get()
        offsets = {}
        for obj in work.collection.children["Scalp"].all_objects:
            points, _, _ = positions(obj, graph)
            offsets[obj] = change_volume(work, obj, points, skin)
        for obj, offset in offsets.items():
            write_offset(obj, offset)
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
