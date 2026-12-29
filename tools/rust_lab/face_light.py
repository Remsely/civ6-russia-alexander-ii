"""Cross-check evaluated vertices and edge order, optionally loading only the body."""
import hashlib
import json
from pathlib import Path
import sys
import bpy
import numpy as np

work = Path(sys.argv[-2]).resolve()
mode = sys.argv[-1]
if mode not in ("solo", "full", "keys") or "scratch" not in work.parts:
    raise ValueError("Invalid probe")
name = "Alexander II | Body"
if mode == "full":
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    body = scene.objects[name]
else:
    with bpy.data.libraries.load(str(work/"copy.blend"), link=False) as (_, requested):
        requested.objects = [name]
    body = requested.objects[0]
    scene = bpy.context.scene
    if mode == "solo":
        scene.collection.objects.link(body)
        for mod in body.modifiers:
            ref = getattr(mod, "object", None)
            if ref is not None and ref.name not in scene.objects:
                scene.collection.objects.link(ref)


def points(data):
    a = np.empty((len(data),3), "f")
    data.foreach_get("co", a.ravel())
    return a


with (work/(mode+"-keys.f32")).open("wb") as stream:
    for key in body.data.shape_keys.key_blocks:
        points(key.data).tofile(stream)
if mode != "keys":
    for m in body.modifiers:
        if m.type == "MULTIRES":
            m.levels = m.render_levels
    proof = []
    for frame in range(1,145):
        scene.frame_set(frame)
        obj = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        co = points(obj.data.vertices)
        if frame in (1,11,35,69,80,109,127,144):
            co.tofile(work/(mode+str(frame)+".f32"))
        edges = np.empty(len(obj.data.edges)*2,"i")
        obj.data.edges.foreach_get("vertices",edges)
        proof.append([frame,len(co),hashlib.sha256(co).hexdigest(),hashlib.sha256(edges).hexdigest()])
    (work/(mode+"-144.json")).write_text(json.dumps(proof))
