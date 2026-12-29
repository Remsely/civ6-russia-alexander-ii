"""Shared head cameras and neutral studio for Blender-side review scripts."""
import math

import bpy
from mathutils import Matrix, Vector


PORTRAIT_SIZE = 1024
HEAD_VIEWS = (
    "portrait", "front", "threequarter", "profile", "opposite", "back", "below", "above",
    "mouth", "mouth-angle", "eyes", "eyes-angle", "eyes-opposite", "eyes-below", "scene-front",
)


def portrait_camera(calibration, fit, camera):
    azimuth, elevation, roll, log_scale, center_x, center_y = fit["parameters"]
    distance = fit["distance_m"]
    direction = Vector((math.sin(azimuth) * math.cos(elevation),
                        math.sin(elevation), math.cos(azimuth) * math.cos(elevation)))
    right = Vector((math.cos(azimuth), 0, -math.sin(azimuth)))
    up = direction.cross(right)
    right, up = right * math.cos(roll) + up * math.sin(roll), up * math.cos(roll) - right * math.sin(roll)
    basis = Matrix(calibration["basis"])
    camera.location = Vector(calibration["origin"]) + (basis @ direction) * distance
    camera.rotation_euler = Matrix([basis @ axis for axis in (right, up, direction)]).transposed().to_euler()
    camera.data.type = "PERSP"
    camera.data.sensor_fit = "VERTICAL"
    camera.data.sensor_height = 36
    camera.data.lens = distance * math.exp(log_scale) * 36 / PORTRAIT_SIZE
    camera.data.shift_x = (PORTRAIT_SIZE / 2 - center_x) / PORTRAIT_SIZE
    camera.data.shift_y = (center_y - PORTRAIT_SIZE / 2) / PORTRAIT_SIZE


def head_transform(rig):
    return rig.matrix_world @ rig.pose.bones["head"].matrix @ rig.data.bones["head"].matrix_local.inverted()


def head_axes(rig):
    eye_left = rig.data.bones["eye_l"].head_local
    eye_right = rig.data.bones["eye_r"].head_local
    left = (eye_left - eye_right).normalized()
    forward = left.cross(Vector((0, 0, 1))).normalized()
    up = forward.cross(left).normalized()
    return (eye_left + eye_right) * .5, left, forward, up


def stage(scene):
    rig = scene.objects["HumanRig"]
    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.hide_render = True
    collection = bpy.data.collections.new("V2.5 Head review")
    scene.collection.children.link(collection)
    camera = bpy.data.objects.new("Head review camera", bpy.data.cameras.new("Head review camera"))
    collection.objects.link(camera)
    camera.data.clip_start = .01
    scene.camera = camera
    lights = []
    for name, power, size, color in (
        ("Key", 3.2, .17, (1.0, .89, .76)),
        ("Fill", .66, .29, (.82, .90, 1.0)),
        ("Hair rim", .85, .24, (1.0, .92, .85)),
    ):
        light = bpy.data.lights.new("Head review – " + name, "AREA")
        light.energy, light.shape, light.size, light.color = power, "DISK", size, color
        obj = bpy.data.objects.new(light.name, light)
        collection.objects.link(obj)
        lights.append(obj)
    scene.world = bpy.data.worlds.new("Head review – neutral studio")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs["Color"].default_value = (.085, .085, .085, 1)
    scene.render.engine = "BLENDER_EEVEE" if bpy.app.version >= (5, 0, 0) else "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = scene.render.resolution_y = PORTRAIT_SIZE
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -.15
    scene.view_settings.gamma = 1.0
    return rig, camera, lights


def aim(scene, rig, camera, lights, view, calibration, fit, original_pose):
    """Position the review camera and studio lights at the current frame."""
    transform = head_transform(rig)
    eye_center, left, forward, up = head_axes(rig)
    views = {
        "front": forward, "threequarter": (forward + .65 * left).normalized(), "profile": left,
        "opposite": -left, "back": -forward, "below": (.68 * forward - .73 * up).normalized(),
        "above": (.68 * forward + .73 * up).normalized(),
    }
    zoom_eye = view.startswith("eyes")
    zoom_mouth = view.startswith("mouth")
    is_profile = view in {"profile", "opposite"}
    target = transform @ (eye_center - up * (.074 if zoom_mouth else .003 if zoom_eye else .023)
                          - forward * (.052 if is_profile else 0.))
    if view == "portrait":
        portrait_camera(calibration, fit, camera)
        bpy.context.view_layer.update()
        camera.matrix_world = transform @ original_pose.inverted() @ camera.matrix_world
    else:
        if view == "eyes-opposite":
            direction = (forward - .65 * left).normalized()
        elif view == "eyes-below":
            direction = (forward - .45 * up).normalized()
        elif zoom_mouth or zoom_eye:
            direction = views["threequarter" if view.endswith("-angle") else "front"]
        elif view == "scene-front":
            # Blender's named front view is along world -Y.
            direction = transform.to_3x3().inverted() @ Vector((0, -1, 0))
        else:
            direction = views[view]
        camera.data.type = "ORTHO"
        camera.data.shift_x = camera.data.shift_y = 0
        camera.data.ortho_scale = .110 if zoom_mouth else .155 if zoom_eye else .345 if is_profile else .327
        camera.location = target + transform.to_3x3() @ direction * .72
        camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    camera_up = camera.matrix_world.to_3x3() @ Vector((0, 1, 0))
    camera_right = camera.matrix_world.to_3x3() @ Vector((1, 0, 0))
    toward_camera = (camera.location - target).normalized()
    scenery_center = transform @ (eye_center - up * .023)
    for light, offset in zip(lights, (
        .19 * toward_camera + .13 * camera_right + .17 * camera_up,
        .15 * toward_camera - .17 * camera_right + .04 * camera_up,
        -.12 * toward_camera - .05 * camera_right + .16 * camera_up,
    )):
        light.location = scenery_center + offset
        light.rotation_euler = (scenery_center - light.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
