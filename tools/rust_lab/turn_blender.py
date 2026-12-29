"""Blender comparison: build the same closed surface and write its local OBJ in mm."""
import json
import math
from pathlib import Path
import sys
import time

import bpy

source, dest = sys.argv[sys.argv.index("--") + 1:]
profile = json.loads(Path(source).read_bytes())
sides = 32


def build():
    vertices = [(0., 0., profile[0][1])]
    for radius, z in profile:
        for i in range(sides):
            a = math.tau*i/sides
            vertices.append((radius*math.cos(a), radius*math.sin(a), z))
    vertices.append((0., 0., profile[-1][1]))
    faces = []
    for i in range(sides):
        j = (i+1) % sides
        faces.append((0, 1+j, 1+i))
        for ring in range(len(profile)-1):
            a = 1+ring*sides
            faces.append((a+i, a+j, a+j+sides, a+i+sides))
        a = 1+(len(profile)-1)*sides
        faces.append((a+i, a+j, len(vertices)-1))
    mesh = bpy.data.meshes.new("Test")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    with Path(dest).open("w", encoding="ascii") as out:
        for v in mesh.vertices:
            out.write("v %.6f %.6f %.6f\n" % tuple(v.co))
        for p in mesh.polygons:
            out.write("f " + " ".join(str(i+1) for i in p.vertices) + "\n")
    bpy.data.meshes.remove(mesh)


start = time.perf_counter()
build()
print("mesh_ms", 1000*(time.perf_counter()-start))
