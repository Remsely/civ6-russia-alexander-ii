"""Run only inside a factory-startup Blender process. No changes to the library."""
import json
from pathlib import Path
import sys
import bpy

library, output = sys.argv[sys.argv.index("--") + 1:]
name = "Tunic | Turned gilt buttons"
with bpy.data.libraries.load(library, link=False) as (available, requested):
    if name not in available.objects:
        raise ValueError(f"No {name} in library")
    requested.objects = [name]
mesh = requested.objects[0].data
Path(output).write_text(json.dumps({
    "vertices": [list(v.co) for v in mesh.vertices],
    "faces": [list(p.vertices) for p in mesh.polygons],
    "materials": [p.material_index for p in mesh.polygons],
}), encoding="utf-8")
