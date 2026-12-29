"""Attach beveled brow fibers to the evaluated portrait skin."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import bind_roots, skin_surface, strand_roots
from portrait_motion_review import positions


COARSE = 'Portrait | Coarse follicle attachment'
DETAILED = 'Portrait | Surface follicle attachment'


def surface(body, sculpt, level):
    sculpt.levels = level
    bpy.context.view_layer.update()
    vertices, faces = skin_surface(body, triangles=True)
    mask = (vertices[:, 0] > .035) & (vertices[:, 2] > .90) & (vertices[:, 2] < .975)
    faces = faces[mask[faces].all(axis=1)]
    return vertices, faces, BVHTree.FromPolygons(vertices, faces, all_triangles=True)


def make_table(brow, roots, starts, lengths, detailed, levels):
    inverse = np.linalg.inv(np.asarray(brow.matrix_world)[:3, :3]).T
    fields = {name: [] for name in ('triangle', 'weights', 'residual', 'ring')}
    for vertices, faces, tree in levels:
        target = []
        for root in roots:
            support = detailed.find_nearest(Vector(root))[0]
            coarse_support = tree.find_nearest(support)[0]
            target.append(root + np.asarray(coarse_support - support))
        target = np.asarray(target)
        indices, weights = bind_roots(target, tree, faces, vertices)
        anchor = np.einsum('ij,ijk->ik', weights, vertices[indices])
        values = (indices, weights, (target - anchor) @ inverse,
                  np.stack((4 * starts, 4 * starts + 2, 4 * starts), axis=1))
        for name, value in zip(fields, values):
            fields[name].append(np.repeat(value, lengths, axis=0))
    label = ' | Coarse anchors' if len(levels) > 1 else ' | Surface anchors'
    table = bpy.data.meshes.new(brow.name + label)
    table.vertices.add(int(len(levels) * lengths.sum()))
    for name, arrays in fields.items():
        attr = table.attributes.new(name, 'FLOAT_VECTOR', 'POINT')
        attr.data.foreach_set('vector', np.concatenate(arrays).astype('f').ravel())
    table.update()
    return bpy.data.objects.new(table.name, table)


def attachment(brow, body, table, count, level_zero_vertices=None, *, name=COARSE):
    label = 'Coarse attachment' if name == COARSE else 'Surface attachment'
    group = bpy.data.node_groups.new(brow.name + ' | ' + label, 'GeometryNodeTree')
    for direction in ('INPUT', 'OUTPUT'):
        group.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')
    node = group.nodes.new
    link = group.links.new
    source = node('NodeGroupInput').outputs[0]
    position = node('GeometryNodeInputPosition').outputs[0]

    def geometry(obj, relative=False):
        info = node('GeometryNodeObjectInfo')
        info.inputs['Object'].default_value = obj
        if relative:
            info.transform_space = 'RELATIVE'
        return info.outputs['Geometry']

    def math(operation, first, second):
        operation_node = node('ShaderNodeMath')
        operation_node.operation = operation
        link(first, operation_node.inputs[0])
        if isinstance(second, (int, float)):
            operation_node.inputs[1].default_value = second
        else:
            link(second, operation_node.inputs[1])
        return operation_node.outputs[0]

    def sample(mesh, field, index):
        sampler = node('GeometryNodeSampleIndex')
        sampler.data_type = 'FLOAT_VECTOR'
        sampler.domain = 'POINT'
        link(mesh, sampler.inputs['Geometry'])
        link(field, sampler.inputs['Value'])
        link(index, sampler.inputs['Index'])
        return sampler.outputs['Value']

    def vector(operation, first, second):
        operation_node = node('ShaderNodeVectorMath')
        operation_node.operation = operation
        link(first, operation_node.inputs[0])
        link(second, operation_node.inputs['Scale'] if operation == 'SCALE' else operation_node.inputs[1])
        return operation_node.outputs['Vector']

    skin = geometry(body, relative=True)
    lookup = geometry(table)
    ring_vertex = node('GeometryNodeInputIndex').outputs[0]
    station = math('DIVIDE', ring_vertex, 4)
    floor = node('ShaderNodeMath')
    floor.operation = 'FLOOR'
    link(station, floor.inputs[0])
    entry = floor.outputs[0]
    if level_zero_vertices is not None:
        size = node('GeometryNodeAttributeDomainSize')
        link(skin, size.inputs['Geometry'])
        # Bank zero holds L1. Bank one holds L0, identified by its evaluated topology.
        zero = math('LESS_THAN', size.outputs['Point Count'], level_zero_vertices + 1)
        entry = math('ADD', entry, math('MULTIPLY', zero, count))

    def attribute(name):
        attr = node('GeometryNodeInputNamedAttribute')
        attr.data_type = 'FLOAT_VECTOR'
        attr.inputs['Name'].default_value = name
        return sample(lookup, attr.outputs['Attribute'], entry)

    def components(name):
        split = node('ShaderNodeSeparateXYZ')
        link(attribute(name), split.inputs[0])
        return split.outputs

    triangle = components('triangle')
    weights = components('weights')
    target = attribute('residual')
    for corner in range(3):
        vertex = sample(skin, position, triangle[corner])
        target = vector('ADD', target, vector('SCALE', vertex, weights[corner]))
    ring = components('ring')
    opposite = [sample(source, position, ring[index]) for index in (0, 1)]
    half = node('ShaderNodeValue')
    half.outputs[0].default_value = .5
    center = vector('SCALE', vector('ADD', *opposite), half.outputs[0])
    move = node('GeometryNodeSetPosition')
    link(source, move.inputs['Geometry'])
    link(vector('SUBTRACT', target, center), move.inputs['Offset'])
    link(move.outputs['Geometry'], node('NodeGroupOutput').inputs[0])
    modifier = brow.modifiers.new(name, 'NODES')
    modifier.node_group = group
    return modifier


def apply(work):
    brows = [work.objects[f'Brows | {side} | Arch fibers'] for side in ('L', 'R')]
    pending = [brow for brow in brows if COARSE not in brow.modifiers]
    if not pending:
        return
    previous_scene = bpy.context.window.scene
    bpy.context.window.scene = work
    frame = work.frame_current
    work.frame_set(1)
    body = work.objects['Alexander II | Body']
    sculpt = body.modifiers['Portrait | Sculpt surface']
    level = sculpt.levels
    try:
        detailed = surface(body, sculpt, 2)[2]
        coarse = [surface(body, sculpt, value) for value in (1, 0)]
        graph = bpy.context.evaluated_depsgraph_get()
        for brow in pending:
            points, starts, ends = positions(brow, graph)
            if brow.data.bevel_resolution != 0 or any(s.type != 'POLY' for s in brow.data.splines):
                raise ValueError(f'Unsupported bevel topology on {brow.name}')
            table = make_table(brow, points[starts], starts, ends - starts + 1, detailed, coarse)
            modifier = attachment(brow, body, table, len(points), len(coarse[1][0]))
            for output, source in [('show_viewport', 'levels'), ('show_render', 'render_levels')]:
                driver = modifier.driver_add(output).driver
                variable = driver.variables.new()
                variable.name = 'level'
                variable.targets[0].id = body
                variable.targets[0].data_path = sculpt.path_from_id(source)
                driver.expression = 'level < 2'
    finally:
        sculpt.levels = level
        work.frame_set(frame)
        bpy.context.view_layer.update()
        bpy.context.window.scene = previous_scene


def bind_detailed(work):
    """Follow the final lid surface while retaining each animated shaft shape."""
    brows = [work.objects[f'Brows | {side} | Arch fibers'] for side in 'LR']
    pending = [brow for brow in brows if DETAILED not in brow.modifiers]
    if not pending:
        return
    body = work.objects['Alexander II | Body']
    sculpt = body.modifiers['Portrait | Sculpt surface']
    rig = work.objects['Alexander II | Audience rig']
    detail = sculpt.render_levels
    window = bpy.context.window
    previous_scene, frame = window.scene, work.frame_current
    level, pose = sculpt.levels, rig.data.pose_position
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = 'REST'
        bank = surface(body, sculpt, detail)
        graph = bpy.context.evaluated_depsgraph_get()
        for brow in pending:
            if brow.data.bevel_resolution or any(s.type != 'POLY' for s in brow.data.splines):
                raise ValueError(f'Unsupported bevel topology on {brow.name}')
            points, starts, ends = positions(brow, graph)
            table = make_table(brow, points[starts], starts, ends - starts + 1, bank[2], [bank])
            modifier = attachment(brow, body, table, len(points), name=DETAILED)
            for output, source in (('show_viewport', 'levels'), ('show_render', 'render_levels')):
                driver = modifier.driver_add(output).driver
                control = driver.variables.new()
                control.name = 'level'
                control.targets[0].id = body
                control.targets[0].data_path = sculpt.path_from_id(source)
                driver.expression = f'level == {detail}'
    finally:
        sculpt.levels = level
        rig.data.pose_position = pose
        work.frame_set(frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()


def checked_roots(obj):
    """Read the actual bevel centers when a surface modifier poses the fibers."""
    if DETAILED not in obj.modifiers:
        return strand_roots(obj, evaluated=True)
    # Legacy Curve.to_curve() omits the modifier's translation of the bevel mesh.
    lengths = np.array([len(strand.points) for strand in obj.data.splines])
    starts = 4 * (np.cumsum(lengths) - lengths)
    mesh = skin_surface(obj)
    if len(mesh) != 4 * lengths.sum():
        raise ValueError(f'Unexpected bevel topology on {obj.name}')
    return .5 * (mesh[starts] + mesh[starts + 2])
