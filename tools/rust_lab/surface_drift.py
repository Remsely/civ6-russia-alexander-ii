"""Investigate exact surface mismatches on the two private copies from bench_surfaces."""
from pathlib import Path
import json
import sys
import numpy as np


def array(seq, field, width, dtype="f"):
    a = np.empty((len(seq), width), dtype)
    seq.foreach_get(field, a.ravel())
    return a


def edges(mesh):
    a = array(mesh.edges, "vertices", 2, "i")
    a.sort(axis=1)
    return a[np.lexsort((a[:, 1], a[:, 0]))]


def snapshot(m, fields):
    out = {}
    if "coordinates" in fields or "corners" in fields:
        out["co"] = array(m.vertices, "co", 3)
    if "edges" in fields:
        out["edges"] = edges(m)
    if "corners" in fields:
        out["loops"] = array(m.loops, "vertex_index", 1, "i").ravel()
        out["starts"] = array(m.polygons, "loop_start", 1, "i").ravel()
    if "uv" in fields:
        for uv in m.uv_layers:
            out["uv/"+uv.name] = array(uv.uv, "vector", 2)
    if "normals" in fields:
        out["normals"] = array(m.corner_normals, "vector", 3)
    return out


def match(a, b):
    # Correspondence is accepted only when the nearest map is bijective.
    from mathutils.kdtree import KDTree
    tree = KDTree(len(a))
    for i, p in enumerate(a):
        tree.insert(p, i)
    tree.balance()
    mapping = np.array([tree.find(p)[1] for p in b])
    if len(a) == len(b) == len(np.unique(mapping)):
        return mapping


def canonical(data):
    # Preserve face winding. Sort faces, keeping a permutation for corner attributes.
    starts = data["starts"]
    loops = data["loops"]
    sizes = np.diff(np.append(starts, len(loops)))
    indices = []
    for width in np.unique(sizes):
        seq = starts[sizes == width, None] + np.arange(width)
        shift = loops[seq].argmin(axis=1)
        seq = seq[:, :1] + (np.arange(width) + shift[:, None]) % width
        indices.append(seq[np.lexsort(loops[seq].T[::-1])].ravel())
    return np.sort(sizes), np.concatenate(indices)


def measure(a, b):
    row = {}
    if a.keys() != b.keys() or any(v.shape != b[k].shape for k, v in a.items()):
        return {"incompatible_arrays": True}
    if "edges" in a:
        row["same_edge_set"] = np.array_equal(a["edges"], b["edges"])
    align = slice(None)
    if "loops" in a:
        if not len(a["loops"]):
            return {"empty_faces": True}
        if not row.get("same_edge_set", True):
            mapping = match(a["co"], b["co"])
            row["bijective_nearest"] = mapping is not None
            if mapping is not None:
                b["co"] = b["co"][mapping.argsort()]
                b["loops"] = mapping[b["loops"]]
                e = np.sort(mapping[b["edges"]], axis=1)
                row["remapped_edges"] = np.array_equal(a["edges"], e[np.lexsort((e[:, 1], e[:, 0]))])
        x, i = canonical(a)
        y, j = canonical(b)
        ok = np.array_equal(x, y) and np.array_equal(a["loops"][i], b["loops"][j])
        ok = ok and row.get("remapped_edges", row.get("same_edge_set", True))
        row["same_oriented_faces"] = ok
        if ok:
            align = np.empty_like(i)
            align[i] = j
        else:
            align = None
    elif not row.get("same_edge_set", True):
        align = None
    for field in a:
        if field in ("edges", "starts", "loops") or (field != "co" and align is None):
            continue
        diff = a[field] - (b[field] if field == "co" else b[field][align])
        key = "unmatched_index_distance" if field == "co" and align is None else field
        row[key] = float(np.sqrt(np.einsum("ij,ij->i", diff, diff).max(initial=0)))
    return row


def main():
    import bpy
    work = Path(sys.argv[-1]).resolve()
    if not work.is_relative_to(Path(__file__).resolve().parents[2]/"art/build/scratch") or bpy.data.filepath:
        raise ValueError("Scratch only")
    diffs = json.loads((work/"differences.json").read_bytes())
    rows = {}
    previous = {}
    for folder in ("active", "candidate"):
        if previous:
            bpy.ops.wm.read_factory_settings(use_empty=True)
        with bpy.data.libraries.load(str(work/folder/"copy.blend"), link=False) as (_, requested):
            requested.scenes = ["WORK"]
        scene = requested.scenes[0]
        for obj in scene.objects:
            for m in obj.modifiers:
                if m.type in {"SUBSURF", "MULTIRES"} and m.show_render:
                    m.levels = m.render_levels
        bpy.context.window.scene = scene
        for frame in sorted(set(f for f, _, _ in diffs)):
            scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            for name in sorted(set(n for f,n,_ in diffs if f==frame)):
                obj = scene.objects[name].evaluated_get(graph)
                try:
                    fields = {k for f,n,k in diffs if f==frame and n==name}
                    data = snapshot(obj.to_mesh(), fields)
                    if folder == "active":
                        previous[frame, name] = data
                    else:
                        rows.setdefault(frame, {})[name] = measure(previous.pop((frame, name)), data)
                finally:
                    obj.to_mesh_clear()
            print(folder, frame, flush=True)
    with (work/"drift.json").open("x", encoding="utf-8") as out:
        json.dump(rows, out, allow_nan=False)


if __name__ == "__main__":
    main()
