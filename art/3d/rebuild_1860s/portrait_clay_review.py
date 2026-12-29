"""Inspect the naked orbit and cheek under a camera-relative softbox."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_foundation import VIEWS, use_render_surface


def capture(output, samples):
    output.mkdir(parents=True, exist_ok=True)
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    scene.frame_set(1)
    scene.objects["Alexander II | Audience rig"].data.pose_position = "REST"
    use_render_surface(scene)
    camera = scene.camera
    for group in ("Scalp", "Whiskers", "Brows"):
        for obj in list(bpy.data.collections[group].all_objects):
            obj.hide_render = True
    for obj in list(scene.objects):
        if obj.type == "LIGHT":
            obj.hide_render = True
    clay = bpy.data.materials.new("Review | Ungroomed clay")
    clay.use_nodes = True
    surface = clay.node_tree.nodes.get("Principled BSDF")
    surface.inputs["Base Color"].default_value = (.45, .44, .42, 1)
    surface.inputs["Roughness"].default_value = .75
    for slot in scene.objects["Alexander II | Body"].material_slots:
        slot.link = "OBJECT"
        slot.material = clay
    world = bpy.data.worlds.new("Review | Soft fill")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.35, .35, .35, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .65
    scene.world = world
    light = bpy.data.lights.new("Review | Cross light", "AREA")
    light.shape, light.energy, light.size = "DISK", 12, .38
    source = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(source)
    scene.render.film_transparent = True
    scene.cycles.samples = samples
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    scene.render.border_min_x, scene.render.border_max_x = .06, .94
    scene.render.border_min_y, scene.render.border_max_y = 1 - 408/724, 1 - 197/724
    report = {"source_sha256": hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(), "views": {}}
    for name, plane_name, azimuth, elevation in VIEWS:
        if name not in ("head-front", "head-three-quarter", "head-right", "head-left"):
            continue
        plane = scene.objects[plane_name]
        center = plane.matrix_world.translation.copy()
        angle = math.radians(azimuth)
        direction = Vector((math.cos(angle), math.sin(angle), 0))
        right = Vector((-math.sin(angle), math.cos(angle), 0))
        camera.location = center + 2.1 * direction
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        w, h = plane.data.size
        camera.data.ortho_scale = plane.empty_display_size * h / max(w, h)
        scene.render.resolution_x, scene.render.resolution_y = w, h
        scene.render.resolution_percentage = 150
        source.location = center + .37 * direction - .32 * right + Vector((0, 0, .32))
        source.rotation_euler = (center - source.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str((output / (name + ".png")).resolve())
        bpy.context.view_layer.update()
        bpy.ops.render.render(write_still=True)
        report["views"][name] = {"camera": [list(row) for row in camera.matrix_world],
                                 "key": [list(row) for row in source.matrix_world],
                                 "scale": camera.data.ortho_scale}
    (output / "capture.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", type=int, default=48)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    capture(args.output, args.samples)
