"""Inspect the dressed figure and the two sides of the waist and shoulders."""
import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector


VIEWS = dict(front=(0,0), right=(-90,0), left=(90,0), back=(180,0), portrait=(-26,3), shoulder=(-34,31))


def capture(out, views, samples):
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    scene.frame_set(1)
    camera = scene.camera
    scene.render.resolution_x,scene.render.resolution_y = 680,700
    scene.render.resolution_percentage = 100
    scene.cycles.samples = samples
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = "RGB"
    center = Vector((.028,0,.687))
    camera.data.ortho_scale = .51
    for name in views:
        az, el = map(math.radians,VIEWS[name])
        toward = Vector((math.cos(az)*math.cos(el),math.sin(az)*math.cos(el),math.sin(el)))
        camera.location = center + 2*toward
        camera.rotation_euler = (-toward).to_track_quat("-Z","Y").to_euler()
        scene.render.filepath = str(out.resolve() / (name+".png"))
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("--views",choices=VIEWS,nargs="+",default=list(VIEWS))
    parser.add_argument("--samples",type=int,default=20)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    args.out.mkdir(parents=True,exist_ok=True)
    capture(args.out,args.views,args.samples)
