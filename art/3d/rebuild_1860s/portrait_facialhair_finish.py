"""Finish the editable 1860s portrait groom in its neutral head coordinates."""

import numpy as np

from facial_pose import coordinates, smoothstep
from whisker_contact import strand_layout


MARKER = "1860s portrait facial hair finish"
MOUSTACHES = ("Moustache.L", "Moustache.R")
WHISKERS = ("Side whiskers.L", "Side whiskers.R")


def moustache_offset(points, starts, counts, owners, arc):
    side = np.sign(np.median(points[starts, 1]))
    root = points[starts][owners]
    x, y, z = points.T
    lateral = side * y
    root_lateral = side * root[:, 1]
    fraction = (np.arange(len(points)) - starts[owners]) / (counts[owners] - 1)
    # Leave the follicle and the shaft through the skin at their fitted positions.
    exposed = smoothstep(.00085, .004, arc)
    length = arc[(starts + counts - 1)[owners]]
    spread = smoothstep(.016, .028, length)
    curl = spread * smoothstep(.031, .048, lateral) * smoothstep(.56, .97, fraction)
    inner = 1 - smoothstep(.013, .029, lateral)
    arch = np.sin(np.pi * fraction) ** 2
    ridge = np.sin(1030 * root_lateral + 1250 * (root[:, 2] - .891) + .6 * side)
    ridge += .38 * np.sin(4050 * root_lateral - 740 * (root[:, 2] - .891))
    # A convex core in profile and a rounded, rising curl crossing each chop.
    # Modulate the crown of the sweep by follicle position to resolve small locks.
    offset = np.empty_like(points)
    barrel = np.exp(-((z - .8868) / .009) ** 2)
    offset[:, 0] = (.0036 * barrel * inner * arch + .0011 * curl
                    + (.00040 + .00056 * ridge) * arch)
    offset[:, 1] = side * (.00165 * curl + .00052 * ridge * arch * inner)
    lower_lip_edge = inner * smoothstep(.878, .885, z) * smoothstep(.37, .9, fraction)
    offset[:, 2] = .0039 * curl + .00068 * ridge * arch + .0015 * lower_lip_edge
    # Roll the lower rim under the forward crown, after it has left the lip.
    edge = inner * smoothstep(.101, .106, x) * (1 - smoothstep(.879, .885, z))
    offset[:, 0] -= .0015 * edge * smoothstep(.56, .95, fraction)
    return offset * exposed[:, None]


def finish_moustache(obj):
    keys = obj.data.shape_keys.key_blocks
    basis = coordinates(obj.data.shape_keys.reference_key)
    matrix = np.array(obj.matrix_world)
    linear = matrix[:3, :3]
    points = basis @ linear.T + matrix[:3, 3]
    layout = strand_layout(obj, points)
    offset = moustache_offset(points, *layout)
    delta = offset @ np.linalg.inv(linear).T
    # Apply a common local offset to each editable key so the existing
    # expression and lag deltas still run from the same driver controls.
    for key in keys:
        key.data.foreach_set("co", np.asarray(coordinates(key) + delta, dtype=np.float32).ravel())

    starts, counts, _, _ = layout
    tips = points[starts + counts - 1] + offset[starts + counts - 1]
    for i, strand in enumerate(obj.data.splines):
        count = len(strand.points)
        strand.points[count - 1].radius *= .65
        strand.points[count - 2].radius *= .83
        # Keep a few lighter fibers on the slender locks crossing the chops.
        _, y, z = tips[i]
        if abs(y) > .041 and z > .866 and strand.material_index in (2, 3):
            strand.material_index += 1


def finish_whiskers(obj):
    matrix = np.array(obj.matrix_world)
    points = coordinates(obj.data.shape_keys.reference_key)
    points = points @ matrix[:3, :3].T + matrix[:3, 3]
    starts, counts, _, _ = strand_layout(obj, points)
    roots = points[starts]
    x, _, z = roots.T
    # Break up the light stripe in front of the ear and carry the silver
    # farther onto the cheek with the curl field.
    texture = .5 + .5 * np.sin(3280 * x + 2790 * z)
    ear = (1 - smoothstep(.044, .054, x)) * smoothstep(.844, .879, z)
    cheek = (smoothstep(.047, .062, x) * smoothstep(.852, .872, z)
             * (1 - smoothstep(.888, .912, z)))
    for index, strand in enumerate(obj.data.splines):
        color = strand.material_index
        if color >= 6 and texture[index] < .92 * ear[index]:
            strand.material_index = color - 1
        elif color in (4, 5) and counts[index] == 24 and texture[index] < .66 * cheek[index]:
            strand.material_index = color + 1


def apply(scene):
    """Finish Whiskers after the facial keys are present and at frame 1."""
    groom = scene.collection.children["Whiskers"].all_objects
    for name in MOUSTACHES + WHISKERS:
        obj = groom[name]
        if obj.get(MARKER):
            continue
        if name in MOUSTACHES:
            finish_moustache(obj)
        else:
            finish_whiskers(obj)
        obj[MARKER] = True
