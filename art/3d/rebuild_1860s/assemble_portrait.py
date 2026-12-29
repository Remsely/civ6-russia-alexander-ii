"""Assemble the editable hair and face and save a playable local Blender study."""
import argparse
from pathlib import Path
import sys

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from facial_pose import SMILE, STERN, build, carry_rest_groom, skin_surface
from portrait_materials import build as apply_materials, match_hair_in_studio
from portrait_cheeks import refine
import speech_pose
import regalia
import portrait_motion
import lip_finish
import orbital_sculpt
import audience_pose
import portrait_alar_finish
import portrait_anatomy_finish
import portrait_brow_finish
import portrait_complexion_finish
import portrait_facialhair_finish
import portrait_textiles_finish
import portrait_age_registration
import portrait_eye_registration
import portrait_groom_registration
import portrait_figure_registration
import portrait_craniofacial_planes
import portrait_orbital_planes
import portrait_brow_arch
import portrait_cheek_volume
import portrait_hair_volume
import portrait_detail_orbits
import portrait_detail_cheeks
import portrait_detail_midface
import portrait_detail_vermilion
import portrait_detail_sides
import portrait_detail_groom
import portrait_detail_pinna
import portrait_canthus_relief
import portrait_concha_depth
import portrait_left_moustache_turn
import portrait_brow_nasion_fit
import portrait_temporal_brow
import portrait_left_brow_clearance
import portrait_upper_helix_groom
import portrait_oblique_orbit
import portrait_left_brow_underside
import portrait_brow_lod_attachment
import portrait_brow_blink_shafts
import portrait_brow_socket_fit
import portrait_brow_groom_fit
import portrait_cheek_likeness
import portrait_jaw_contour
import portrait_jaw_whiskers
import portrait_chin_pad
import portrait_scalp_relief
import portrait_forelock
import portrait_forelock_arch
import portrait_forelock_comb
import portrait_forelock_fibers
import portrait_forelock_join
import portrait_forelock_surface
import portrait_mature_planes
import portrait_skin_definition
import portrait_expression_lines
import portrait_temporal_commissure
import portrait_upper_lid_fold
import portrait_lid_gaze
import portrait_infraorbital_volume
import portrait_lower_lid_skin
import portrait_lower_waterline
import portrait_superciliary_planes
import portrait_brow_character
import portrait_iris_finish
import portrait_medial_brow
import portrait_lid_likeness
import portrait_lower_lid_roll
import portrait_orbit_skin
import portrait_brow_likeness
import portrait_lashes
import portrait_moustache_projection
import portrait_coat_structure
import portrait_decoration_fit
import portrait_order_relief
import portrait_coat_textiles

BUILD = HERE.parents[2] / "art/build/rebuild-1860s"
GROOM = ("Scalp", "Brows", "Whiskers")


def fit_registered_features(work):
    body = work.objects["Alexander II | Body"]
    # The fitted groom replaces the earlier shaft keys and LOD attachment.
    # Reapplying those earlier stages would bind the finished fibers twice.
    if body.get(portrait_brow_socket_fit.MARKER) and body.get(portrait_brow_groom_fit.MARKER):
        return
    window = bpy.context.window
    original_scene, frame = window.scene, work.frame_current
    try:
        window.scene = work
        work.frame_set(1)
        portrait_anatomy_finish.apply(work)
        portrait_alar_finish.apply(work)
        portrait_facialhair_finish.apply(work)
        portrait_brow_finish.apply(work)
        portrait_complexion_finish.apply(work)
        portrait_textiles_finish.apply(work)
        portrait_age_registration.apply(work)
        portrait_eye_registration.apply(work)
        portrait_groom_registration.apply(work)
        portrait_figure_registration.apply(work)
        portrait_eye_registration.round_lower_lids(work)
        portrait_craniofacial_planes.apply(work)
        portrait_orbital_planes.apply(work)
        portrait_cheek_volume.apply(work)
        portrait_hair_volume.apply(work)
        portrait_coat_structure.apply(work)
        portrait_decoration_fit.apply(work)
        portrait_order_relief.apply(work)
        portrait_coat_textiles.apply(work)
        # Fit the common follicle anchors before draping the brow shafts.
        # Rebaking the generic fit later would overwrite their pose corrections.
        if not work.objects["Alexander II | Body"].get(portrait_brow_arch.MARKER):
            portrait_anatomy_finish.bind_performance(work)
        portrait_brow_arch.apply(work)
        portrait_detail_orbits.apply(work)
        portrait_detail_cheeks.apply(work)
        portrait_detail_midface.apply(work)
        portrait_detail_vermilion.apply(work)
        portrait_detail_sides.apply(work)
        portrait_detail_groom.apply(work)
        portrait_detail_pinna.apply(work)
        portrait_brow_arch.bind_material_roots(work, final_detail=True)
        portrait_canthus_relief.apply(work)
        portrait_concha_depth.apply(work)
        portrait_left_moustache_turn.apply(work)
        portrait_brow_nasion_fit.apply(work)
        portrait_temporal_brow.apply(work)
        portrait_moustache_projection.apply(work)
        portrait_brow_nasion_fit.seat_lifted_roots(work)
        portrait_left_brow_clearance.apply(work)
        portrait_upper_helix_groom.apply(work)
        portrait_oblique_orbit.apply(work)
        portrait_left_brow_underside.apply(work)
        portrait_brow_lod_attachment.apply(work)
        portrait_brow_blink_shafts.apply(work)
        portrait_brow_socket_fit.apply(work)
        portrait_brow_groom_fit.apply(work)
    finally:
        work.frame_set(frame)
        window.scene = original_scene


