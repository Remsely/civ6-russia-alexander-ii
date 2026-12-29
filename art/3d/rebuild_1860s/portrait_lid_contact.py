"""Seat the existing upper and lower lid margins on the evaluated sculpt."""
import bpy
import numpy as np


from face_sculpt import positions, contact_vertices
from portrait_lid_surface import construct_plate, lid_coordinates


def attach_offsets(body, delta):
    """An object-space point lookup retains the fine sculpt after subdivision."""
    mesh = bpy.data.meshes.new('Eyelids | L2 contact offsets')
    mesh.vertices.add(len(delta))
    mesh.vertices.foreach_set('co', np.asarray(delta, 'f').ravel())
    mesh.update()
    table = bpy.data.objects.new('Eyelids | L2 contact offsets', mesh)
    table['purpose'] = 'Object-space residuals indexed by the two-level portrait sculpt. No render geometry.'
    group = bpy.data.node_groups.new('Eyelids | Seat inner margins', 'GeometryNodeTree')
    group.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    group.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    n = group.nodes
    link = group.links.new
    src = n.new('NodeGroupInput')
    out = n.new('NodeGroupOutput')
    geo = n.new('GeometryNodeObjectInfo')
    geo.transform_space = 'ORIGINAL'
    geo.inputs['Object'].default_value = table
    pos = n.new('GeometryNodeInputPosition')
    idx = n.new('GeometryNodeInputIndex')
    sample = n.new('GeometryNodeSampleIndex')
    sample.data_type = 'FLOAT_VECTOR'
    sample.domain = 'POINT'
    link(geo.outputs['Geometry'], sample.inputs['Geometry'])
    link(pos.outputs[0], sample.inputs['Value'])
    link(idx.outputs[0], sample.inputs['Index'])
    xyz = n.new('ShaderNodeSeparateXYZ')
    link(pos.outputs[0], xyz.inputs[0])
    eye = n.new('ShaderNodeMath')
    eye.operation = 'GREATER_THAN'
    link(xyz.outputs['Y'], eye.inputs[0])
    eye.inputs[1].default_value = 0
    which = n.new('GeometryNodeSwitch')
    which.input_type = 'FLOAT'
    link(eye.outputs[0], which.inputs['Switch'])
    for side, socket in [('L', 'True'), ('R', 'False')]:
        node = n.new('ShaderNodeValue')
        node.label = 'Blink.'+side
        drv = node.outputs[0].driver_add('default_value').driver
        drv.type = 'AVERAGE'
        var = drv.variables.new()
        var.name = 'blink'
        var.targets[0].id_type = 'KEY'
        var.targets[0].id = body.data.shape_keys
        var.targets[0].data_path = f'key_blocks["Blink.{side}"].value'
        link(node.outputs[0], which.inputs[socket])
    phase = n.new('ShaderNodeMath')
    phase.operation = 'POWER'
    phase.inputs[1].default_value = 4
    link(which.outputs[0], phase.inputs[0])
    factor = n.new('ShaderNodeVectorMath')
    factor.operation = 'SCALE'
    link(sample.outputs['Value'], factor.inputs[0])
    link(phase.outputs[0], factor.inputs['Scale'])
    size = n.new('GeometryNodeAttributeDomainSize')
    size.component = 'MESH'
    link(src.outputs['Geometry'], size.inputs['Geometry'])
    valid = n.new('FunctionNodeCompare')
    valid.data_type = 'INT'
    valid.operation = 'EQUAL'
    aa = next(i for i in valid.inputs if i.name == 'A' and i.enabled)
    bb = next(i for i in valid.inputs if i.name == 'B' and i.enabled)
    bb.default_value = len(delta)
    link(size.outputs['Point Count'], aa)
    move = n.new('GeometryNodeSetPosition')
    link(src.outputs['Geometry'], move.inputs['Geometry'])
    link(valid.outputs[0], move.inputs['Selection'])
    link(factor.outputs[0], move.inputs['Offset'])
    link(move.outputs[0], out.inputs['Geometry'])
    mod = body.modifiers.new('Blink | Inner margin contact (L2)', 'NODES')
    mod.node_group = group


def bake_contact(body):
    """Bring the opposing wet margins to a continuous line at sculpt density."""
    graph = bpy.context.evaluated_depsgraph_get()
    keys = body.data.shape_keys.key_blocks
    graph.update()
    neutral = positions(body.evaluated_get(graph).data)
    for side in "LR":
        keys["Blink." + side].value = 1
    graph.update()
    probe = bpy.data.meshes.new_from_object(body.evaluated_get(graph))
    closed = positions(probe)
    safe = closed.astype(float)
    extended = safe.copy()
    edges = np.empty(2 * len(probe.edges), dtype=np.int32)
    probe.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    for side, sign in (("L", 1), ("R", -1)):
        centre = np.array(bpy.data.objects["Eye." + side].location)
        coordinates = lid_coordinates(neutral, edges, centre, sign)
        safe += construct_plate(neutral, closed, centre, sign, coordinates, False) - closed
        extended += construct_plate(neutral, closed, centre, sign, coordinates, True) - closed
    gain = np.ones(len(closed))
    for _ in range(8):
        delta = (safe - closed + (extended - safe) * gain[:, None]).astype('f')
        probe.vertices.foreach_set("co", (closed + delta).ravel())
        probe.update()
        probe.calc_loop_triangles()
        triangles = np.empty(3 * len(probe.loop_triangles), dtype=np.int32)
        probe.loop_triangles.foreach_get("vertices", triangles)
        triangles = triangles.reshape(-1, 3)
        triangles = triangles[(closed[triangles, 2].min(1) < .945) &
                              (closed[triangles, 2].max(1) > .906) &
                              (closed[triangles, 0].max(1) > .056)]
        contacts = contact_vertices(closed + delta, triangles)
        if not len(contacts):
            break
        affected = np.zeros(len(closed), dtype=bool)
        affected[contacts] = True
        for weight in (0, .12, .48, .80, .97):
            gain[affected] = np.minimum(gain[affected], weight)
            affected[edges[affected[edges].any(1)].ravel()] = True
    else:
        raise RuntimeError("Unable to seat the outer canthus without collisions")
    for side in "LR":
        keys["Blink." + side].value = 0
    graph.update()
    bpy.data.meshes.remove(probe)
    attach_offsets(body, delta)
