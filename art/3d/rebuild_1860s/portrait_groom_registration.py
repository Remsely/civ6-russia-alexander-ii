"""Register the editable portrait groom against the front and both profiles."""

import bpy
import numpy as np
from mathutils import Vector

from facial_pose import coordinates, smoothstep
from portrait_motion_review import positions
from scalp_groom import HAIRLINE, ORIGIN, Skin
from whisker_contact import strand_layout


MARKER = "1860s portrait groom registration"
DOUBLE_TEMPLE_MARKER = "1860s portrait temple inflection"
# Polar adjustments to the scalp chart where the observed contour departs
# from the modeling sheets. Angles increase toward Alexander's left ear.
# The two ear openings have separate anchors and join the original nape.
HAIRLINE_ADJUSTMENT = (
    (0, 2.0), (18, .5), (38, -1.4), (53, -3.3), (65, -5.6), (75, -4.0),
    (82, 1.0), (89, 4.8), (96, 6.1), (104, 5.1), (109, 5.6), (114, 8.2),
    (120, 11.5), (126, 7.4), (131, 4.5), (140, 1.0), (149, 0.),
    (190, 0.), (212, 1.0), (225, 2.0), (232, 3.4), (239, 7.8),
    (246, 11.5), (253, 7.4), (261, 6.7), (270, 4.7), (279, 0.),
    (285, -2.5), (294, 2.2), (308, .9), (325, -2.9), (345, .5), (360, 2.0),
)


def bump(value, center, width):
    return np.exp(-.5 * ((value - center) / width) ** 2)


def scalp_offset(points, skin):
    origin = np.asarray(ORIGIN)
    relative = points - origin
    x, y, z = relative.T
    theta = np.mod(np.degrees(np.arctan2(y, x)), 360)
    polar = np.degrees(np.arctan2(np.hypot(x, y), z))
    azimuths, slopes = np.asarray(HAIRLINE_ADJUSTMENT).T
    outline = sorted((*HAIRLINE, (360, HAIRLINE[0][1])))
    old_azimuths, edge = np.asarray(outline).T
    distance = polar - np.interp(theta, old_azimuths, edge)
    anchoring = bump(distance, 0, 18) * smoothstep(8, 28, polar)
    mapped = np.radians(polar + anchoring * np.interp(theta, azimuths, slopes))
    # Bring the edge forward behind each pinna. This is deeper in the
    # chart than the arch over the helix, so it leaves both rims visible.
    mastoid = smoothstep(112, 131, polar)*(1 - smoothstep(150, 160, polar))
    azimuth = theta + mastoid*(1.4*bump(theta, 239, 9) - 9.4*bump(theta, 124, 10))
    # Turn the left temple forward through the middle of its recession.
    # Work in the already-fitted polar chart and ramp across a broad band
    # of azimuths so the supporting cap stays continuous at the boundary.
    height = np.degrees(mapped)
    temple_height = smoothstep(48, 59, height)*(1 - smoothstep(88, 97, height))
    left_temple = smoothstep(42, 66, azimuth)*(1 - smoothstep(86, 106, azimuth))
    azimuth = np.radians(azimuth - 7.4*left_temple*temple_height*bump(height, 78, 13))
    directions = np.column_stack((np.cos(azimuth)*np.sin(mapped),
                                  np.sin(azimuth)*np.sin(mapped), np.cos(mapped)))

    # Relief follows the swept lock over the forehead. The lobe starts
    # behind the edge where the root bed is already above the skin.
    front_u = 256 + points[:, 1] / (.249773115 / 724)
    front_v = 362 + (.891672969 - points[:, 2]) / (.249773115 / 724)
    crest = 87 + .0008 * (front_u-223)**2 + 6*np.sin((front_u-205)/34)
    volume = (.0023*bump(front_u, 216, 57)*bump(front_v, crest, 15)
              + .00125*bump(front_u, 172, 25)*bump(front_v, 94, 12))
    volume *= smoothstep(.023, .061, points[:, 0]) * smoothstep(-2, 11, -distance)
    volume -= .0052*bump(front_u, 295, 36)*bump(front_v, 55, 16)

    radii = np.linalg.norm(relative, axis=1)
    before = relative / radii[:, None]
    offset = np.zeros_like(points)
    active = np.flatnonzero((np.linalg.norm(directions-before, axis=1) > .0012)
                            | (np.abs(volume) > .000025))
    for index in active:
        ray = Vector(before[index])
        ray_after = Vector(directions[index])
        _, _, _, distance_before = skin.tree.ray_cast(ORIGIN, ray, .17)
        _, _, _, distance_after = skin.tree.ray_cast(ORIGIN, ray_after, .17)
        if distance_before is None or distance_after is None:
            raise ValueError("Registered scalp chart leaves the head surface")
        radial_lift = radii[index] - distance_before
        relief = max(-.85*max(0, radial_lift),
                     volume[index] * smoothstep(0, .0016, radial_lift))
        offset[index] = directions[index] * (distance_after + radial_lift + relief) - relative[index]
    return offset


