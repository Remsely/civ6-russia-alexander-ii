"""Blender NumPy baseline, isolated application to every key and evaluation of the rig."""
import bpy
import hashlib
import json
import sys
import time
from pathlib import Path
import numpy as np

work = Path(sys.argv[sys.argv.index("--")+1]).resolve()
if "scratch" not in work.parts:
    raise ValueError("Scratch only")


def point_array(data):
    a = np.empty((len(data),3), dtype=np.float32)
    data.foreach_get("co", a.ravel())
    return a


def change(a, local):
    b = a.copy()
    if local:
        diff = a.astype('d') - [.092,.030,.895]
        r2 = np.einsum("ij,ij->i", diff, diff) / (.014**2)
        mask = r2 < 1.
        weights = (1.-r2[mask])**2
        scale = .04 * (a[mask,2].astype("d")-.881)/.028 * weights
        xy = a[mask,:2].astype('d')
        b[mask,:2] = xy + (xy - [.065,.030])*scale[:,None]
    else:
        z = a[:,2].astype('d')
        scale = 1.+z*(.02/np.ptp(z))
        b[:,:2] = a[:,:2]*scale[:,None]
    return b


def baseline():
    for name in ("base","surface","all"):
        times = []
        for i in range(5):
            src = np.fromfile(work/(name+".f32"),"<f4").reshape(-1,3)
            start = time.perf_counter()
            result = change(src, name!="all")
            times.append(round((time.perf_counter()-start)*1000,3))
        rust = np.fromfile(work/(name+"-rust-0.f32"),"<f4").reshape(src.shape)
        print(name, "numpy_ms", times, "mismatched floats", (result!=rust).sum(),
              "max error", np.max(np.abs(result-rust)), flush=True)
        if not np.allclose(result, rust, rtol=0, atol=1e-7):
            raise ValueError("Surface mismatch")


def signature(body):
    mesh = body.data
    sha = hashlib.sha256()
    for data, field, size, dtype in ((mesh.loops,"vertex_index",1,"i"), (mesh.edges,"vertices",2,"i"),
                                     (mesh.polygons,"loop_start",1,"i"),(mesh.polygons,"material_index",1,"i")):
        values = np.empty(len(data)*size,dtype=dtype)
        data.foreach_get(field,values)
        sha.update(values)
    for layer in mesh.uv_layers:
        a = np.empty(len(layer.data)*2,"f")
        layer.data.foreach_get("uv",a)
        sha.update(a)
    for v in mesh.vertices:
        sha.update(str([(g.group,g.weight) for g in v.groups]).encode())
    sha.update(str([(k.name,k.relative_key.name) for k in mesh.shape_keys.key_blocks]).encode())
    sha.update(str([(m.name,m.type) for m in body.modifiers]).encode())
    return sha.hexdigest()


def validate():
    if Path(bpy.data.filepath).resolve()!=work/"copy.blend":
        raise ValueError("Expected disposable copy")
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    body = scene.objects["Alexander II | Body"]
    mesh = body.data
    for o in scene.objects:
        for m in o.modifiers:
            if m.type in {"SUBSURF","MULTIRES"} and m.show_render:
                m.levels = m.render_levels
    scene.frame_set(1)
    original = signature(body)
    keys = mesh.shape_keys.key_blocks
    data = np.stack([point_array(k.data) for k in keys])
    if data.tobytes() != (work/"keys.f32").read_bytes():
        raise ValueError("Stale keys")
    rust = np.fromfile(work/"base-rust-0.f32","<f4").reshape(-1,3)
    ref = change(data[0],True)
    if not np.array_equal(ref,rust):
        raise ValueError("Sculta and NumPy differ")
    delta = rust-data[0]
    applied = data+delta
    for k,item in zip(keys,applied,strict=True):
        k.data.foreach_set("co",item.ravel())
    mesh.vertices.foreach_set("co",rust.ravel())
    mesh.update()
    after = np.stack([point_array(k.data) for k in keys])
    if not np.array_equal(after,applied) or original != signature(body):
        raise ValueError("Unexpected edit")
    err = np.abs((after-after[0])-(data-data[0])).max()
    print("relative morph error", err, "max change",np.linalg.norm(delta,axis=1).max(),
          "UV layers",len(mesh.uv_layers),"groups",len(body.vertex_groups),"keys",len(keys))
    rows = []
    for frame in [1,11,35,69,80,109,127,144]:
        scene.frame_set(frame)
        m = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        current = point_array(m.vertices)
        base = np.fromfile(work/f"full{frame}.f32","<f4").reshape(current.shape)
        dist = np.linalg.norm(current-base,axis=1)
        if not np.isfinite(dist).all() or not 1e-5 < dist.max() < .002:
            raise ValueError("Unstable edit")
        rows.append([frame,int((dist>1e-6).sum()),float(dist.max()),float(dist[base[:,1]<0].max()),
                     float(dist[base[:,2]<.8].max())])
    print("frame, moved >1um, max, opposite, trunk",rows)
    (work/"edited.json").write_text(json.dumps(rows))


if sys.argv[-1] == "baseline":
    baseline()
else:
    validate()
