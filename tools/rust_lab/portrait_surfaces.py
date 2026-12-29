"""Sample actual meshes including thick curves, never writing to the portrait."""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def signature(collection, attribute, width, dtype):
    values = np.empty(len(collection)*width, dtype=dtype)
    if len(collection):
        collection.foreach_get(attribute, values)
        if dtype == "f" and not np.isfinite(values).all():
            raise ValueError(f"Nonfinite {attribute}")
    return hashlib.sha256(values).hexdigest()


def surface(obj):
    mesh = obj.to_mesh()
    try:
        return {
            "vertices": len(mesh.vertices),
            "faces": len(mesh.polygons),
            "world": list(np.asarray(obj.matrix_world, dtype=float).flat),
            "coordinates": signature(mesh.vertices, "co", 3, "f"),
            "edges": signature(mesh.edges, "vertices", 2, "i"),
            "corners": signature(mesh.loops, "vertex_index", 1, "i"),
            "offsets": signature(mesh.polygons, "loop_start", 1, "i"),
            "normals": signature(mesh.corner_normals, "vector", 3, "f"),
            "slots": [m.name if m else None for m in mesh.materials],
            "materials": signature(mesh.polygons, "material_index", 1, "i"),
            "uv": {uv.name: signature(uv.uv, "vector", 2, "f") for uv in mesh.uv_layers},
        }
    finally:
        obj.to_mesh_clear()


work = Path(sys.argv[-1]).resolve()
if not work.is_relative_to(Path(__file__).resolve().parents[2]/"art/build/scratch") or bpy.data.filepath:
    raise ValueError("Require factory startup and disposable portrait")
with bpy.data.libraries.load(str(work/"copy.blend"), link=False) as (_, requested):
    requested.scenes = ["WORK"]
scene = requested.scenes[0]
for obj in scene.objects:
    for m in obj.modifiers:
        if m.type in {"SUBSURF", "MULTIRES"} and m.show_render:
            m.levels = m.render_levels
bpy.context.window.scene = scene
rows = {}
for frame in (1, 11, 69, 109, 144):
    scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    rows[frame] = {o.name: surface(o.evaluated_get(graph)) for o in scene.objects
                   if o.type in {"MESH", "CURVE"}}
    print(frame, len(rows[frame]), sum(r["vertices"] for r in rows[frame].values()), flush=True)
with (work/"surfaces.json").open("x", encoding="utf-8") as out:
    json.dump(rows, out, sort_keys=True, allow_nan=False)