def moustache_offset(points, arc, fraction, side):
    x, y, z = points.T
    lateral = side*y
    # Cross sections drawn through the crest, turn, and tip. Bring the
    # free shafts into an increasingly narrow bundle along that roll.
    span = (.021, .028, .034, .041, .047, .053)
    axis_z = np.interp(lateral, span, (.8807, .8781, .8741, .8744, .8779, .883))
    axis_x = np.interp(lateral, span, (.100, .0953, .0917, .0866, .0812, .076))
    roll = smoothstep(.023, .047, lateral) * smoothstep(.35, .90, fraction)
    free_shaft = smoothstep(.0019, .0060, arc)
    offset = np.zeros_like(points)
    # Near the lip the lobes are domed and lean forward. Preserve the
    # existing space at their base through every speech shape key.
    core = bump(lateral, .018, .012)*bump(z, .885, .006)*np.sin(np.pi*fraction)**2
    lip_edge = bump(lateral, .018, .008)*(1 - smoothstep(.880, .887, z))*smoothstep(.36, .87, fraction)
    offset[:, 0] = .0012*core + .0013*lip_edge + np.clip(.30*(axis_x-x), -.0010, .0018)*roll
    spread = .0013*(1 - smoothstep(.043, .048, lateral))
    offset[:, 1] = side*(spread*roll + .00055*core)
    offset[:, 2] = (.0018*lip_edge + np.clip(.57*(axis_z-z), -.0026, .0026)*roll
                    - .0015*roll*smoothstep(.876, .886, z))
    # Raise the free lower rim over the middle of the upper lip. The
    # central part under the nose and the lateral turn are outside this band.
    lip_height = smoothstep(.877, .879, z)*(1 - smoothstep(.882, .883, z))
    central_rim = (1 - smoothstep(.007, .012, lateral))*lip_height*smoothstep(.49, .84, fraction)
    offset[:, 2] += .00065*central_rim
    return offset * free_shaft[:, None], 1 - .34*roll*free_shaft


def whisker_offset(points, arc, fraction, side):
    x, y, z = points.T
    exposed = smoothstep(.0017, .0061, arc)
    # Inside edge of the chop curves around to the cheek. The lower
    # part of each clump moves away from the chin and around the jaw.
    jaw = bump(z, .864, .009)*smoothstep(.065, .088, x)
    sideburn = bump(z, .911, .014)*bump(x, .055, .011)
    comb = np.sin(1140*x+497*z)*np.sin(np.pi*fraction)**2
    offset = np.zeros_like(points)
    offset[:, 0] = -.0010*jaw + .00055*comb*sideburn
    offset[:, 1] = side*(.0007*jaw + .00042*sideburn)
    offset[:, 2] = .0006*jaw + .00045*comb*sideburn
    return offset*exposed[:, None], 1 - .19*sideburn*exposed


def retain_shaft_spacing(points, offset, starts, owners):
    """Leave room for pose-dependent changes in unusually wide sample steps."""
    neutral_step = np.linalg.norm(np.diff(points, axis=0, prepend=points[:1]), axis=1)
    shift_step = np.linalg.norm(np.diff(offset, axis=0, prepend=offset[:1]), axis=1)
    allowed = np.clip((.00283-neutral_step) / np.maximum(1e-10, shift_step), 0, 1)
    allowed[starts] = 1
    return offset * np.minimum.reduceat(allowed, starts)[owners, None]


