"""Render occlusion-aware scalp, moustache and whisker masks from a saved portrait."""

import argparse
from hashlib import file_digest
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_foundation import VIEWS, use_render_surface


HEAD_VIEWS = ("head-front", "head-right", "head-left")
PALETTE = {"Skin": (.2, .2, .2), "Scalp": (1, 0, 0), "Whiskers": (0, 1, 0), "Moustache": (0, 0, 1)}


def sha256(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def emission(name, color):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    source = nodes.new("ShaderNodeEmission")
    source.inputs[0].default_value = (*color, 1)
    output = nodes.new("ShaderNodeOutputMaterial")
    material.node_tree.links.new(source.outputs[0], output.inputs[0])
    return material


def assign_ids(scene):
    palette = {name: emission(name, color) for name, color in PALETTE.items()}
    scalp = scene.collection.children["Scalp"].all_objects
    whiskers = scene.collection.children["Whiskers"].all_objects
    for obj in scene.objects:
        if obj.type not in ("MESH", "CURVE"):
            continue
        group = "Skin"
        if obj.name in scalp:
            group = "Scalp"
        elif obj.name in whiskers:
            group = "Moustache" if obj.name.startswith("Moustache.") else "Whiskers"
        if not obj.data.materials:
            obj.data.materials.append(palette[group])
        for slot in obj.material_slots:
            slot.link = "OBJECT"
            slot.material = palette[group]


def render(directory, all_head_views=False):
    source = Path(bpy.data.filepath)
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    scene.frame_set(1)
    audience_rig = scene.objects.get("Alexander II | Audience rig")
    if audience_rig:
        audience_rig.data.pose_position = "REST"
    use_render_surface(scene)
    scene.render.engine = "CYCLES"
    scene.render.resolution_percentage = 100
    scene.render.use_border = False
    scene.render.use_persistent_data = True
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    assign_ids(scene)

    directory.mkdir(parents=True, exist_ok=True)
    capture = {"scene": scene.name, "frame": scene.frame_current, "input_sha256": sha256(source), "views": {}}
    camera = scene.camera
    for name, plane_name, azimuth, elevation in VIEWS:
        if not (name in HEAD_VIEWS or all_head_views and name.startswith("head-")):
            continue
        plane = scene.objects[plane_name]
        center = plane.matrix_world.translation.copy()
        az, el = math.radians(azimuth), math.radians(elevation)
        direction = Vector((math.cos(az)*math.cos(el), math.sin(az)*math.cos(el), math.sin(el)))
        camera.location = center + 2.1 * direction
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        width, height = plane.data.size
        camera.data.ortho_scale = plane.empty_display_size * height / max(width, height)
        scene.render.resolution_x, scene.render.resolution_y = width, height
        mask = directory / f"{name}.png"
        scene.render.filepath = str(mask.resolve())
        bpy.context.view_layer.update()
        bpy.ops.render.render(write_still=True)
        capture["views"][name] = {
            "size": [width, height],
            "camera_world": [list(row) for row in camera.matrix_world],
            "ortho_height_H": camera.data.ortho_scale,
            "image_sha256": sha256(mask),
        }
    (directory / "capture.json").write_text(json.dumps(capture, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--all-head-views", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    render(args.output, args.all_head_views)
