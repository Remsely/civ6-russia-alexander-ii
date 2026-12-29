"""Lossless authoring layer for the approved 1860s portrait (Blender 4.5).

Record only fields missing from the procedural recipe. Never apply a correction
to a different input buffer. Preserve shape keys, drivers and modifier stacks.
"""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

LAYER_SHA = '9d27c6814d38c019e361351e615778c84fd36c6854e4d7e87f450c99166ba352'


def read_field(seq, name, width, dtype="f"):
    data = np.empty(len(seq)*width, dtype)
    seq.foreach_get(name, data)
    return data


def read_splines(curve, name, width):
    return np.concatenate([read_field(s.points, name, width) for s in curve.splines])


def write_splines(curve, name, width, values):
    start = 0
    for spline in curve.splines:
        end = start + len(spline.points)*width
        spline.points.foreach_set(name, values[start:end])
        start = end


def read_weights(obj, group):
    weights = np.full(len(obj.data.vertices), -1, "f")
    for v in obj.data.vertices:
        for link in v.groups:
            if link.group == group.index:
                weights[v.index] = link.weight
    return weights


def field(obj, key):
    mesh = obj.data
    kind, _, name = key.partition(":")
    if kind == "weight":
        group = obj.vertex_groups[name]
        old = read_weights(obj, group)

        def set_weights(values):
            for i in np.flatnonzero(old != values):
                if values[i] < 0:
                    group.remove([int(i)])
                else:
                    group.add([int(i)], float(values[i]), "REPLACE")

        return old, set_weights
    if kind == "uv":
        seq, attr, width, t = mesh.uv_layers[name].uv, "vector", 2, "f"
    elif kind in ("rest", "vector"):
        seq, attr, width, t = mesh.attributes[name].data, "vector", 3, "f"
    elif kind == "seam":
        seq, attr, width, t = mesh.attributes[name].data, "value", 1, "?"
    elif name:
        seq, attr, width, t = mesh.shape_keys.key_blocks[name].data, kind, 3 if kind == "co" else 1, "f"
    elif obj.type == "CURVE":
        width = 4 if kind == "co" else 1
        return read_splines(mesh, kind, width), lambda a: write_splines(mesh, kind, width, a)
    elif kind == "vertices":
        seq, attr, width, t = mesh.edges, "vertices", 2, "i"
    elif kind == "edge_index":
        seq, attr, width, t = mesh.loops, "edge_index", 1, "i"
    elif kind == "co":
        seq, attr, width, t = mesh.vertices, "co", 3, "f"
    else:
        raise ValueError(key)
    return read_field(seq, attr, width, t), lambda a: seq.foreach_set(attr, a)


def apply(path):
    with np.load(path, allow_pickle=False) as archive:
        rows = json.loads(archive["manifest"].tobytes())
        changed = set()
        for i, (name, key, before, after) in enumerate(rows):
            obj = bpy.data.objects[name]
            values, setter = field(obj, key)
            if hashlib.sha256(values).hexdigest() != before:
                raise ValueError(f"Stale portrait finish: {name} / {key}. Rebase the authored layer.")
            mask = archive[str(i)]
            if mask.shape != values.view("u1").shape:
                raise ValueError(f"Invalid correction size for {name} / {key}")
            target = np.bitwise_xor(values.view("u1"), mask).view(values.dtype)
            if hashlib.sha256(target).hexdigest() != after:
                raise ValueError(f"Corrupt portrait finish: {name} / {key}")
            setter(target)
            changed.add(obj)
        for obj in changed:
            if obj.type == "MESH":
                obj.data.update()
            obj.data.update_tag()
        for layer in ("Forelock", "Small sweep", "Swept crown"):
            bpy.data.objects["Scalp | "+layer]["Reference wave direction"] = True
        bpy.context.view_layer.update()
        for name, key, _, after in rows:
            if hashlib.sha256(field(bpy.data.objects[name], key)[0]).hexdigest() != after:
                raise ValueError(f"Failed to restore {name} / {key}")
        print(f"Restored {len(rows)} fields on {len(changed)} objects", flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args(sys.argv[sys.argv.index("--")+1:]).output
    layer = Path(__file__).with_suffix(".npz")
    if hashlib.sha256(layer.read_bytes()).hexdigest() != LAYER_SHA:
        raise ValueError("Unexpected portrait finish data")
    if output.resolve() == Path(__file__).with_name("alexander_portrait.blend").resolve():
        raise ValueError("The working portrait is not a build destination")
    if output.exists() or output.suffix != ".blend" or not bpy.data.filepath:
        raise ValueError("Require a loaded scene and a new output file")
    apply(layer)
    bpy.context.preferences.filepaths.save_version = 0
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=str(output.resolve()), compress=True):
        raise RuntimeError("Could not save portrait")
