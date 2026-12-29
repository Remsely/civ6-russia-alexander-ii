"""Capture fixed orthographic views and section data from a saved foundation scene."""
import argparse
from array import array
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree


ROOT = Path(__file__).resolve().parents[3]


# A positive azimuth sees the subject's anatomical left.
VIEWS = (
    ("body-front", "BODY_FRONT", 0, 0), ("body-right", "BODY_RIGHT", -90, 0),
    ("body-back", "BODY_BACK", 180, 0), ("body-left", "BODY_FRONT", 90, 0),
    ("body-three-quarter", "BODY_FRONT", -32, 4),
    ("head-front", "HEAD_FRONT", 0, 0), ("head-right", "HEAD_RIGHT", -90, 0),
    ("head-left", "HEAD_LEFT", 90, 0), ("head-back", "HEAD_BACK", 180, 0),
    ("head-three-quarter", "HEAD_FRONT", -32, 0), ("head-three-quarter-left", "HEAD_FRONT", 32, 0),
    ("head-below", "HEAD_FRONT", -18, -23),
    ("head-above", "HEAD_FRONT", -22, 48),
    ("uniform-front", "UNIFORM_FRONT", 0, 0), ("uniform-right", "UNIFORM_RIGHT", -90, 0),
    ("uniform-left", "UNIFORM_LEFT", 90, 0), ("uniform-back", "UNIFORM_BACK", 180, 0),
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def model_fingerprint(scene):
    graph = bpy.context.evaluated_depsgraph_get()
    result = {}
    for name in ("Alexander II | Body", "Eye.L", "Eye.R"):
        obj = scene.objects[name].evaluated_get(graph)
        mesh = obj.to_mesh()
        try:
            coords = array("f", [0]) * (3 * len(mesh.vertices))
            mesh.vertices.foreach_get("co", coords)
            result[name] = (digest(coords.tobytes()), [list(row) for row in obj.matrix_world])
        finally:
            obj.to_mesh_clear()
    return result


def use_render_surface(scene):
    for obj in scene.objects:
        for modifier in obj.modifiers:
            if modifier.type in ("SUBSURF", "MULTIRES") and modifier.show_render:
                modifier.levels = modifier.render_levels
    bpy.context.view_layer.update()


def eye_check(scene, camera):
    """Measure the actual exposed eyeball, including occlusion by the eyelids."""
    graph = bpy.context.evaluated_depsgraph_get()
    w, h = scene.render.resolution_x, scene.render.resolution_y
    matrix = camera.matrix_world
    forward = -matrix.to_3x3().col[2]
    result = {}
    for name in ("Eye.L", "Eye.R"):
        eye = scene.objects[name].evaluated_get(graph)
        mesh = eye.data
        globe_ids = {i for p in mesh.polygons if p.material_index == 0 for i in p.vertices}
        shell = [mesh.vertices[i].co for i in globe_ids]
        center = Vector([(min(v[i] for v in shell) + max(v[i] for v in shell)) / 2 for i in range(3)])
        inward = sum(p.normal.dot(p.center - center) < 0 for p in mesh.polygons if p.area > 1e-14)
        bounds = [world_to_camera_view(scene, camera, eye.matrix_world @ Vector(v)) for v in eye.bound_box]
        xmin, xmax = math.floor(min(v.x for v in bounds) * w), math.ceil(max(v.x for v in bounds) * w)
        ymin, ymax = math.floor(min(v.y for v in bounds) * h), math.ceil(max(v.y for v in bounds) * h)
        visible = 0
        for y in range(max(0, ymin), min(h, ymax)):
            sy = ((y + .5) / h - .5) * camera.data.ortho_scale
            for x in range(max(0, xmin), min(w, xmax)):
                sx = ((x + .5) / w - .5) * camera.data.ortho_scale * w / h
                hit, _, _, _, obj, _ = scene.ray_cast(graph, matrix @ Vector((sx, sy, 0)), forward)
                visible += bool(hit and obj.name == name)
        result[name] = {"visible_front_pixels": visible, "inward_faces": inward}
    return result


def topology(obj):
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    try:
        result = {
            "vertices": len(mesh.verts), "faces": len(mesh.faces),
            "face_sizes": dict(Counter(len(f.verts) for f in mesh.faces)),
            "boundary_edges": sum(e.is_boundary for e in mesh.edges),
            "edges_with_more_than_two_faces": sum(len(e.link_faces) > 2 for e in mesh.edges),
            "zero_length_edges": sum(e.calc_length() < 1e-8 for e in mesh.edges),
            "zero_area_faces": sum(f.calc_area() < 1e-12 for f in mesh.faces),
            "topology_sha256": digest(str([tuple(p.vertices) for p in obj.data.polygons]).encode()),
        }
        unseen = set(mesh.verts)
        components = []
        while unseen:
            pending = [unseen.pop()]
            count = 0
            while pending:
                vertex = pending.pop()
                count += 1
                for edge in vertex.link_edges:
                    other = edge.other_vert(vertex)
                    if other in unseen:
                        unseen.remove(other)
                        pending.append(other)
            components.append(count)
        result["components_by_size"] = sorted(components, reverse=True)
        return result
    finally:
        mesh.free()


def surface_data(body):
    # Section charts are only needed by the standalone foundation and face reviews.
    sys.path.insert(0, str(ROOT / "tools/blender"))
    try:
        from head_sections import cut_triangles
    finally:
        sys.path.pop(0)

    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = body.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        points = [tuple(evaluated.matrix_world @ v.co) for v in mesh.vertices]
        mesh.calc_loop_triangles()
        triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
        tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
        overlaps = [(i, j) for i, j in tree.overlap(tree)
                    if i < j and not set(triangles[i]).intersection(triangles[j])]
        # head_sections uses (left, forward, up); its generic cutter returns
        # coordinates in the supplied unit, here fractions of reference height.
        vertices = [(y, x, z) for x, y, z in points]
        sections = {}
        for label, axis, h, axes in (
            ("head_midline", "left", 0, ["forward", "up"]),
            ("cheek_left", "left", .023, ["forward", "up"]),
            ("cheek_right", "left", -.023, ["forward", "up"]),
            ("jaw", "up", .858, ["left", "forward"]),
            ("chest", "up", .71, ["left", "forward"]),
            ("waist", "up", .60, ["left", "forward"]),
            ("hips", "up", .51, ["left", "forward"]),
        ):
            segments = cut_triangles(vertices, triangles, {"normal": axis, "axes": axes, "offset_mm": h})
            if axis == "left":
                segments = [s for s in segments if min(p[1] for p in s) > .81]
            if not segments:
                raise ValueError(f"Empty anatomical section: {label}")
            sections[label] = segments
        zones = Counter()
        for i, _ in overlaps:
            x, y, z = points[triangles[i][0]]
            zone = "mouth" if .867 < z < .89 and abs(y) < .044 and x > .074 else f"z={z:.2f}"
            zones[zone] += 1
        return {
            "sections_H": sections,
            "evaluated_self_intersections": len(overlaps),
            "intersection_regions_H": zones,
            "intersection_examples": [
                {"triangles": [i, j], "location_H": points[triangles[i][0]]} for i, j in overlaps[:10]
            ],
            "bounds_XYZ": [[min(v[i] for v in points), max(v[i] for v in points)] for i in range(3)],
        }
    finally:
        evaluated.to_mesh_clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument("--against", type=Path, help="Fitted component before packing in the working scene")
    parser.add_argument("--views", nargs="+", choices=[v[0] for v in VIEWS])
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    args.output.mkdir(exist_ok=True, parents=True)
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    # The costume reference sheets use a standing A-pose. Keep their original
    # hands and shoulder registration independently of the performance action.
    audience_rig = scene.objects.get("Alexander II | Audience rig")
    if audience_rig:
        audience_rig.data.pose_position = "REST"
    use_render_surface(scene)
    body = scene.objects["Alexander II | Body"]
    camera = scene.camera
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.cycles.samples = args.samples
    data = {
        "scene": scene.name, "frame": scene.frame_current,
        "input_sha256": digest(Path(bpy.data.filepath).read_bytes()),
        "blender": bpy.app.version_string,
        "topology": topology(body), **surface_data(body), "views": {},
        "packed_references": {},
    }
    data["model"] = model_fingerprint(scene)
    data["audience_rig_position"] = audience_rig.data.pose_position if audience_rig else None
    for group in ("BODY", "HEAD", "UNIFORM"):
        for plane in bpy.data.collections[group].objects:
            image = plane.data
            source = ROOT / "art/source/alexander-ii-1860s/modeling" / plane["source"]
            if not image.packed_file or digest(image.packed_file.data) != digest(source.read_bytes()):
                raise ValueError(f"Packed reference differs from disk: {source}")
            data["packed_references"][plane.name] = digest(image.packed_file.data)

    for name, plane_name, azimuth, elevation in VIEWS:
        if args.views and name not in args.views:
            continue
        plane = scene.objects[plane_name]
        center = plane.matrix_world.translation.copy()
        az, el = math.radians(azimuth), math.radians(elevation)
        direction = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
        camera.location = center + direction * 2.1
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        width, height = plane.data.size
        camera.data.ortho_scale = plane.empty_display_size * height / max(width, height)
        scene.render.resolution_x = width if name.startswith("head") else width // 2
        scene.render.resolution_y = height if name.startswith("head") else height // 2
        scene.render.filepath = str((args.output / (name + ".png")).resolve())
        bpy.context.view_layer.update()
        if name == "head-front":
            data["eyes"] = eye_check(scene, camera)
        bpy.ops.render.render(write_still=True)
        data["views"][name] = {
            "size": [scene.render.resolution_x, scene.render.resolution_y],
            "camera_world": [list(row) for row in camera.matrix_world],
            "ortho_height_H": camera.data.ortho_scale,
            "image_sha256": digest(Path(scene.render.filepath).read_bytes()),
        }
    if args.against:
        bpy.ops.wm.open_mainfile(filepath=str(args.against.resolve(strict=True)))
        use_render_surface(bpy.context.scene)
        if model_fingerprint(bpy.context.scene) != data["model"]:
            raise ValueError("Evaluated anatomy or eye positions changed during assembly")
        data["component_sha256"] = digest(args.against.read_bytes())
    (args.output / "audit.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
