"""Open the packed reference file, then append the fitted figure in the same space."""
import argparse
import sys
from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[3]
REFERENCES = ROOT / "art/source/alexander-ii-1860s/modeling/reference-planes.blend"
DEFAULT_OUTPUT = Path(__file__).with_name("alexander_foundation.blend")


def look_at(obj, point):
    obj.rotation_euler = (Vector(point) - obj.location).to_track_quat("-Z", "Y").to_euler()


def portrait_studio(scene):
    studio = bpy.data.collections.new("Studio")
    scene.collection.children.link(studio)
    for name, location, power, diameter, color in (
        ("Key", (.69, -1.06, 1.65), 53, .71, (1, .94, .87)),
        ("Fill", (.64, .90, .90), 10, 1.02, (.88, .93, 1)),
        ("Edge", (-.84, .26, 1.38), 38, .77, (1, .98, .92)),
    ):
        data = bpy.data.lights.new(name, "AREA")
        data.energy, data.shape, data.size, data.color = power, "DISK", diameter, color
        obj = bpy.data.objects.new(name, data)
        studio.objects.link(obj)
        obj.location = location
        look_at(obj, (0, 0, .62))
        obj.hide_set(True)

    camera = bpy.data.objects.new("Foundation camera", bpy.data.cameras.new("Foundation camera"))
    studio.objects.link(camera)
    scene.camera = camera
    camera.location = (1.55, -.78, .63)
    look_at(camera, (0, 0, .50))
    camera.data.type = "ORTHO"
    camera.data.sensor_fit = "VERTICAL"
    camera.data.ortho_scale = 1.10
    camera.data.clip_start = .008
    camera.hide_set(True)

    scene.world = bpy.data.worlds.new("Neutral studio")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (.39, .42, .46, 1)
    background.inputs["Strength"].default_value = .18
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 640
    scene.render.resolution_y = 768
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -.85

    close = camera.copy()
    close.data = camera.data.copy()
    close.name = "Portrait camera"
    studio.objects.link(close)
    focus = Vector((.044, 0, .91))
    close.location = focus + Vector((1.7, -.96, .035))
    look_at(close, focus)
    close.data.ortho_scale = .224
    close.hide_set(True)
    # Both scenes share the editable figure and its shape keys.
    detail = scene.copy()
    detail.name = "PORTRAIT"
    detail.use_fake_user = True
    detail.camera = close
    detail.render.resolution_x, detail.render.resolution_y = 680, 800


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fitted", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    source = args.fitted.resolve(strict=True)
    output = args.output.resolve()
    if output in (REFERENCES, source):
        raise ValueError("The working scene needs its own output path")

    bpy.ops.wm.open_mainfile(filepath=str(REFERENCES))
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    for other in list(bpy.data.scenes):
        if other != scene:
            bpy.data.scenes.remove(other)
    anatomy = bpy.data.collections.new("Anatomy")
    scene.collection.children.link(anatomy)
    with bpy.data.libraries.load(str(source), link=False) as (available, requested):
        required = ["Alexander II | Body", "Eye.L", "Eye.R"]
        if not set(required).issubset(available.objects):
            raise ValueError(f"Missing figure components in {available.objects}")
        requested.objects = required
    for obj in requested.objects:
        anatomy.objects.link(obj)
        if obj.parent and obj.parent.name not in anatomy.objects:
            raise ValueError(f"{obj.name} depends on a parent outside the anatomy collection")

    for item in ("BODY", "HEAD", "UNIFORM"):
        bpy.context.view_layer.layer_collection.children[item].hide_viewport = True
    # In the full-body profile the nose is ~.115H ahead of the ankle axis.
    # The profile close-up has a different horizontal crop (~.070H at the nose).
    crown = Vector((0, 0, 1))
    for plane in bpy.data.collections["HEAD"].objects:
        plane.location = crown + (plane.location - crown) * .95 + Vector((.044, 0, 0))
        plane.empty_display_size *= .95
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children[anatomy.name]
    body = anatomy.objects["Alexander II | Body"]
    bpy.context.view_layer.objects.active = body
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    scene["art_stage"] = "Anatomical foundation, neutral A-pose"
    scene["axes"] = "+X forward, +Y anatomical left, +Z up. Reference height H=1."
    portrait_studio(scene)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = area.spaces.active
            space.shading.light = "STUDIO"
            space.shading.color_type = "MATERIAL"
            space.overlay.show_floor = space.overlay.show_axis_x = space.overlay.show_axis_y = False
            space.region_3d.view_perspective = "CAMERA"
            space.region_3d.view_camera_zoom = 12
            space.region_3d.view_rotation = scene.camera.rotation_euler.to_quaternion()
            space.region_3d.view_location = (0, 0, .50)
            space.region_3d.view_distance = 1.43
    bpy.context.preferences.filepaths.save_version = 0
    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True)


if __name__ == "__main__":
    main()
