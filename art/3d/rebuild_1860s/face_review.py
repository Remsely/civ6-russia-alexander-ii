"""Fixed-camera portrait checks for a neutral, normalized rebuild scene."""

import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def aim(obj, point):
    obj.rotation_euler = (point - obj.location).to_track_quat("-Z", "Y").to_euler()


def area(scene, name, location, strength, size, target):
    lamp = bpy.data.lights.new(name, "AREA")
    lamp.energy = strength
    lamp.shape = "DISK"
    lamp.size = size
    obj = bpy.data.objects.new(name, lamp)
    scene.collection.objects.link(obj)
    obj.location = location
    aim(obj, target)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--before", action="store_true")
    cli.add_argument("--detail", choices=["eyes", "mouth"])
    cli.add_argument("--views", nargs="+", default=["front", "right", "three-quarter", "left", "back", "below"])
    a = cli.parse_args(sys.argv[sys.argv.index("--") + 1:])
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    body = bpy.data.objects["Alexander II | Body"]
    if a.before:
        body.data.shape_keys.key_blocks["Alexander II | Portrait"].value = 0
    body.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.42, .29, .23, 1)
    point = Vector((.038, 0, .917))
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = 448
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("Portrait check | Fill")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.38, .40, .43, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = .44
    area(scene, "Softbox", (.62, -.38, 1.55), 19, .43, point)
    area(scene, "Bounce", (.29, .48, 1.08), 5, .55, point)
    area(scene, "Rim", (-.35, .23, 1.34), 9, .34, point)
    cam = bpy.data.cameras.new("Portrait check")
    obj = bpy.data.objects.new(cam.name, cam)
    scene.collection.objects.link(obj)
    scene.camera = obj
    cam.type = "ORTHO"
    cam.ortho_scale = .192
    if a.detail == "eyes":
        point = Vector((.077, 0, .9242))
        cam.ortho_scale = .078
    elif a.detail == "mouth":
        point = Vector((.098, 0, .878))
        cam.ortho_scale = .062
    cam.clip_start = .001
    views = {"front": (0, 0), "right": (-90, 0), "three-quarter": (-35, 0),
             "left": (90, 0), "back": (180, 0), "below": (-24, -26)}
    meta = {"source": bpy.data.filepath, "ortho_scale": cam.ortho_scale, "views": {}}
    for name in a.views:
        yaw, elev = map(math.radians, views[name])
        obj.location = point + Vector((math.cos(yaw)*math.cos(elev),
                                       math.sin(yaw)*math.cos(elev), math.sin(elev))) * .58
        aim(obj, point)
        bpy.context.view_layer.update()
        scene.render.filepath = str(out / (name + ".png"))
        bpy.ops.render.render(write_still=True)
        meta["views"][name] = [list(row) for row in obj.matrix_world]
    (out / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
