"""Round the zygomatic transition and support the adjacent cheek."""

import bpy
import numpy as np

from facial_pose import smoothstep
from portrait_craniofacial_planes import map_points_on_cage
from portrait_eye_registration import FRONT_Z, PIXEL
from portrait_groom_registration import write_offset
from portrait_motion_review import positions


NAME = "Portrait | Malar and submalar volume"
CENTRE_X = .054


def cheek_volume(points):
    x, y, z = points.T
    row = 362 - (z - FRONT_Z) / PIXEL
    u = abs(y) / PIXEL
    forward = x - CENTRE_X
    theta = np.degrees(np.arctan2(abs(y), forward))
    radius = np.maximum(np.hypot(forward, y), 1e-9)

    def bell(value, centre, width):
        return np.exp(-.5 * ((value - centre) / width) ** 2)

    # The cross-section has a lateral prominence around 64 degrees.
    # Reduce it radially and turn into the side of the face more gradually.
    lateral = bell(row, 317, 22) * (
        -.00128 * bell(theta, 64, 9) + .00054 * bell(theta, 47, 9)
    )
    lateral -= .00053 * bell(row, 314, 15) * bell(theta, 64, 4.5)
    # Support the hollow beneath the malar fat pad and fade into the sideburn.
    submalar = .00082 * bell(row, 338, 18) * bell(theta, 47, 16)
    # End above the rooting line of the upper lip, including in the stern pose.
    hairline = 343 + .14 * np.clip(u - 55, -20, 40)
    above_moustache = 1 - smoothstep(hairline - 17, hairline, row)
    gate = (
        smoothstep(293, 309, row)
        * above_moustache
        * smoothstep(27, 38, theta)
        * (1 - smoothstep(77, 88, theta))
        * smoothstep(.022, .031, radius)
    )
    radial = (lateral + submalar) * gate / radius
    delta = np.column_stack((radial * forward, radial * y, np.zeros_like(z)))

    # Keep the break beside the ala while rounding its outer bank into the pad.
    fold = 29 + .43 * (row - 337) + .003 * (row - 337) ** 2
    delta[:, 0] += (
        .00037 * bell(u, fold + 7, 6) * bell(row, 334, 11)
        * smoothstep(323, 331, row) * above_moustache
        * smoothstep(25, 37, u) * smoothstep(.083, .094, x)
    )
    return delta


def apply(work):
    """Fit skin and whiskers in their shared rest space before articulation."""
    body = work.objects["Alexander II | Body"]
    if body.modifiers.get(NAME):
        return

    window = bpy.context.window
    previous_scene, frame = window.scene, work.frame_current
    center = np.array((.071, 0., FRONT_Z + (362 - 344) * PIXEL))
    extent = np.array((.048, .104, .052))
    lattice = bpy.data.lattices.new(NAME)
    cage = bpy.data.objects.new(NAME, lattice)
    modifier = None
    try:
        window.scene = work
        work.frame_set(1)
        lattice.points_u, lattice.points_v, lattice.points_w = 25, 53, 27
        lattice.interpolation_type_u = lattice.interpolation_type_v = lattice.interpolation_type_w = "KEY_BSPLINE"
        body.users_collection[0].objects.link(cage)
        cage.location, cage.scale = center, extent
        cage.hide_render, cage.hide_select, cage.display_type = True, True, "WIRE"
        for scene in bpy.data.scenes:
            for layer in scene.view_layers:
                if cage.name in layer.objects:
                    cage.hide_set(True, view_layer=layer)

        xyz = np.empty((len(lattice.points), 3), dtype="f")
        lattice.points.foreach_get("co", xyz.ravel())
        delta = cheek_volume(center + xyz * extent)
        lattice.points.foreach_set("co_deform", (xyz + delta / extent).astype("f").ravel())

        # Carry the neighbouring sideburns through the same soft rest-space
        # change. The common offsets preserve the existing expression deltas.
        sideburns = sorted(
            (obj for obj in work.collection.children["Whiskers"].all_objects
             if obj.name.startswith("Side whiskers.")),
            key=lambda obj: obj.name,
        )
        graph = bpy.context.evaluated_depsgraph_get()
        stations = [positions(obj, graph)[0] for obj in sideburns]
        offsets = map_points_on_cage(work, cage, np.concatenate(stations))
        strands = np.split(offsets, np.cumsum([len(points) for points in stations])[:-1])
        modifier = body.modifiers.new(NAME, "LATTICE")
        modifier.object = cage
        first_armature = next(i for i, mod in enumerate(body.modifiers) if mod.type == "ARMATURE")
        body.modifiers.move(len(body.modifiers) - 1, first_armature)
        for obj, offset in zip(sideburns, strands):
            write_offset(obj, offset)
    except Exception:
        if modifier:
            body.modifiers.remove(modifier)
        bpy.data.objects.remove(cage, do_unlink=True)
        bpy.data.lattices.remove(lattice)
        raise
    finally:
        work.frame_set(frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()
