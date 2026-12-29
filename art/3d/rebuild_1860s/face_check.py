"""Audit the saved, evaluated body at five positions of its portrait shape key."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_foundation import surface_data, use_render_surface


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    scene = bpy.data.scenes.get("WORK") or bpy.context.scene
    bpy.context.window.scene = scene
    use_render_surface(scene)
    body = scene.objects["Alexander II | Body"]
    key = body.data.shape_keys.key_blocks["Alexander II | Portrait"]
    original = key.value
    src = Path(bpy.data.filepath)
    result = {"input": str(src), "input_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
              "blender": bpy.app.version_string, "scene": scene.name, "object": body.name, "key": key.name,
              "surface": [(m.name, m.type, m.levels) for m in body.modifiers if m.type in {"MULTIRES", "SUBSURF"}],
              "test": "BVHTree; unique pairs of intersecting evaluated triangles without shared vertices",
              "positions": []}
    try:
        for weight in (0, .25, .5, .75, 1):
            key.value = weight
            bpy.context.view_layer.update()
            check = surface_data(body)
            result["positions"].append({"value": weight, "pairs": check["evaluated_self_intersections"],
                                        "regions": check["intersection_regions_H"], "examples": check["intersection_examples"]})
    finally:
        key.value = original
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    if any(p["pairs"] for p in result["positions"]):
        raise RuntimeError(f"Portrait blend has self-intersections; see {args.out}")


if __name__ == "__main__":
    main()
