"""Generate a private diagnostic scene using plain cubes, no project assets."""
import sys
import math
from pathlib import Path
import bpy

dest = Path(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = "PORTRAIT"
scene.frame_start, scene.frame_end = 1, 144
scene.render.fps = 24
for index, name in enumerate(("Eye.L", "Eye.R", "Mouth | Upper teeth", "Mouth | Tongue")):
    bpy.ops.mesh.primitive_cube_add(size=.1, location=(index, 0, 0))
    obj = bpy.context.object
    obj.name = name
    for frame in range(1,145):
        obj.location.y = math.sin((frame-1)*2*math.pi/143)*.1
        if index == 3 and frame == 80:
            obj.location.y += .05
        if index == 2 and frame == 52:
            obj.location.z = .03
        else:
            obj.location.z = 0
        obj.keyframe_insert(data_path="location", frame=frame)
# Vertex 2 is outside the original sample (0, 4, 7).
obj.shape_key_add(name="Basis")
key = obj.shape_key_add(name="Spike")
key.data[2].co.x += .07
for frame in (33, 34, 35):
    key.value = float(frame == 34)
    key.keyframe_insert(data_path="value", frame=frame)
mat = bpy.data.materials.new("Sample material")
mat.use_nodes = True
node = mat.node_tree.nodes.new("ShaderNodeTexImage")
node.image = bpy.data.images.new("Sample texture", width=4, height=4)
obj.data.materials.append(mat)
if "unstable" in sys.argv:
    mod = obj.modifiers.new("Changing mesh", "SUBSURF")
    for frame, value in [(1, 0), (20, 1)]:
        mod.levels = value
        mod.keyframe_insert(data_path="levels", frame=frame)
bpy.ops.wm.save_as_mainfile(filepath=str(dest))
