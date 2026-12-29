"""Sculpt the concha and the lower antihelix of the registered portrait."""

import bpy
import numpy as np

from facial_pose import skin_surface, smoothstep
from portrait_detail_pinna import preserve_whisker_contact


NAME = "Alexander II | Concha depth"

# Native profile pixels. The left landmarks account for the 16 px anterior
# registration difference of the left reference. The helix and lobe are
# outside both fields. The amplitudes use the portrait's normalized scale.
PROFILES = (
    ("HEAD_RIGHT", -1, (208.0, 326.0), .26, .00255,
     ((200, 306), (196, 315), (194, 325), (196, 332), (202, 338), (211, 341))),
    ("HEAD_LEFT", 1, (306.0, 326.0), -.28, .00275,
     ((312, 308), (316, 318), (317, 327), (314, 335), (307, 340), (298, 341))),
)


def ridge_distance(profile, bank):
    curve = np.asarray(bank)
    edge = np.diff(curve, axis=0)
    to_start = profile[:, None] - curve[:-1]
    t = np.clip(np.sum(to_start * edge, axis=2) / np.sum(edge**2, axis=1), 0, 1)
    return np.linalg.norm(to_start - t[:, :, None] * edge, axis=2).min(axis=1)


def concha_offsets(points, work):
    delta = np.zeros_like(points)
    x, y, z = points.T
    for name, side, center, slope, inset, bank in PROFILES:
        plate = work.objects[name]
        width, height = plate.data.size
        scale = plate.empty_display_size / max(width, height)
        origin = plate.matrix_world.translation
        px = (width - 1) / 2 - side * (x - origin.x) / scale
        row = (height - 1) / 2 - (z - origin.z) / scale
        lateral = side * y
        region = np.flatnonzero((lateral > .031) & (lateral < .057)
                                & (row > 302) & (row < 348)
                                & (abs(px - center[0]) < 23))
        u, v = px[region], row[region]
        r = (v - center[1]) / 17.
        across = (u - center[0] - slope * (v - center[1])) / 12.
        bowl = 1 - smoothstep(.15, 1., np.hypot(across, r))
        ridge = 1 - smoothstep(.3, 7.8, ridge_distance(np.column_stack((u, v)), bank))
        ridge *= smoothstep(303, 315, v) * (1 - smoothstep(337, 348, v))
        # Apply a continuous map through the thickness of each fold. The
        # slope of the .008 inner taper keeps y strictly increasing even
        # at maximum inset, and the outer taper holds the helix silhouette.
        falloff = smoothstep(.031, .039, lateral[region])
        falloff *= 1 - smoothstep(.0475, .057, lateral[region])
        delta[region, 1] = side * (.00082 * ridge - inset * bowl) * falloff
    return preserve_whisker_contact(points, delta, work)


def apply(work):
    """Add the idempotent pre-armature offset on the registered L2 table."""
    body = work.objects["Alexander II | Body"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    if group.get(NAME):
        return
    lookup = next(node for node in group.nodes if node.bl_idname == "GeometryNodeObjectInfo")
    index = next(node for node in group.nodes if node.bl_idname == "GeometryNodeInputIndex")
    valid = next(node for node in group.nodes if node.bl_idname == "FunctionNodeCompare")
    output = next(node for node in group.nodes if node.bl_idname == "NodeGroupOutput")
    upstream = output.inputs["Geometry"].links[0].from_socket
    table = lookup.inputs["Object"].default_value.data
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    rig = work.objects["Alexander II | Audience rig"]
    window = bpy.context.window
    scene, frame, level, pose = window.scene, work.frame_current, sculpt.levels, rig.data.pose_position
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        points = skin_surface(body)
        if len(points) != len(table.vertices):
            raise ValueError("Concha sculpt requires the registered L2 portrait skin")
        offsets = concha_offsets(points, work)
        inverse = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])
        field = table.attributes.new(NAME, "FLOAT_VECTOR", "POINT")
        field.data.foreach_set("vector", (offsets @ inverse.T).astype("f").ravel())
        table.update()

        attribute = group.nodes.new("GeometryNodeInputNamedAttribute")
        attribute.data_type = "FLOAT_VECTOR"
        attribute.inputs["Name"].default_value = field.name
        sample = group.nodes.new("GeometryNodeSampleIndex")
        sample.data_type = "FLOAT_VECTOR"
        sample.domain = "POINT"
        sculpt_node = group.nodes.new("GeometryNodeSetPosition")
        sculpt_node.label = NAME
        link = group.links.new
        link(lookup.outputs["Geometry"], sample.inputs["Geometry"])
        link(index.outputs[0], sample.inputs["Index"])
        link(attribute.outputs["Attribute"], sample.inputs["Value"])
        link(upstream, sculpt_node.inputs["Geometry"])
        link(valid.outputs[0], sculpt_node.inputs["Selection"])
        link(sample.outputs["Value"], sculpt_node.inputs["Offset"])
        link(sculpt_node.outputs["Geometry"], output.inputs["Geometry"])
        group[NAME] = True
    finally:
        rig.data.pose_position = pose
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()