def write_offset(obj, offset):
    local = offset @ np.linalg.inv(np.array(obj.matrix_world)[:3, :3]).T
    keys = obj.data.shape_keys
    if keys:
        # A common offset to every key preserves the existing facial and
        # lag deltas. The contact-sized root section receives zero offset.
        for key in keys.key_blocks:
            key.data.foreach_set("co", np.asarray(coordinates(key)+local, dtype="f").ravel())
        obj.data.update_tag()
    elif obj.type == "MESH":
        co = np.empty(local.shape, dtype="f")
        obj.data.vertices.foreach_get("co", co.ravel())
        co += local
        obj.data.vertices.foreach_set("co", co.ravel())
        obj.data.update()
    else:
        start = 0
        for strand in obj.data.splines:
            end = start + len(strand.points)
            co = np.empty((end-start, 4), dtype="f")
            strand.points.foreach_get("co", co.ravel())
            co[:, :3] += local[start:end]
            strand.points.foreach_set("co", co.ravel())
            start = end
        obj.data.update_tag()


def double_temple_offset(points, skin):
    """Turn the upper and lower parts of the registered left temple separately."""
    origin = np.asarray(ORIGIN)
    relative = points - origin
    x, y, z = relative.T
    radius = np.linalg.norm(relative, axis=1)
    azimuth = np.degrees(np.arctan2(y, x))
    polar = np.degrees(np.arctan2(np.hypot(x, y), z))
    wing = smoothstep(29, 61, azimuth)*(1 - smoothstep(87, 119, azimuth))
    height = smoothstep(43, 49, polar)*(1 - smoothstep(91, 99, polar))
    turn = 9*bump(polar, 51, 6) - 7*bump(polar, 77, 12)
    # The two turns meet at the middle landmark in the left profile.
    # Reduce the shift there to retain the existing bend.
    change = wing*height*turn*(1 - bump(polar, 64, 3))
    active = np.flatnonzero(np.abs(change) > 1e-6)
    az = np.radians(azimuth[active] + change[active])
    phi = np.radians(polar[active])
    directions = np.column_stack((np.cos(az)*np.sin(phi), np.sin(az)*np.sin(phi), np.cos(phi)))
    fitted = points.copy()
    for index, direction in zip(active, directions):
        _, _, _, before = skin.tree.ray_cast(ORIGIN, Vector(relative[index]/radius[index]), .17)
        _, _, _, after = skin.tree.ray_cast(ORIGIN, Vector(direction), .17)
        if before is None or after is None:
            raise ValueError("Temple remap missed the scalp")
        carry = radius[index] - before
        fitted[index] = origin + direction*(after + carry)
    return fitted - points


def apply_double_temple(work):
    """Fit the left temple on a portrait whose initial groom has been registered."""
    if work.get(DOUBLE_TEMPLE_MARKER):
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
            offset = double_temple_offset(points, skin)
            if np.any(offset):
                offsets[obj] = offset
        for obj, offset in offsets.items():
            write_offset(obj, offset)
        work[DOUBLE_TEMPLE_MARKER] = True
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()


def apply(work):
    """Fit the scalp bed, crown and free facial fibers in the neutral pose."""
    if work.get(MARKER):
        apply_double_temple(work)
        return
    window = bpy.context.window
    previous, frame = window.scene, work.frame_current
    try:
        window.scene = work
        work.frame_set(1)
        bpy.context.view_layer.update()
        skin = Skin(work)
        graph = bpy.context.evaluated_depsgraph_get()
        for obj in work.collection.children["Scalp"].all_objects:
            points, _, _ = positions(obj, graph)
            write_offset(obj, scalp_offset(points, skin))

        for obj in work.collection.children["Whiskers"].all_objects:
            points, _, _ = positions(obj, graph)
            starts, counts, owners, arc = strand_layout(obj, points)
            fraction = (np.arange(len(points))-starts[owners]) / (counts[owners]-1)
            side = 1 if obj.name.endswith(".L") else -1
            fit = moustache_offset if obj.name.startswith("Moustache.") else whisker_offset
            offset, radius = fit(points, arc, fraction, side)
            offset = retain_shaft_spacing(points, offset, starts, owners)
            write_offset(obj, offset)
            for start, count, strand in zip(starts, counts, obj.data.splines):
                radii = np.empty(count, dtype="f")
                strand.points.foreach_get("radius", radii)
                strand.points.foreach_set("radius", np.asarray(radii*radius[start:start+count], dtype="f"))
        apply_double_temple(work)
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
