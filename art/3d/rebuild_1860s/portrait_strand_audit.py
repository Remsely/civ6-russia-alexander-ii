"""Audit authored POLY hair controls without expanding them into render geometry."""
import hashlib
import json
from pathlib import Path
import sys

GROUPS = ("Scalp", "Brows", "Whiskers")
STATIC = {"Scalp | Hairline feathering", "Scalp | Fine frontal roots"}


def audit(collections):
    import numpy as np
    result = {}
    for group in collections:
        if group is None:
            raise ValueError("Missing groom collection")
        for obj in group.all_objects:
            if obj.type != "CURVE":
                continue
            curve = obj.data
            name = obj.name
            splines = list(curve.splines)
            if not splines or any(s.type != "POLY" or len(s.points) < 2 for s in splines):
                raise ValueError(f"{name}: require POLY strands with at least two points")
            sizes = np.array([len(s.points) for s in splines], dtype="<i4")
            roots = sizes.cumsum()-sizes
            count = int(sizes.sum())
            if obj.parent_type != "BONE" or obj.parent_bone != "Head" or not obj.parent or obj.parent.name != "Alexander II | Head rig":
                raise ValueError(f"{name}: head attachment changed")
            layout = hashlib.sha256(sizes)
            layout.update(np.array([(s.material_index, s.use_cyclic_u) for s in splines], "<i4"))
            row = result[name] = dict(group=group.name, strands=len(splines), points=count,
                                      layout=layout.hexdigest(), bevel=curve.bevel_depth,
                                      sides=curve.bevel_resolution, keys={})
            if not np.isfinite(curve.bevel_depth) or curve.bevel_depth <= 0:
                raise ValueError(f"{name}: missing bevel")
            keys = curve.shape_keys
            if group.name != "Brows" and name not in STATIC:
                lag = keys and keys.key_blocks.get("Strand lag")
                if not lag or lag.relative_key != keys.reference_key or lag.mute:
                    raise ValueError(f"{name}: missing Strand lag")
                animation = keys.animation_data
                fc = animation and animation.drivers.find(lag.path_from_id("value"))
                if not fc or fc.mute or fc.driver.type != "AVERAGE" or len(fc.driver.variables) != 1:
                    raise ValueError(f"{name}: missing lag driver")
                var = fc.driver.variables[0]
                target = var.targets[0]
                if var.type != "SINGLE_PROP" or target.id != obj.parent or target.data_path != '["Strand lag"]':
                    raise ValueError(f"{name}: wrong lag target")
            # Also read the two unkeyed hairline layers and the stored spline radii.
            raw = np.empty((count, 6), "<f4")
            for s, start, n in zip(splines, roots, sizes):
                for field, column, width in (("co",0,4),("radius",4,1),("tilt",5,1)):
                    arr = np.empty(n*width, "f")
                    s.points.foreach_get(field, arr)
                    raw[start:start+n, column:column+width] = arr.reshape(n,width)
            if not np.isfinite(raw).all() or (raw[:,4] < 0).any():
                raise ValueError(f"{name}: invalid spline point")
            row["raw"] = hashlib.sha256(raw).hexdigest()
            for key in keys.key_blocks if keys else ():
                if len(key.data) != count:
                    raise ValueError(f"{name}: incomplete key {key.name}")
                sha = hashlib.sha256()
                for field, width in (("co",3),("radius",1),("tilt",1)):
                    values = np.empty(count*width, "<f4")
                    key.data.foreach_get(field,values)
                    if not np.isfinite(values).all() or (field == "radius" and (values < 0).any()):
                        raise ValueError(f"{name}: invalid {field} in {key.name}")
                    sha.update(values)
                    if field == "co":
                        if key == keys.reference_key:
                            base = values.reshape(-1,3)
                        if key.name == "Strand lag":
                            delta = values.reshape(-1,3)-base
                            if np.any(delta[roots]):
                                raise ValueError(f"{name}: lag moves a strand root")
                            if not np.any(delta):
                                raise ValueError(f"{name}: empty lag")
                row["keys"][key.name] = [key.relative_key.name, key.mute, sha.hexdigest()]
    if {r["group"] for r in result.values()} != set(GROUPS):
        raise ValueError("Incomplete groom")
    return result


if __name__ == "__main__":
    import bpy
    model, output = map(Path, sys.argv[sys.argv.index("--")+1:])
    if bpy.data.filepath or output.exists() or output.suffix != ".json":
        raise ValueError("Require a fresh process and new JSON output")
    with bpy.data.libraries.load(str(model), link=False) as (_, requested):
        requested.collections = list(GROUPS)
    rows = audit(requested.collections)
    output.write_text(json.dumps(rows, sort_keys=True), encoding="utf-8")
