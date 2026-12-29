"""Fit the centre-face relief to the portrait turnaround at sculpt density."""

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from facial_pose import bind_roots, root_motion, skin_surface, smoothstep, strand_roots
from portrait_groom_registration import write_offset
from portrait_skin import coordinates


NAME = "Alexander II | Midface contours"


def displacement(points):
    x, y, z = points.T
    u, row = coordinates(points)

    def bell(value, centre, width):
        return np.exp(-.5 * ((value - centre) / width)**2)

    # Preserve the root of the orbit while strengthening the continuous
    # convex sweep of the bony bridge into the forward lobe of the tip.
    spine = smoothstep(260, 278, row) * (1 - smoothstep(319, 341, row))
    spine *= (1 - smoothstep(16, 29, u)) * smoothstep(.090, .101, x)
    bridge = bell(row, 310, 13)
    tip = bell(row, 332, 12) * (1 - smoothstep(12, 30, u))
    tip *= smoothstep(.102, .108, x) * (1 - smoothstep(345, 354, row))
    delta = np.zeros_like(points)
    delta[:, 0] = .00093 * bridge * spine + .00020 * tip
    delta[:, 2] = .00160 * tip
    turn = (bell(row, 340, 4.5) * (1 - smoothstep(10, 23, u))
            * smoothstep(.100, .107, x))
    delta[:, 0] -= .00150 * turn

    # The lateral ala rolls out over the aperture. Keep the internal bowl
    # and the crease into the cheek out of the high points of the bank.
    ala = bell(u, 32, 6) * bell(row, 334, 6)
    ala *= smoothstep(.097, .104, x) * (1 - smoothstep(36, 43, u))
    rim = bell(u, 21, 5) * bell(row, 341, 5)
    rim *= smoothstep(.100, .106, x) * smoothstep(12, 17, u)
    delta[:, 0] -= .00016 * ala
    delta[:, 1] += np.sign(y) * (.00040 * ala - .00018 * rim)
    delta[:, 2] -= .00042 * rim

    philtrum = (smoothstep(351, 360, row) * (1 - smoothstep(370, 383, row))
                * smoothstep(.096, .099, x) * (1 - smoothstep(9, 15, u)))
    delta[:, 0] += philtrum * (.00024 * bell(u, 8, 2.4) - .00020 * bell(u, 0, 3.6))

    # Work on the outer vermilion. The enclosed cavity and the wet contact
    # band stay outside the fit, including the recessed commissures.
    seam = .87904 + .00048 * np.exp(-((abs(y) - .006) / .005)**2)
    seam -= .00175 * (abs(y) / .018)**2
    contact = smoothstep(.00125, .00280, abs(z - seam))
    lip_front = (smoothstep(.096, .099, x) * (1 - smoothstep(24, 34, u))
                 * smoothstep(377, 383, row) * (1 - smoothstep(410, 416, row))
                 * contact)
    upper = bell(row, 389, 3.9) * (
        .00083 * bell(u, 0, 5) - .00018 * bell(u, 11, 5))
    lower = bell(row, 406, 3.3) * (
        .00068 * bell(u, 0, 15) + .00029 * bell(u, 20, 6))
    delta[:, 0] += lip_front * (upper + lower)

    # The labiomental break is a gradual change of tangent. Round the pad
    # into the soft lower chin while preserving its profile apex.
    chin = smoothstep(.083, .097, x) * (1 - smoothstep(30, 54, u))
    delta[:, 0] += chin * (-.00052 * bell(row, 421, 4.9)
                          + .00038 * bell(row, 439, 8) * bell(u, 20, 15))
    underside = (smoothstep(.077, .095, x) * smoothstep(12, 26, u)
                 * (1 - smoothstep(38, 56, u)) * smoothstep(451, 465, row)
                 * (1 - smoothstep(477, 488, row)))
    delta[:, 2] -= .00070 * underside
    return delta


def attach_field(work, name, displace):
    """Append rest offsets before articulation and reseat affected whisker roots."""
    body = work.objects["Alexander II | Body"]
    surface = body.modifiers["Portrait | Sculpt surface"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    nodes = group.nodes
    if any(node.label == name for node in nodes):
        return

    lookup = next(node for node in nodes if node.bl_idname == "GeometryNodeObjectInfo")
    index = next(node for node in nodes if node.bl_idname == "GeometryNodeInputIndex")
    valid = next(node for node in nodes if node.bl_idname == "FunctionNodeCompare")
    output = next(node for node in nodes if node.bl_idname == "NodeGroupOutput")
    upstream = output.inputs["Geometry"].links[0].from_socket
    table = lookup.inputs["Object"].default_value.data
    window = bpy.context.window
    previous_scene, frame, level = window.scene, work.frame_current, surface.levels
    armatures = [modifier for modifier in body.modifiers
                 if modifier.type == "ARMATURE" and modifier.show_viewport]
    try:
        window.scene = work
        work.frame_set(1)
        surface.levels = surface.render_levels
        for modifier in armatures:
            modifier.show_viewport = False
        bpy.context.view_layer.update()
        rest, faces = skin_surface(body, triangles=True)
        if len(rest) != len(table.vertices):
            raise ValueError("Midface contours require the registered L2 portrait sculpt")
        delta = displace(rest)

        field = table.attributes.new(name, "FLOAT_VECTOR", "POINT")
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
        sculpt.label = name
        link(upstream, sculpt.inputs["Geometry"])
        link(valid.outputs[0], sculpt.inputs["Selection"])
        link(sample.outputs["Value"], sculpt.inputs["Offset"])
        link(sculpt.outputs["Geometry"], output.inputs["Geometry"])

        bpy.context.view_layer.update()
        movement = skin_surface(body) - rest
        tree = BVHTree.FromPolygons(rest, faces, all_triangles=True)
        for curve in work.collection.children["Whiskers"].all_objects:
            if curve.type != "CURVE":
                continue
            roots = strand_roots(curve, evaluated=True)
            binding = bind_roots(roots, tree, faces, rest)
            travel = root_motion(binding, movement)
            if np.max(np.abs(travel)) >= 2e-7:
                lengths = [len(spline.points) for spline in curve.data.splines]
                write_offset(curve, np.repeat(travel, lengths, axis=0))
    finally:
        for modifier in armatures:
            modifier.show_viewport = True
        surface.levels = level
        work.frame_set(frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()


def apply(work):
    attach_field(work, NAME, displacement)
