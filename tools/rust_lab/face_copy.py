"""Persist the laboratory displacement to a new scratch file. Never write the source."""
import bpy
import sys
import numpy as np
from pathlib import Path

folder = Path(sys.argv[-1]).resolve()
source = folder/"copy.blend"
target = folder/"cheek-probe.blend"
if ("scratch" not in folder.parts or Path(bpy.data.filepath).resolve()!=source or target.exists()):
    raise ValueError("Require a fresh experiment and copy.blend")
mesh = bpy.data.scenes["WORK"].objects["Alexander II | Body"].data
keys = mesh.shape_keys.key_blocks
basis = np.fromfile(folder/"base.f32", "<f4").reshape(-1,3)
edit = np.fromfile(folder/"base-rust-0.f32", "<f4").reshape(basis.shape)
delta = edit-basis
if not np.isfinite(delta).all() or np.linalg.norm(delta,axis=1).max() > .001:
    raise ValueError("Unexpected displacement")
a = np.empty_like(basis)
for index, key in enumerate(keys):
    key.data.foreach_get("co", a.ravel())
    if not index and not np.array_equal(a,basis):
        raise ValueError("Wrong basis")
    key.data.foreach_set("co",(a+delta).ravel())
mesh.vertices.foreach_set("co", edit.ravel())
mesh.update()
bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True, copy=True)
