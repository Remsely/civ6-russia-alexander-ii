"""Render one saved scene with a fixed review camera set in background Blender."""
import argparse
import json
import math
from pathlib import Path
import sys
from time import perf_counter

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
from head_review import HEAD_VIEWS, aim, head_axes, head_transform, stage
from head_review_guides import capture_guides_basis, projected_guides


CAMERA_FIELDS = (
    "type", "sensor_fit", "sensor_width", "sensor_height", "lens", "ortho_scale",
    "shift_x", "shift_y", "clip_start", "clip_end",
)
HEAD_MESHES = {"Head", "Eyes", "Eyelids", "Eyelids – fitted crease"}


def matrix_rows(matrix):
    return [list(row) for row in matrix]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def configure_render(scene, shading):
    render = scene.render
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.use_border = render.use_crop_to_border = False
    render.use_compositing = render.use_sequencer = render.use_multiview = False
    render.use_motion_blur = False
    render.image_settings.color_depth = "8"
    render.image_settings.color_management = "FOLLOW_SCENE"
    render.dither_intensity = 1
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.use_curve_mapping = False
    if shading == "clay":
        for obj in scene.objects:
            if obj.type in {"MESH", "CURVE", "CURVES", "SURFACE", "VOLUME", "POINTCLOUD"}:
                obj.hide_render |= obj.name not in HEAD_MESHES
        render.engine = "BLENDER_WORKBENCH"
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.view_settings.exposure = 0
        settings = scene.display.shading
        settings.light = "STUDIO"
        settings.studiolight_rotate_z = 0
        settings.color_type = "SINGLE"
        settings.single_color = (.53, .53, .53)
        settings.background_type = "WORLD"
        settings.show_shadows = True
        settings.show_cavity = settings.show_specular_highlight = False
        settings.show_xray = settings.show_object_outline = False
        scene.display.render_aa = "32"


def capture_camera(camera, lights, head_inverse):
    return {
        "head_space_matrix": matrix_rows(head_inverse @ camera.matrix_world),
        "projection": {name: getattr(camera.data, name) for name in CAMERA_FIELDS},
        "head_space_light_matrices": [matrix_rows(head_inverse @ light.matrix_world) for light in lights],
    }


def apply_camera(spec, camera, lights, transform):
    for name in CAMERA_FIELDS:
        setattr(camera.data, name, spec["projection"][name])
    camera.matrix_world = transform @ Matrix(spec["head_space_matrix"])
    for light, rows in zip(lights, spec["head_space_light_matrices"], strict=True):
        light.matrix_world = transform @ Matrix(rows)
    bpy.context.view_layer.update()


def shot_metadata(scene, rig, camera, transform):
    _, left, forward, _ = head_axes(rig)
    camera_axis = (transform.to_3x3().inverted() @ camera.matrix_world.to_3x3().col[2]).normalized()
    projected = {}
    for key in ("eye_l", "eye_r"):
        eye_center_world = transform @ rig.data.bones[key].head_local
        point = world_to_camera_view(scene, camera, eye_center_world)
        projected[key] = [point.x, 1 - point.y]
    return {
        "world_matrix": matrix_rows(camera.matrix_world),
        "yaw_from_head_forward_deg": math.degrees(math.atan2(camera_axis.dot(left), camera_axis.dot(forward))),
        "angle_from_head_forward_deg": math.degrees(camera_axis.angle(forward)),
        "eye_bone_centers_ndc": projected,
    }


def capture_pins(args, scene, camera, lights, frozen, transform, views):
    from head_surface import SurfacePins, TopologyMismatch

    surface = SurfacePins(scene, [obj.name for obj in scene.objects
                                  if obj.type == "MESH" and not obj.hide_render])
    if args.pins_from:
        pins = read_json(args.pins_from)["pins"]
    else:
        pins = json.loads(args.pins)
        for pin in pins:
            apply_camera(frozen[pin["view"]], camera, lights, transform)
            try:
                pin["anchor"] = surface.capture(camera, "Head", pin["point"])
            except ValueError as exc:
                raise ValueError(f"Surface pin {pin['name']!r} in view {pin['view']!r}: {exc}") from exc
    projections = {}
    for view in views:
        apply_camera(frozen[view], camera, lights, transform)
        projections[view] = {}
        for pin in pins:
            try:
                point = surface.project(camera, pin["anchor"])
            except TopologyMismatch:
                point = {"status": "topology_mismatch", "point": None, "blocking_object": None, "world": None}
            projections[view][pin["name"]] = point
    return {
        "schema_version": 1,
        "coordinate_space": "normalized-top-left",
        "frame": scene.frame_current,
        "pins": pins,
        "views": projections,
    }


def freeze_view(scene, rig, camera, lights, view, calibration, head_inverse):
    aim(scene, rig, camera, lights, view, calibration["anchors"], calibration["fit"],
        Matrix(calibration["original_head_matrix"]))
    if view == "threequarter":
        camera.data.ortho_scale = .36
    if view in {"threequarter", "scene-front"}:
        camera.data.shift_x = .12
    return capture_camera(camera, lights, head_inverse)


