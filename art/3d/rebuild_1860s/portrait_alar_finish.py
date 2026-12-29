"""Refine the alar lobules and nostril rims on the two-level portrait surface."""

import bpy
import numpy as np

from face_sculpt import positions
from facial_pose import smoothstep
from portrait_skin import coordinates


SCULPT = "Alexander II | Alar cartilage"


def displacement(points):
    """Shape the existing skin and preserve the cavity walls and philtrum."""
    u, row = coordinates(points)
    x, y, _ = points.T

    def oval(center, height, width, span):
        return np.exp(-.5 * (((u - center) / width)**2 + ((row - height) / span)**2))

    # The alar lobule turns forward at its centre and back around its shoulder.
    # Express the depth gates in model space to leave the cheek and bowl behind it.
    dome = oval(27, 338, 6.0, 6.0) * smoothstep(.094, .101, x)
    shoulder = oval(34, 332, 3.7, 7) * smoothstep(.095, .100, x)
    # The bank over the aperture projects further forward than its interior.
    # Close the aperture slightly, keeping its lateral and medial ends soft.
    arch = (oval(17, 340, 8, 4.7) * smoothstep(.098, .108, x) *
            smoothstep(4, 10, u))
    lower_rim = oval(16, 351, 7, 2.7) * smoothstep(.094, .099, x)
    # In profile the cartilage peaks ahead of its oblique attachment to the cheek.
    side_lobule = oval(33, 338, 7, 6) * np.exp(-.5*((x-.1002)/.0029)**2)
    attachment_x = .0965 - .00009*(row-335)
    attachment = oval(38, 337, 7, 8) * np.exp(-.5*((x-attachment_x)/.0015)**2)
    delta = np.zeros_like(points)
    delta[:, 0] = .00095*dome - .00050*shoulder + .00070*lower_rim
    delta[:, 1] = np.sign(y) * (.00025*dome + .00120*side_lobule - .00067*attachment)
    delta[:, 2] = -.00049*arch - .00020*dome + .00024*lower_rim
    extent = (smoothstep(318, 327, row) * (1-smoothstep(346, 352, row)) *
              (1-smoothstep(35, 43, u)))
    return delta * extent[:, None]


def apply(scene):
    """Add the fine nose relief before armature evaluation at sculpt density."""
    body = scene.objects["Alexander II | Body"]
    surface = body.modifiers["Portrait | Sculpt surface"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    nodes = group.nodes
    if any(node.label == SCULPT for node in nodes):
        return

    lookup = next(node for node in nodes if node.bl_idname == "GeometryNodeObjectInfo")
    index = next(node for node in nodes if node.bl_idname == "GeometryNodeInputIndex")
    valid = next(node for node in nodes if node.bl_idname == "FunctionNodeCompare")
    output = next(node for node in nodes if node.bl_idname == "NodeGroupOutput")
    table = lookup.inputs["Object"].default_value.data
    window = bpy.context.window
    original_scene, frame, level = window.scene, scene.frame_current, surface.levels
    armatures = [item for item in body.modifiers if item.type == "ARMATURE" and item.show_viewport]
    try:
        window.scene = scene
        scene.frame_set(1)
        surface.levels = surface.render_levels
        for item in armatures:
            item.show_viewport = False
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        points = positions(body.evaluated_get(graph).data)
        if len(points) != len(table.vertices):
            raise ValueError("Alar cartilage requires the registered L2 portrait sculpt")
        delta = displacement(points)
    finally:
        for item in armatures:
            item.show_viewport = True
        surface.levels = level
        scene.frame_set(frame)
        window.scene = original_scene
        bpy.context.view_layer.update()

    field = table.attributes.new(SCULPT, "FLOAT_VECTOR", "POINT")
    field.data.foreach_set("vector", delta.astype("f").ravel())
    table.update()

    attr = nodes.new("GeometryNodeInputNamedAttribute")
    attr.data_type = "FLOAT_VECTOR"
    attr.inputs["Name"].default_value = field.name
    sample = nodes.new("GeometryNodeSampleIndex")
    sample.data_type = "FLOAT_VECTOR"
    sample.domain = "POINT"
    link = group.links.new
    link(lookup.outputs["Geometry"], sample.inputs["Geometry"])
    link(index.outputs[0], sample.inputs["Index"])
    link(attr.outputs["Attribute"], sample.inputs["Value"])
    sculpt = nodes.new("GeometryNodeSetPosition")
    sculpt.label = SCULPT
    link(output.inputs["Geometry"].links[0].from_socket, sculpt.inputs["Geometry"])
    link(valid.outputs[0], sculpt.inputs["Selection"])
    link(sample.outputs["Value"], sculpt.inputs["Offset"])
    link(sculpt.outputs["Geometry"], output.inputs["Geometry"])
