"""Evaluate the 72 mesh objects of WORK, with optional curve exclusion before first evaluation."""
import sys
import time
import hashlib
import json
from pathlib import Path
import bpy
import numpy as np

work = Path(sys.argv[-2])
mode = sys.argv[-1]
if "scratch" not in work.parts or bpy.data.filepath or mode not in ("all", "mesh", "four"):
    raise ValueError("Isolated copy only")
with bpy.data.libraries.load(str(work/"copy.blend"), link=False) as (source, dest):
    dest.scenes = ["WORK"]
scene = dest.scenes[0]
excluded = []
for ob in scene.objects:
    if ob.type == "CURVE" and (mode == "mesh" or (mode == "four" and
            ob.name in ("Side whiskers.R","Side whiskers.L","Moustache.R","Moustache.L"))):
        ob.hide_viewport = True
        excluded.append(ob.name)
    for m in ob.modifiers:
        if m.type in {"SUBSURF","MULTIRES"} and m.show_render:
            m.levels = m.render_levels
bpy.context.window.scene = scene
rows = {}
for frame in (1,11,69,109,144):
    scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    samples = {}
    for ob in scene.objects:
        if ob.type != "MESH":
            continue
        ev = ob.evaluated_get(graph)
        m = ev.data
        a = np.empty(len(m.vertices)*3, "f")
        m.vertices.foreach_get("co", a)
        edges = np.empty(len(m.edges)*2, "i")
        m.edges.foreach_get("vertices",edges)
        sha = hashlib.sha256(a)
        sha.update(edges)
        sha.update(np.asarray(ev.matrix_world,dtype="f"))
        samples[ob.name] = sha.hexdigest()
    rows[frame] = samples
print("curves excluded",len(excluded),"mesh count",len(samples))
(work/("layers-"+mode+".json")).write_text(json.dumps(rows,sort_keys=True))
