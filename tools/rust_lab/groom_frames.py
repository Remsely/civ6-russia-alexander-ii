"""Curve-only diagnostic on temporary data, compared to normal WORK evaluation."""
from pathlib import Path
import hashlib
import json
import sys
import bpy
import numpy as np

work = Path(sys.argv[-2]).resolve()
mode = sys.argv[-1]
if mode not in ("normal", "lines") or "scratch" not in work.parts or bpy.data.filepath:
    raise ValueError("Use the disposable library from a fresh Blender process")
with bpy.data.libraries.load(str(work/"copy.blend"), link=False) as (available, requested):
    requested.scenes = list(available.scenes)
scene = bpy.data.scenes["WORK"]
curves = [obj for group in ("Scalp","Whiskers","Brows")
          for obj in scene.collection.children[group].all_objects if obj.type=="CURVE"]
if mode == "lines":
    for obj in curves:
        obj.data.bevel_depth = 0.
bpy.context.window.scene = scene
rows = {}
previous, first, metrics = {}, {}, {}
for frame in range(1,145):
    scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    rows[frame] = {}
    for obj in curves:
        evaluated = obj.evaluated_get(graph)
        curve = obj.to_curve(graph, apply_modifiers=True)
        try:
            sha = hashlib.sha256(np.asarray(evaluated.matrix_world, dtype="<f4"))
            sizes = np.asarray([len(s.points) for s in curve.splines],dtype="<i4")
            sha.update(sizes)
            out = np.empty((int(sizes.sum()),6),"<f4")
            start = 0
            for spline, length in zip(curve.splines,sizes.tolist()):
                for key, offset, width in (("co",0,4), ("radius",4,1), ("tilt",5,1)):
                    arr = np.empty(length*width, "f")
                    spline.points.foreach_get(key,arr)
                    out[start:start+length,offset:offset+width] = arr.reshape(-1,width)
                start += length
            if len(out)==0 or not np.isfinite(out).all():
                raise ValueError(obj.name)
            sha.update(out)
            # Displacements in local coordinates exclude head rotation.
            xyz = out[:,:3].copy()
            name = obj.name
            if frame == 1:
                first[name] = xyz
                metrics[name] = []
            else:
                diff = xyz-previous[name]
                squared = np.einsum("ij,ij->i",diff,diff)
                i = int(squared.argmax())
                owners = sizes.cumsum()
                strand = int(owners.searchsorted(i, side="right"))
                metrics[name].append([frame,float(np.sqrt(squared[i])),strand,
                                      i-int(owners[strand]-sizes[strand])])
            previous[name] = xyz
            rows[frame][obj.name] = [len(out), sha.hexdigest()]
        finally:
            obj.to_curve_clear()
    if frame%24==0: print(mode, frame, sum(r[0] for r in rows[frame].values()), flush=True)
for name in first:
    diff = previous[name]-first[name]
    print(name, "loop_max_m", float(np.linalg.norm(diff,axis=1).max()))
(work/(mode+"-steps.json")).write_text(json.dumps(metrics,sort_keys=True))
(work/(mode+"-144.json")).write_text(json.dumps(rows,sort_keys=True))
