"""Render the editable body and inspect its undeformed topology."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector


VIEWS = {
    "front": ((1, 0, 0), (0, 0, 0.5), 1536 / 1408, (1024, 1536)),
    "profile": ((0, -1, 0), (0, 0, 0.5), 1536 / 1408, (1024, 1536)),
    "back": ((-1, 0, 0), (0, 0, 0.5), 1536 / 1408, (1024, 1536)),
    "opposite": ((0, 1, 0), (0, 0, 0.5), 1536 / 1408, (1024, 1536)),
    "three_quarters": ((1, -0.85, 0.15), (0, 0, 0.5), 1.09, (740, 1000)),
    "underside": ((0.8, -0.55, -0.54), (0, 0, 0.48), 1.09, (740, 1000)),
    "shoulders": ((1, -0.45, 0.1), (0.01, 0, 0.777), 0.38, (850, 700)),
    "feet": ((0.85, -0.5, 0.38), (0.03, 0, 0.065), 0.29, (850, 700)),
    "soles": ((0.45, -0.1, -1), (0.03, 0, 0.018), 0.27, (850, 700)),
}


def topology_report(body):
    mesh = body.data
    points = [v.co for v in mesh.vertices]
    vertices = set(range(len(points)))
    neighbors = [set() for _ in points]
    for edge in mesh.edges:
        a, b = edge.vertices
        neighbors[a].add(b)
        neighbors[b].add(a)
    islands = []
    while vertices:
        stack = [vertices.pop()]
        count = 0
        while stack:
            current = stack.pop()
            count += 1
            unseen = neighbors[current] & vertices
            vertices.difference_update(unseen)
            stack.extend(unseen)
        islands.append(count)

    bmesh_check = bmesh.new()
    bmesh_check.from_mesh(mesh)
    report = {
        "vertices": len(points),
        "faces_by_vertex_count": dict(Counter(len(p.vertices) for p in mesh.polygons)),
        "island_vertex_counts": sorted(islands, reverse=True),
        "open_edges": sum(e.is_boundary for e in bmesh_check.edges),
        "nonmanifold_edges": sum(not e.is_manifold and not e.is_boundary for e in bmesh_check.edges),
        "degenerate_faces": sum(f.calc_area() < 1.0e-12 for f in bmesh_check.faces),
        "uv_layers": list(mesh.uv_layers.keys()),
        "min_xyz": tuple(map(min, zip(*points))),
        "max_xyz": tuple(map(max, zip(*points))),
    }
    bmesh_check.free()
    return report


def capture(directory, scenes):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.render.resolution_percentage = 100
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.studiolight_rotate_z = math.radians(25)
    shading.color_type = "MATERIAL"
    shading.show_shadows = True
    shading.show_cavity = True
    shading.cavity_type = "WORLD"
    shading.cavity_ridge_factor = 0.6
    shading.cavity_valley_factor = 0.65
    scene.display.render_aa = "16"

    camera = bpy.data.objects.new("Review Camera", bpy.data.cameras.new("Review Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.type = "ORTHO"
    for name, (direction, target, size, resolution) in scenes.items():
        camera.location = Vector(target) + 3.0 * Vector(direction).normalized()
        camera.rotation_euler = (-Vector(direction)).to_track_quat("-Z", "Y").to_euler()
        camera.data.ortho_scale = size
        scene.render.resolution_x, scene.render.resolution_y = resolution
        scene.render.filepath = str(directory / f"{name}.png")
        bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--views", default=",".join(VIEWS))
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    body = bpy.data.objects["Alexander II | Body"]
    views = dict(VIEWS)
    for side, sign in (("L", 1), ("R", -1)):
        hand = list(bound.co for bound in body.data.vertices if sign * bound.co.y > 0.19 and bound.co.z < 0.525)
        if hand:
            target = (Vector([min(v[i] for v in hand) for i in range(3)])
                      + Vector([max(v[i] for v in hand) for i in range(3)])) * 0.5
            views[f"hand_{side}_dorsal"] = ((0.75, sign, -0.15), target, 0.19, (700, 700))
            views[f"hand_{side}_palm"] = ((-0.75, -sign, 0.15), target, 0.19, (700, 700))
    (output / "topology.json").write_text(json.dumps(topology_report(body), indent=2), encoding="utf-8")
    if args.views:
        capture(output, {name: views[name] for name in args.views.split(",")})


if __name__ == "__main__":
    main()
