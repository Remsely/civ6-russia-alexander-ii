"""Render scalp and brow review angles on a saved groomed foundation."""

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


VIEWS = (
    ("front", "HEAD_FRONT", 0, 0),
    ("right", "HEAD_RIGHT", -90, 0),
    ("back", "HEAD_BACK", 180, 0),
    ("left", "HEAD_LEFT", 90, 0),
    ("three-quarter", "HEAD_FRONT", -32, 0),
    ("top", "HEAD_FRONT", -30, 57),
    ("below", "HEAD_FRONT", -24, -23),
)


def check_contacts(path):
    """Sample hair roots against both moving supports at five marked poses."""
    import numpy as np
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from portrait_motion_review import positions
    from scalp_groom import Skin
    from whisker_review import signed_distance

    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    frames = {}
    for frame in (1,35,69,109,144):
        scene.frame_set(frame)
        skin = Skin(scene)
        graph = bpy.context.evaluated_depsgraph_get()
        cap = scene.objects["Scalp | Root bed"].evaluated_get(graph)
        mesh = cap.data
        mesh.calc_loop_triangles()
        points = [cap.matrix_world @ vertex.co for vertex in mesh.vertices]
        tris = np.array([tri.vertices[:] for tri in mesh.loop_triangles])
        tree = BVHTree.FromPolygons(points,tris,all_triangles=True)
        folds = sum(i<j and not np.any(tris[i,:,None]==tris[j])
                    for i,j in tree.overlap(tree))
        degenerate = sum(f.area<1e-10 for f in mesh.polygons)
        roots = {}
        for obj in scene.collection.children["Scalp"].all_objects:
            if obj.type=="CURVE":
                coords,starts,_ = positions(obj,graph)
                distances = [min(signed_distance(tree,p),signed_distance(skin.tree,p)) for p in coords[starts]]
                roots[obj.name] = {"count":len(starts),"max_gap_H":max(distances),
                                   "floating":sum(d>.0001 for d in distances)}
        frames[frame] = {"cap_crossings":folds,"degenerate_faces":degenerate,"roots":roots}
    errors = [frame for frame,row in frames.items() if row["cap_crossings"] or row["degenerate_faces"]
              or any(g["floating"] for g in row["roots"].values())]
    payload = {"source_sha256":hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
               "frames":frames,"failed_frames":errors}
    path.write_text(json.dumps(payload,indent=2),encoding="utf-8")
    if errors:
        raise ValueError(f"Scalp support or root clearance failed at frames {errors}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", type=int, default=18)
    parser.add_argument("--views", nargs="+", choices=[v[0] for v in VIEWS])
    parser.add_argument("--contacts", action="store_true",help="Write the five-pose root and surface audit")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    args.output.mkdir(exist_ok=True, parents=True)
    if args.contacts:
        check_contacts(args.output/"scalp-contact-audit.json")
        return
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    camera = scene.camera
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.cycles.samples = args.samples
    for name, plane_name, azimuth, elevation in VIEWS:
        if args.views and name not in args.views:
            continue
        plane = scene.objects[plane_name]
        center = plane.matrix_world.translation.copy()
        if elevation:
            center = Vector((.04, 0, .933))
        az, el = math.radians(azimuth), math.radians(elevation)
        direction = Vector((math.cos(az)*math.cos(el), math.sin(az)*math.cos(el), math.sin(el)))
        camera.location = center + 1.2 * direction
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        width, height = plane.data.size
        camera.data.ortho_scale = plane.empty_display_size * height / max(width, height)
        scene.render.resolution_x, scene.render.resolution_y = width, height
        scene.render.filepath = str((args.output / (name + ".png")).resolve())
        bpy.context.view_layer.update()
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
