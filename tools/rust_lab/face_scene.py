"""Blender side of the isolated Sculta lab. Operates on a scratch copy only."""
import bpy
import hashlib
import json
import sys
import time
from pathlib import Path
import numpy as np

work = Path(sys.argv[sys.argv.index("--")+1]).resolve()
if Path(bpy.data.filepath).resolve() != work / "copy.blend" or "scratch" not in work.parts:
    raise ValueError("Expected disposable input")
scene = bpy.data.scenes["WORK"]
bpy.context.window.scene = scene
body = scene.objects["Alexander II | Body"]
mesh = body.data
keys = mesh.shape_keys.key_blocks


def points(data):
    a = np.empty((len(data), 3), dtype=np.float32)
    data.foreach_get("co", a.ravel())
    return a


def polygons(m):
    idx = np.empty(len(m.loops), dtype=np.int32)
    offsets = np.empty(len(m.polygons)+1, dtype=np.int32)
    m.loops.foreach_get("vertex_index", idx)
    m.polygons.foreach_get("loop_start", offsets[:-1])
    offsets[-1] = len(idx)
    return idx, offsets


def obj(name, co, m, head=False):
    idx, offsets = polygons(m)
    mask = co[:,2] >= .83 if head else np.ones(len(co), bool)
    ids = np.cumsum(mask)
    count = 0
    with (work/(name+".obj")).open("w", encoding="ascii", newline="\n") as out:
        for v in co[mask]:
            out.write("v %.9f %.9f %.9f\n" % tuple(v))
        for a,b in zip(offsets, offsets[1:]):
            f = idx[a:b]
            if head and not mask[f].all():
                continue
            out.write("f " + " ".join(map(str, ids[f]))+"\n")
            count += 1
    print(name, int(mask.sum()), count, co[mask].min(0),co[mask].max(0), flush=True)


def snapshot():
    start = time.perf_counter()
    for o in scene.objects:
        for mod in o.modifiers:
            if mod.type in {"SUBSURF", "MULTIRES"} and mod.show_render:
                mod.levels = mod.render_levels
    scene.frame_set(1)
    dg = bpy.context.evaluated_depsgraph_get()
    rows = []
    with (work/"all.f32").open("wb") as stream:
        for o in scene.objects:
            if o.type not in ("MESH","CURVE"):
                continue
            target = o.evaluated_get(dg)
            m = target.to_mesh()
            try:
                co = points(m.vertices)
                mat = np.array(target.matrix_world,dtype=np.float32)
                world = co @ mat[:3,:3].T + mat[:3,3]
                if not np.isfinite(world).all():
                    raise ValueError(o.name)
                world.tofile(stream)
                rows.append([o.name, o.type,len(co),len(m.polygons), o.hide_render])
                if o == body:
                    co.tofile(work/"surface.f32")
                    obj("head",co,m,True)
                    obj("body",co,m)
                if o.name in ("Tunic | Broadcloth body", "Scalp | Root bed", "Eye.L", "Trousers | Dark green broadcloth"):
                    obj({"Tunic | Broadcloth body":"tunic", "Scalp | Root bed":"scalp","Eye.L":"eye","Trousers | Dark green broadcloth":"legs"}[o.name],world,m)
            finally:
                target.to_mesh_clear()
    (work/"objects.json").write_text(json.dumps(rows,indent=2))
    print("ALL",len(rows),sum(r[2] for r in rows), sum(r[3] for r in rows), time.perf_counter()-start)


def capture():
    co = points(keys[0].data)
    co.tofile(work/"base.f32")
    obj("cage",co,mesh,True)
    with (work/"keys.f32").open("wb") as stream:
        for k in keys:
            points(k.data).tofile(stream)
    snapshot()


if __name__ == "__main__":
    capture()
