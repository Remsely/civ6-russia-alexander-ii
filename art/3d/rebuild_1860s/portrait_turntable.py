"""Capture or compare a neutral portrait throughout a full horizontal camera orbit."""
import argparse
import base64
from hashlib import file_digest
import io
import json
from math import cos, radians, sin
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ANGLES = range(0, 360, 10)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def capture(folder, samples, masks=False, distinct_grooms=False):
    import bpy
    from mathutils import Vector
    sys.path.insert(0, str(HERE))
    from review_foundation import use_render_surface

    folder.mkdir(parents=True, exist_ok=True)
    scene = bpy.data.scenes["WORK"]
    bpy.context.window.scene = scene
    scene.frame_set(1)
    scene.objects["Alexander II | Audience rig"].data.pose_position = "REST"
    use_render_surface(scene)
    camera = scene.camera
    target = scene.objects["HEAD_FRONT"].matrix_world.translation.copy()
    target.z += .032
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = .196
    scene.render.resolution_x, scene.render.resolution_y = 512, 544
    scene.render.resolution_percentage = 100
    scene.render.use_border = False
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.use_persistent_data = True
    scene.cycles.samples = samples
    if masks:
        import numpy as np
        from portrait_groom_ids import assign_ids, emission
        from portrait_hair_volume import pixel_projection
        from portrait_motion_review import positions
        assign_ids(scene)
        # Keep every hair mass in the visibility pass. Blue identifies the
        # near-side moustache, grey the skin, red/green the other hair.
        hair = scene.objects["Side whiskers.L"].material_slots[0].material
        right_bank = emission("Right moustache ID", (0,1,1)) if distinct_grooms else hair
        brows = emission("Brow ID", (1,0,1)) if distinct_grooms else hair
        for obj in [scene.objects["Moustache.R"], *scene.collection.children["Brows"].all_objects]:
            for slot in obj.material_slots:
                slot.link = "OBJECT"
                slot.material = right_bank if obj.name == "Moustache.R" else brows
        scene.view_settings.view_transform="Standard"
        scene.view_settings.look="None"
        scene.cycles.use_denoising=False
        scene.cycles.max_bounces=0
        scene.cycles.use_adaptive_sampling=False
        scene.cycles.use_light_tree=False
        for obj in scene.objects:
            if obj.type=="LIGHT":
                obj.hide_render=True
        shafts=positions(scene.objects["Moustache.L"],bpy.context.evaluated_depsgraph_get())[0]
        front_x=pixel_projection(scene,"HEAD_FRONT",shafts)[:,0]
        left_x=pixel_projection(scene,"HEAD_LEFT",shafts)[:,0]
        # Only clip the outer silhouette of the visible hairs at these limits.
        # The clipping plane itself must never appear as part of the outline.
        curl=shafts[(front_x>=346)&(left_x>=111)]-np.array(target)
        angles=np.linspace(0,2*np.pi,48,endpoint=False)
        ring=np.column_stack((np.cos(angles),np.sin(angles)))
    frames = {}
    for degrees in ANGLES:
        angle = radians(degrees)
        direction = Vector((cos(angle),sin(angle),0))
        camera.location = target + 2.1 * direction
        camera.rotation_euler = (-direction).to_track_quat("-Z","Y").to_euler()
        bpy.context.view_layer.update()
        path = folder / f"{degrees:03}.png"
        scene.render.filepath = str(path.resolve())
        bpy.ops.render.render(write_still=True)
        frames[degrees] = {"camera":[list(row) for row in camera.matrix_world],
                           "scale":camera.data.ortho_scale,"image":digest(path)}
        if masks:
            right=np.array((-sin(angle),cos(angle),0))
            uv=np.column_stack((curl@right,-curl[:,2]))*544/camera.data.ortho_scale + (255.5,271.5)
            indices=np.argmax(uv@ring.T,axis=0)
            frames[degrees]["curl_window"]=uv[indices].round(2).tolist()
    report = {"scene":digest(Path(bpy.data.filepath)), "views":frames,"samples":samples}
    (folder/"capture.json").write_text(json.dumps(report),encoding="utf8")


def compare(before,after,output,pair,annotations=None):
    from PIL import Image
    captures = [json.loads((p/"capture.json").read_bytes()) for p in (before,after)]
    if [c["scene"] for c in captures] != pair or captures[0]["samples"] != captures[1]["samples"]:
        raise ValueError("Mismatched turntable sources or render settings")
    frames = {}
    for angle in ANGLES:
        key = str(angle)
        rows = [c["views"][key] for c in captures]
        if any(rows[0][field] != rows[1][field] for field in ("camera","scale")):
            raise ValueError(f"Camera changed at {angle} degrees")
        frames[key] = []
        for row, folder in zip(rows,(before,after)):
            path = folder / f"{angle:03}.png"
            if digest(path) != row["image"]:
                raise ValueError(f"Stale turntable image {path}")
            with Image.open(path) as rgba:
                if rgba.size != (512,544):
                    raise ValueError(f"Incorrect render size {path}")
                back = Image.new("RGB",rgba.size,"#666463")
                back.paste(rgba,mask=rgba.getchannel("A"))
                buffer = io.BytesIO()
                back.save(buffer,format="JPEG",quality=94,subsampling=0)
                frames[key].append("data:image/jpeg;base64,"+base64.b64encode(buffer.getvalue()).decode("ascii"))
    lines = json.loads(annotations.read_bytes()) if annotations else {"sources":pair,"views":{}}
    if lines["sources"]!=pair:
        raise ValueError("Turntable contours refer to a different pair")
    output.write_text((HERE/"portrait_turntable.html").read_text(encoding="utf8")
                      .replace("__FRAMES__",json.dumps(frames,separators=(",",":")))
                      .replace("__LINES__",json.dumps(lines["views"],separators=(",",":")))
                      .replace("__SOURCES__",json.dumps(pair)),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(required=True,dest="action")
    take = actions.add_parser("capture")
    take.add_argument("folder",type=Path)
    take.add_argument("--samples",type=int,default=48)
    take.add_argument("--masks",action="store_true")
    take.add_argument("--distinct-grooms",action="store_true",help="Separate brows and each moustache bank in the mask pass.")
    combine = actions.add_parser("compare")
    for name in ("before","after","output"):
        combine.add_argument(name,type=Path)
    combine.add_argument("--sources",nargs=2,required=True)
    combine.add_argument("--lines",type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
    if args.action == "capture":
        capture(args.folder,args.samples,args.masks or args.distinct_grooms,args.distinct_grooms)
    else:
        compare(args.before,args.after,args.output,args.sources,args.lines)