def render_shot(scene, rig, camera, lights, spec, transform, path):
    apply_camera(spec, camera, lights, transform)
    scene.render.filepath = str(path)
    metadata = shot_metadata(scene, rig, camera, transform)
    start = perf_counter()
    bpy.ops.render.render(write_still=True)
    metadata["render_seconds"] = round(perf_counter() - start, 3)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--frame", type=int, required=True)
    parser.add_argument("--views", required=True)
    parser.add_argument("--shading", choices=("clay", "studio"), required=True)
    parser.add_argument("--cameras", type=Path)
    parser.add_argument("--guides", action="store_true", help="write the projected baseline guides beside each shot")
    parser.add_argument("--sections", action="store_true")
    parser.add_argument("--pins")
    parser.add_argument("--pins-from", type=Path)
    parser.add_argument("--shots", help="explicit motion shots, with one frame per shot")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    views = args.views.split(",")
    if len(set(views)) != len(views) or any(view not in HEAD_VIEWS for view in views):
        parser.error("views must be unique and selected from " + ", ".join(HEAD_VIEWS))
    scene = bpy.data.scenes.get(args.scene)
    if scene is None:
        parser.error(f"scene {args.scene!r} is absent from {bpy.data.filepath}")
    if not scene.frame_start <= args.frame <= scene.frame_end:
        parser.error(f"frame {args.frame} is outside {scene.frame_start}..{scene.frame_end} in {scene.name!r}")
    if scene.objects.get("Head") is None or scene.objects.get("HumanRig") is None:
        parser.error("scene must contain Head and HumanRig")
    bpy.context.window.scene = scene
    scene.frame_set(args.frame, subframe=0)
    rig, camera, lights = stage(scene)
    configure_render(scene, args.shading)
    bpy.context.view_layer.update()
    transform = head_transform(rig)
    head_inverse = transform.inverted()
    needs_basis = args.guides or args.sections
    calibration = read_json(args.calibration)
    frozen = read_json(args.cameras) if args.cameras else {}
    if args.cameras and set(frozen) != set(views):
        parser.error("frozen cameras do not match the requested views")
    if args.cameras and needs_basis and any("guides_basis" not in frozen[view] for view in views):
        parser.error("frozen cameras are missing the baseline guide basis")
    guides_basis = capture_guides_basis(scene, rig) if needs_basis and not args.cameras else None
    shots = {}
    if args.shots:
        schedule = json.loads(args.shots)
        for shot in schedule:
            if not scene.frame_start <= shot["frame"] <= scene.frame_end:
                parser.error(f"shot {shot['id']!r} frame {shot['frame']} is outside "
                             f"{scene.frame_start}..{scene.frame_end} in {scene.name!r}")
        args.out.mkdir()
        if not args.cameras:
            for view in views:
                frozen[view] = freeze_view(scene, rig, camera, lights, view, calibration, head_inverse)
        for shot in schedule:
            frame = shot["frame"]
            view = shot["view"]
            scene.frame_set(frame, subframe=0)
            scene.camera = camera
            bpy.context.view_layer.update()
            metadata = render_shot(scene, rig, camera, lights, frozen[view], head_transform(rig),
                                   args.out / f"{shot['id']}.png")
            shots[shot["id"]] = {**metadata, "frame": frame, "view": view}
    else:
        args.out.mkdir()
        for view in views:
            if not args.cameras:
                frozen[view] = freeze_view(scene, rig, camera, lights, view, calibration, head_inverse)
                if guides_basis is not None:
                    frozen[view]["guides_basis"] = guides_basis
            shots[view] = render_shot(scene, rig, camera, lights, frozen[view], transform, args.out / f"{view}.png")
            if args.guides:
                guides = projected_guides(scene, camera, transform, frozen[view]["guides_basis"])
                write_json(args.out / f"{view}.guides.json", guides)
    # Pin picking repositions the transient camera, so measure only after saving clean frames.
    if args.pins or args.pins_from:
        pins = capture_pins(args, scene, camera, lights, frozen, transform, views)
        write_json(args.out / "surface-pins.json", pins)
    if args.sections:
        from head_sections import capture_sections

        data = capture_sections(scene, transform, frozen[views[0]]["guides_basis"])
        write_json(args.out / "sections.json", data)
    write_json(args.out / "cameras.json", frozen)
    write_json(args.out / "render.json", {
        "blender": bpy.app.version_string,
        "blender_build_hash": bpy.app.build_hash.decode("ascii"),
        "source": bpy.data.filepath,
        "scene": scene.name,
        "frame": args.frame,
        "timeline_fps": scene.render.fps / scene.render.fps_base,
        "shading": args.shading,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "engine": scene.render.engine,
        "samples": scene.display.render_aa if args.shading == "clay" else scene.eevee.taa_render_samples,
        "view_transform": scene.view_settings.view_transform,
        "display_device": scene.display_settings.display_device,
        "look": scene.view_settings.look,
        "exposure": scene.view_settings.exposure,
        "pixel_aspect": [scene.render.pixel_aspect_x, scene.render.pixel_aspect_y],
        "head_transform": matrix_rows(transform),
        "views": shots,
    })


if __name__ == "__main__":
    main()
