"""Project a fixed set of anatomical guides through a review camera."""

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from head_review import head_axes


def capture_guides_basis(scene, rig):
    """Freeze guide geometry in the baseline rig's rest coordinates."""
    origin, left, forward, up = head_axes(rig)
    return {
        "origin": list(origin),
        "left": list(left),
        "forward": list(forward),
        "up": list(up),
        "eyes": {name: list(rig.data.bones[name].head_local) for name in ("eye_r", "eye_l")},
        "world_scale": scene.unit_settings.scale_length,
    }


def projected_guides(scene, camera, transform, basis):
    origin = Vector(basis["origin"])
    left = Vector(basis["left"])
    forward = Vector(basis["forward"])
    up = Vector(basis["up"])

    def project(point):
        ndc = world_to_camera_view(scene, camera, transform @ point)
        return [ndc.x, 1 - ndc.y]

    def segment(center, direction, start, end):
        return [project(center + direction * distance) for distance in (start, end)]

    depth_tick_spacing = .02
    return {
        "schema_version": 1,
        "coordinate_space": "normalized-top-left",
        "origin": project(origin),
        "vertical": segment(origin, up, -.13, .11),
        "left_right": segment(origin, left, -.115, .115),
        "depth": segment(origin, forward, -.15, .09),
        "eyes": {name: project(Vector(point)) for name, point in basis["eyes"].items()},
        "sagittal_plane": [
            project(origin + up * height + forward * depth)
            for height, depth in ((-.12, -.105), (.095, -.105), (.095, .09), (-.12, .09))
        ],
        "depth_ticks": [
            segment(origin + forward * (index * depth_tick_spacing), up, -.004, .004)
            for index in range(-6, 5)
        ],
        "depth_tick_spacing": depth_tick_spacing,
        "labels": {
            "vertical": ["down", "up"],
            "left_right": ["anatomical_right", "anatomical_left"],
            "depth": ["back", "front"],
            "eyes": {"eye_r": "anatomical_right", "eye_l": "anatomical_left"},
            "eye_point": "baseline rest-pose eye bone center",
        },
        "frame": scene.frame_current,
        "projection": camera.data.type,
        "world_scale": basis["world_scale"],
    }
