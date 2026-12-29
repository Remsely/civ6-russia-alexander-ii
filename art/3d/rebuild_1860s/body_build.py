"""Build the editable Alexander II body from the CC0 Blender Studio bundle."""

import argparse
from bisect import bisect_right
import json
from math import cos, radians, sin
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector


REPO = Path(__file__).resolve().parents[3]
OUTPUT = REPO / "art/build/rebuild-1860s"
BUNDLE = OUTPUT / "body-source/human-base-meshes-bundle-v1.4.1/human_base_meshes_bundle.blend"
COLLECTION = "Body Male - Realistic"
SOURCE_MESH = "GEO-body_male_realistic"


def smoothstep(edge0, edge1, value):
    t = min(1.0, max(0.0, (value - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def profile(points):
    """Interpolate cross-section measurements without creating new extrema."""
    heights, values = tuple(zip(*points))
    dx = [b - a for a, b in zip(heights, heights[1:])]
    slopes = [(b - a) / width for a, b, width in zip(values, values[1:], dx)]
    tangents = [0.0]
    for left, right, dl, dr in zip(slopes, slopes[1:], dx, dx[1:]):
        wl, wr = 2 * dr + dl, dr + 2 * dl
        tangents.append((wl + wr) / (wl / left + wr / right) if left * right > 0 else 0.0)
    tangents.append(0.0)

    def value_at(z):
        i = max(0, min(len(dx) - 1, bisect_right(heights, z) - 1))
        t = min(1.0, max(0.0, (z - heights[i]) / dx[i]))
        return ((2 * t ** 3 - 3 * t ** 2 + 1) * values[i]
                + (t ** 3 - 2 * t ** 2 + t) * dx[i] * tangents[i]
                + (-2 * t ** 3 + 3 * t ** 2) * values[i + 1]
                + (t ** 3 - t ** 2) * dx[i] * tangents[i + 1])

    return value_at


def import_base_mesh(bundle):
    with bpy.data.libraries.load(str(bundle)) as (_, selected):
        selected.collections = [COLLECTION]
    collection = selected.collections[0]
    bpy.context.scene.collection.children.link(collection)
    collection.name = "Alexander II | Anatomy"
    bpy.context.view_layer.update()
    body = bpy.data.objects[SOURCE_MESH]
    eyes = [bpy.data.objects[f"{SOURCE_MESH}.eye.{side}"] for side in "LR"]
    return body, eyes


def normalize_body(body, eyes):
    from_world = body.matrix_world.inverted()
    points = [v.co.copy() for v in body.data.vertices]
    floor = min(p.z for p in points)
    height = max(p.z for p in points) - floor
    ankle = [p.y for p in points if 0.065 < (p.z - floor) / height < 0.075]
    ankle_center = (min(ankle) + max(ankle)) * 0.5

    def normalize(point):
        z = (point.z - floor) / height
        x = -(point.y - ankle_center) / height
        x -= 0.014 * smoothstep(0.801, 0.865, z)
        return Vector((x, point.x / height, z))

    for side, eye in zip("LR", eyes):
        to_original = from_world @ eye.matrix_world
        origin = normalize(to_original.translation)
        for vertex in eye.data.vertices:
            vertex.co = normalize(to_original @ vertex.co) - origin
        eye.parent = None
        eye.matrix_world = Matrix.Translation(origin)
        eye.name = f"Eye.{side}"
        eye.data.name = f"Eye.{side}"

    body.modifiers.clear()
    for vertex, point in zip(body.data.vertices, points):
        vertex.co = normalize(point)
    body.matrix_world = Matrix.Identity(4)
    body.name = "Alexander II | Body"
    body.data.name = "Alexander II | Continuous Body Cage"
    body.data.update()
    subdivision = body.modifiers.new("Surface preview", "SUBSURF")
    subdivision.levels = 1
    subdivision.render_levels = 2
    face_group = body.vertex_groups.new(name="Portrait transition | Z >= 0.801")
    face_group.add([v.index for v in body.data.vertices if v.co.z >= 0.801], 1.0, "REPLACE")


def fit_body(body):
    # Section offsets in fractions of H, read from the front and back silhouettes.
    shin_inset = profile([(0.0, .029), (.10, .029), (.19, .022), (.29, .018),
                          (.34, .016), (.41, .010), (.48, .004), (.52, 0.0)])
    shin_width = profile([(0, 1.0), (.10, 1.0), (.19, 1.08), (.28, 1.00), (.41, 1.0)])
    shin_center = profile([(0, .102), (.10, .102), (.19, .093), (.29, .076), (.41, .07)])
    leg_depth_offset = profile([(0, 0.0), (.07, 0.0), (.13, .004), (.21, -.004),
                                (.30, -.009), (.38, -.009), (.46, -.002), (.52, 0.0)])
    shin_front = profile([(.08, 0.0), (.13, .007), (.22, .008), (.32, .007),
                          (.39, .004), (.45, 0.0)])
    knee_height = profile([(0, 0.0), (.12, 0.0), (.26, .006), (.33, .006), (.44, 0.0)])

    trunk_width = profile([(.46, 1.0), (.54, .969), (.60, .916), (.65, .932),
                           (.70, .941), (.76, .957), (.81, .957), (.849, 1.0)])
    back_offset = profile([(.43, 0.0), (.52, -.007), (.62, -.010),
                           (.75, -.014), (.80, -.012), (.849, 0.0)])
    front_offset = profile([(.50, 0.0), (.58, .005), (.64, .002), (.75, -.005),
                            (.82, -.002), (.849, 0.0)])
    abdominal_fill = profile([(.49, 0.0), (.58, .001), (.635, .004), (.70, 0.0)])
    pectoral_relief = profile([(.67, 0.0), (.713, .003), (.755, -.007),
                               (.792, 0.0)])
    shoulder_drop = profile([(.58, 0.0), (.66, .005), (.73, .017), (.81, .020),
                             (.836, .014), (.851, 0.0)])
    arm_inset = profile([(.4, .016), (.46, .012), (.52, .007), (.58, .011),
                         (.65, .015), (.71, .011), (.79, .010), (.84, 0.0)])
    arm_setback = profile([(.4, .040), (.51, .040), (.57, .032), (.65, .019),
                           (.72, .009), (.79, 0.0)])
    arm_border = profile([(.4, .15), (.57, .145), (.62, .129), (.68, .110),
                          (.73, .104), (.81, .086)])

    for vertex in body.data.vertices:
        original_x, original_y, z = vertex.co
        sign = 1 if original_y >= 0 else -1
        y = abs(original_y)
        x = original_x
        if z >= .851 or (z >= .801 and y <= .050):
            continue

        arm = (smoothstep(.385, .417, z)
               * smoothstep(arm_border(z) - .008, arm_border(z) + .015, y))
        outer_neck = 1.0 - smoothstep(.776, .851, z) * (1.0 - smoothstep(.050, .078, y))
        foot_turn = radians(-19) * (1.0 - smoothstep(.024, .086, z))
        foot_y = y - .102
        x = cos(foot_turn) * x - sin(foot_turn) * foot_y
        y = .102 + sin(foot_turn) * original_x + cos(foot_turn) * foot_y
        leg = 1.0 - smoothstep(.445, .525, z)
        y -= shin_inset(z) * smoothstep(0.0, .028, y) * (1.0 - arm)
        y += (y + shin_inset(z) - shin_center(z)) * (shin_width(z) - 1.0) * leg
        x += leg_depth_offset(z) * (1.0 - arm)
        x += shin_front(z) * smoothstep(-.015, .040, original_x) * (1.0 - arm)
        height = z + knee_height(z) * (1.0 - arm)

        trunk = smoothstep(.46, .52, z) * (1.0 - arm) * outer_neck
        forward = smoothstep(.025, .082, original_x)
        dorsal = 1.0 - smoothstep(-.026, .020, original_x)
        x += trunk * (forward * front_offset(z) + dorsal * back_offset(z))
        # Lightly soften the pectoral ridge and carry the front of the abdomen forward.
        pectoral = smoothstep(.018, .049, y) * (1.0 - smoothstep(.074, .102, y))
        abdomen = 1.0 - smoothstep(.022, .077, y)
        x += trunk * forward * (pectoral * pectoral_relief(z) + abdomen * abdominal_fill(z))
        y *= 1.0 + trunk * (trunk_width(z) - 1.0)
        height -= shoulder_drop(z) * outer_neck * smoothstep(.035, .084, y)
        y -= arm * arm_inset(z)
        x -= arm * arm_setback(z)

        # Roll the hands toward the neutral wrist axes, leaving every digit separate.
        wrist_x, wrist_z = .079, .516
        wrist_pitch = radians(20) * arm * (1.0 - smoothstep(.499, .546, z))
        reach_x, reach_z = original_x - wrist_x, z - wrist_z
        x += (cos(wrist_pitch) - 1.0) * reach_x + sin(wrist_pitch) * reach_z
        height += (cos(wrist_pitch) - 1.0) * reach_z - sin(wrist_pitch) * reach_x
        height -= .01 * arm * (1.0 - smoothstep(.432, .506, z))
        # A little more flex toward the palm as the fingers leave the knuckles.
        finger_flex = arm * (1.0 - smoothstep(.427, .493, z))
        x -= .004 * finger_flex
        y -= .010 * finger_flex
        vertex.co = (x, sign * y, height)

    body.data.update()


def refine_collar(body):
    # Front and back share the same profile within the reference asymmetry.
    # Use transverse distance here so the lower collar edge meets the shoulder.
    collar_height = profile([
        (.028, 0.0), (.034, -.003), (.040, -.014), (.049, -.018),
        (.056, -.018), (.063, -.016), (.067, -.013), (.072, -.010),
        (.080, -.004), (.086, .000), (.092, .003), (.100, .007),
        (.109, .007), (.120, .002), (.132, 0.0),
    ])
    chest_depth = profile([
        (.588, 0.0), (.618, -.0025), (.641, -.0038), (.663, -.0019),
        (.683, .0008), (.697, .0037), (.713, -.0008), (.728, -.0021),
        (.755, 0.0), (.775, -.0007), (.797, -.0045), (.813, -.0045),
        (.832, -.0008), (.844, 0.0),
    ])
    changed = []
    for vertex in body.data.vertices:
        x, y_signed, z = vertex.co
        if z <= .588 or z >= .872:
            continue
        y = abs(y_signed)
        height_change = collar_height(y)
        fade_start = .750 + .028 * smoothstep(-.006, .003, height_change)
        low_collar = smoothstep(fade_start, .817, z)
        high_collar = 1.0 - smoothstep(.855, .872, z)
        jaw_clearance = 1.0 - smoothstep(.843, .866, z) * smoothstep(.047, .077, x)
        front_chest = smoothstep(.034, .078, x) * (1.0 - smoothstep(.067, .105, y))
        before = vertex.co.copy()
        vertex.co.x += front_chest * chest_depth(z)
        vertex.co.z += low_collar * high_collar * jaw_clearance * height_change
        delta = vertex.co - before
        if delta.length_squared > 0:
            changed.append((vertex.index, tuple(delta)))
    body.data.update()
    return changed


def clay_material():
    material = bpy.data.materials.new("Anatomy | Clay")
    material.diffuse_color = (0.53, 0.33, 0.23, 1.0)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = 0.76
    return material


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=BUNDLE)
    parser.add_argument("--output", type=Path, default=OUTPUT / "body.blend")
    parser.add_argument("--normalize-only", action="store_true")
    parser.add_argument("--collar-delta", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    body, eyes = import_base_mesh(args.bundle.resolve())
    normalize_body(body, eyes)
    if not args.normalize_only:
        fit_body(body)
        collar_delta = refine_collar(body)
        if args.collar_delta:
            args.collar_delta.parent.mkdir(parents=True, exist_ok=True)
            args.collar_delta.write_text(json.dumps({
                "base_vertex_count": len(body.data.vertices),
                "system": "H=1; XYZ body-local",
                "entries": collar_delta,
            }, separators=(",", ":")) + "\n", encoding="utf-8")
    body["source"] = "Blender Studio Human Base Meshes v1.4.1 | Body Male - Realistic (CC0)"
    body["coordinate_system"] = "H=1 | +X forward | +Y anatomical left | +Z up | X=0 at ankles"
    body["topology"] = "Original vertex indices and UVs"
    bpy.context.scene.name = "Anatomy"
    bpy.context.scene.unit_settings.system = "NONE"
    body.data.materials.clear()
    body.data.materials.append(clay_material())
    for polygon in body.data.polygons:
        polygon.material_index = 0
        polygon.use_smooth = True
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces.active
                view.region_3d.view_rotation = Quaternion((0.5, 0.5, 0.5, 0.5))
                view.region_3d.view_perspective = "ORTHO"
                view.region_3d.view_distance = 1.48
                view.region_3d.view_location = (0.0, 0.0, 0.50)
                view.overlay.show_floor = False
                view.overlay.show_axis_x = False
                view.overlay.show_axis_y = False
    args.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()), compress=True)


if __name__ == "__main__":
    main()