def finish_likeness(work):
    fit_registered_features(work)
    window = bpy.context.window
    original_scene, frame = window.scene, work.frame_current
    try:
        window.scene = work
        work.frame_set(1)
        portrait_cheek_likeness.apply(work)
        portrait_medial_brow.apply(work)
        portrait_lid_likeness.apply(work)
        portrait_lower_lid_roll.apply(work)
        # Both sets of hair follicles are fitted on the final skin surface.
        portrait_brow_likeness.apply(work)
        portrait_lashes.apply(work)
        portrait_orbit_skin.apply(work)
        portrait_jaw_contour.apply(work)
        portrait_jaw_whiskers.apply(work)
        portrait_scalp_relief.apply(work)
        portrait_forelock.apply(work)
        portrait_chin_pad.apply(work)
        portrait_forelock_arch.apply(work)
        portrait_forelock_comb.apply(work)
        portrait_forelock_fibers.apply(work)
        portrait_forelock_join.apply(work)
        portrait_forelock_surface.apply(work)
        portrait_mature_planes.apply(work)
        portrait_skin_definition.apply(work)
        portrait_expression_lines.apply(work)
        portrait_temporal_commissure.apply(work)
        portrait_upper_lid_fold.apply(work)
        portrait_lid_gaze.apply(work)
        portrait_brow_lod_attachment.bind_detailed(work)
        portrait_infraorbital_volume.apply(work)
        portrait_lower_lid_skin.apply(work)
        portrait_lower_waterline.apply(work)
        portrait_superciliary_planes.apply(work)
        portrait_superciliary_planes.fit_glabellar_folds()
        portrait_brow_character.apply(work)
        portrait_brow_character.soften_temporal_fibers(work)
        portrait_iris_finish.apply(work)
    finally:
        work.frame_set(frame)
        window.scene = original_scene


def prepare_portrait_view(audience):
    """Use the scene's studio lighting for the initial portrait in Blender."""
    bpy.context.window.scene = audience
    audience.frame_set(1)
    audience.cycles.use_preview_denoising = True
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.camera = audience.camera
            space.region_3d.view_perspective = "CAMERA"
            space.region_3d.view_camera_zoom = 10
            space.shading.type = "RENDERED"
            space.shading.use_scene_lights = True
            space.shading.use_scene_world = True
            space.overlay.show_overlays = False


def add_eye_reflection(scene):
    # A small frontal softbox gives the wet eye a moving studio reflection.
    # Its receiver list excludes skin, cloth and metal.
    eyes = bpy.data.collections.new("Studio receivers | Eyes")
    for name in ("Eye.L","Eye.R"):
        eyes.objects.link(scene.objects[name])
    light = bpy.data.lights.new("Eyes | Softbox", "AREA")
    light.shape, light.energy, light.size = "DISK", 4.0, .125
    light.diffuse_factor, light.volume_factor = 0, 0
    source = bpy.data.objects.new(light.name,light)
    bpy.data.collections["Studio"].objects.link(source)
    source.location = (.67,-.14,1.125)
    source.rotation_euler = (Vector((.08,0,.924))-source.location).to_track_quat("-Z","Y").to_euler()
    source.light_linking.receiver_collection = eyes


def import_collections(path, names, scenes):
    if any(name in bpy.data.collections for name in names):
        raise ValueError(f"Collection already present: {names}")
    with bpy.data.libraries.load(str(path.resolve(strict=True)), link=False) as (available, requested):
        if not set(names) <= set(available.collections):
            raise ValueError(f"Missing {names} in {path}: {available.collections}")
        requested.collections = list(names)
    for collection in requested.collections:
        for scene in scenes:
            scene.collection.children.link(collection)


