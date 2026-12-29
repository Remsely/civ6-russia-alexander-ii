"""Blender isolated OBJ-to-OBJ taper baseline matching Sculta deform_simple."""
import bpy
import sys
import numpy as np
from pathlib import Path

work = Path(sys.argv[-2])
name = sys.argv[-1]
if name not in ("head", "cage", "tunic") or "scratch" not in work.parts:
    raise ValueError("Unexpected experiment")
if bpy.data.filepath:
    raise ValueError("Require factory startup")
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
axes = dict(forward_axis="NEGATIVE_Y", up_axis="Z")
bpy.ops.wm.obj_import(filepath=str(work/(name+".obj")), **axes)
obj, = bpy.context.selected_objects
mesh = obj.data
a = np.empty((len(mesh.vertices),3), dtype=np.float32)
mesh.vertices.foreach_get("co", a.ravel())
v = a.astype("d")
center = (v.max(0)+v.min(0))/2
scale = 1.+.02*(v[:,0]-v[:,0].min())/np.ptp(v[:,0])
a[:,1:] = center[1:] + (v[:,1:]-center[1:])*scale[:,None]
mesh.vertices.foreach_set("co", a.ravel())
mesh.update()
bpy.ops.wm.obj_export(filepath=str(work/(name+"-bpy.obj")),export_materials=False,
                      export_uv=False,export_normals=True,export_triangulated_mesh=True,**axes)