def animate(keys, scenes):
    curves = {
        "Blink.L": ((1, 0), (8, 0), (11, 1), (12, 1), (16, 0), (77, 0), (80, 1), (84, 0), (100, 0)),
        "Blink.R": ((1, 0), (8, 0), (11, 1), (12, 1), (16, 0), (77, 0), (80, 1), (84, 0), (100, 0)),
        SMILE: ((1, 0), (18, 0), (32, 1), (42, 1), (53, 0), (100, 0)),
        STERN: ((1, 0), (51, 0), (64, 1), (74, 1), (86, .55), (98, 0), (100, 0)),
        speech_pose.OPEN: ((1,0),(93,0),(103,.58),(109,1),(114,.50),(120,.10),(127,0),(144,0)),
        speech_pose.ROUND: ((1,0),(108,0),(117,.20),(127,1),(132,.74),(140,0),(144,0)),
    }
    for name, frames in curves.items():
        key = keys.key_blocks[name]
        for frame, value in frames:
            key.value = value
            key.keyframe_insert("value", frame=frame, group=name.split(" | ")[0].split(".")[0])
    action = keys.animation_data.action
    action.name = "Alexander II | Eyes, expression and vowels"
    for scene in scenes:
        scene.render.fps = 24
        scene.frame_start, scene.frame_end = 1, 144
        for name, frame in (("Neutral", 1), ("Blink", 11), ("Content", 36), ("Stern", 68),
                            ("Blink in expression", 80), ("А", 109), ("О", 127), ("Neutral return", 144)):
            scene.timeline_markers.new(name, frame=frame)
        scene.frame_set(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scalp", type=Path, default=BUILD / "scalp-waves.blend")
    parser.add_argument("--whiskers", type=Path, default=BUILD / "whiskers-groom.blend")
    parser.add_argument("--tunic", type=Path, default=BUILD / "tunic.blend")
    parser.add_argument("--lower", type=Path, default=BUILD / "lower-dress.blend")
    parser.add_argument("--output", type=Path, default=BUILD / "portrait-procedural.blend")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    output = args.output.resolve()
    if output in (Path(bpy.data.filepath).resolve(), args.scalp.resolve(), args.whiskers.resolve(),
                  args.tunic.resolve(), args.lower.resolve(),
                  HERE / "alexander_foundation.blend", HERE / "alexander_portrait.blend"):
        raise ValueError("The assembled portrait needs a separate output")
    work, portrait = bpy.data.scenes["WORK"], bpy.data.scenes["PORTRAIT"]
    bpy.context.window.scene = work
    import_collections(args.scalp, ("Scalp", "Brows"), (work, portrait))
    import_collections(args.whiskers, ("Whiskers",), (work, portrait))
    bpy.context.view_layer.update()
    body = work.objects["Alexander II | Body"]
    mobile = [obj for name in ("Brows", "Whiskers") for obj in bpy.data.collections[name].all_objects]
    initial, faces = skin_surface(body, triangles=True)
    refine(body)
    lip_finish.build(body)
    orbital_sculpt.build(body)
    carry_rest_groom(mobile, initial, faces, skin_surface(body))
    apply_materials(work)
    match_hair_in_studio()
    speech_pose.build(work)
    keys = build(work, mobile, (*speech_pose.POSES, "Blink.L", "Blink.R"))
    animate(keys, (work, portrait))
    import_collections(args.tunic, ("Tunic",), (work, portrait))
    import_collections(args.lower, ("Lower dress",), (work, portrait))
    bpy.context.view_layer.update()
    coat = bpy.data.collections["Tunic"].all_objects
    regalia.build(work,[coat["Tunic | Broadcloth body"],coat["Tunic | Scarlet breast facing"]])
    portrait_motion.build(work,portrait)
    add_eye_reflection(work)
    for scene in (work, portrait):
        scene["art_stage"] = "Dress uniform, editable portrait and facial performance"
    audience = portrait.copy()
    audience.name = "AUDIENCE"
    audience.use_fake_user = True
    audience_pose.build(audience)
    camera = bpy.data.objects.new("Audience camera",portrait.camera.data.copy())
    bpy.data.collections["Studio"].objects.link(camera)
    audience.camera = camera
    target = Vector((.012,0,.730))
    camera.location = target+Vector((1.64,-.75,.06))
    camera.rotation_euler = (target-camera.location).to_track_quat("-Z","Y").to_euler()
    camera.data.ortho_scale = .605
    audience.render.resolution_x,audience.render.resolution_y = 720,850
    audience.render.resolution_percentage = 100
    finish_likeness(work)
    # The foundation hid its softboxes for solid-mode sculpting. A material
    # viewport using the scene lights must also see them in its own view layer.
    for scene in (work,portrait,audience):
        for light in (obj for obj in scene.objects if obj.type == "LIGHT"):
            for layer in scene.view_layers:
                light.hide_set(False,view_layer=layer)
    prepare_portrait_view(audience)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True)


if __name__ == "__main__":
    main()
