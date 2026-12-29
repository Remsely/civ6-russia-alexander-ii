"""Comb and feather the existing brow fibers on their final skin attachments."""

from contextlib import contextmanager
import json
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import SMILE, STERN, bind_roots, coordinates, skin_surface, triangle_frames
from portrait_brow_groom_fit import attach_motion, rank_roots, surface_depth
from portrait_brow_likeness import coarse_lookup, reseat_coarse_roots
from portrait_brow_lod_attachment import COARSE, DETAILED, checked_roots, make_table, surface
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_motion_review import positions
from portrait_oblique_orbit import quintic
from scalp_groom import surface_mat


MARKER_PREFIX = "1860s | Portrait brow character "
MARKER = MARKER_PREFIX + "v5"
LOD1_SEAT_MARKER = "1860s | Portrait brow L1 root seats v1"
PIGMENTS = ((.089,.055,.036),(.127,.081,.052),(.160,.106,.066),(.193,.135,.089),
            (.224,.160,.109),(.252,.186,.134),(.286,.218,.164))


def reference_banks():
    trace = Path(__file__).with_name('portrait_orbit_traces.json')
    banks = json.loads(trace.read_text(encoding='utf8'))['head-front']['brow']
    result = {}
    for label,sign,pair in (('R',-1,banks[:2]),('L',1,banks[2:])):
        profiles = []
        for points in pair:
            xy = np.array(points,dtype=float)
            xy[:,0] = (xy[:,0]-255.5)*sign
            profiles.append(xy[np.argsort(xy[:,0])])
        result[label] = profiles
    return result


def outline(profiles, u):
    return [(.25*(np.interp(u-1,rows[:,0],rows[:,1]) + np.interp(u+1,rows[:,0],rows[:,1]))
             + .50*np.interp(u,rows[:,0],rows[:,1])) for rows in profiles]


def distinct_stations(brow, original, goal, starts, owners):
    """Keep the old pose blends from collapsing bevel stations after combing."""
    segment = np.flatnonzero(owners[:-1] == owners[1:])
    shaft = owners[segment]
    offset = goal - original
    original_spans = original[segment+1]-original[segment]
    correction = offset[segment+1]-offset[segment]
    matrix = np.asarray(brow.matrix_world)[:3,:3].T
    keys = brow.data.shape_keys

    def spans(key):
        points = coordinates(key)
        return (points[segment+1]-points[segment]) @ matrix

    rest = spans(keys.reference_key)
    poses = np.stack([rest] + [spans(key) for key in keys.key_blocks if key.name.startswith('Arch | ')])
    additive = [spans(key)-rest for key in keys.key_blocks
                if key != keys.reference_key and not key.name.startswith('Arch | ')]
    minimum = np.minimum(.000029, .72*np.linalg.norm(original_spans,axis=1))
    gain = np.ones(len(starts))
    for fallback in (.64,.32,0.):
        change = correction*gain[shaft,None]
        direction = original_spans+change
        direction /= np.maximum(np.linalg.norm(direction,axis=1)[:,None],1e-10)
        clearance = np.einsum('kij,ij->ki',poses,direction).min(0) + np.einsum('ij,ij->i',change,direction)
        for extra in additive:
            clearance += np.minimum(0.,np.einsum('ij,ij->i',extra,direction))
        gain[shaft[clearance<minimum]] = fallback
    return original + offset*gain[owners,None]


def detailed_table(brow):
    group = brow.modifiers[DETAILED].node_group
    lookups = (node.inputs['Object'].default_value.data for node in group.nodes
               if node.bl_idname == 'GeometryNodeObjectInfo')
    return next(mesh for mesh in lookups if mesh.attributes.get('triangle'))


def root_seats(table, starts, owners, skin_points, faces, tree, inverse):
    attrs = {}
    for label in ('triangle','weights'):
        value = np.empty((len(table.vertices),3),dtype='f')
        table.attributes[label].data.foreach_get('vector',value.ravel())
        attrs[label] = value[starts]
    support = skin_points[attrs['triangle'].astype(int)]
    previous = np.einsum('ij,ijk->ik',attrs['weights'],support)
    triangles, weights = bind_roots(previous,tree,faces,skin_points)
    contact = np.einsum('ij,ijk->ik',weights,skin_points[triangles])
    roots = contact - .000071*triangle_frames(skin_points,triangles)[:,2]
    # Bind from the seated center itself so its closest rest triangle is also
    # the material support used by the independent animation review.
    triangles, weights = bind_roots(roots,tree,faces,skin_points)
    contact = np.einsum('ij,ijk->ik',weights,skin_points[triangles])
    data = {'triangle': triangles, 'weights': weights, 'residual': (roots-contact)@inverse}
    for name,value in data.items():
        table.attributes[name].data.foreach_set('vector',value[owners].astype('f').ravel())
    table.update()
    return roots


def comb(brow, side, profiles, skin, skin_points, faces, tree, graph, materials):
    raw, starts, ends = positions(brow, graph)
    lengths = ends - starts + 1
    owners = np.repeat(np.arange(len(starts)), lengths)
    bevel = skin_surface(brow)
    if len(bevel) != 4*len(raw):
        raise ValueError(f'Unexpected bevel station count on {brow.name}')
    actual = .5*(bevel[::4]+bevel[2::4])
    inverse = np.linalg.inv(np.asarray(brow.matrix_world)[:3,:3]).T
    roots = root_seats(detailed_table(brow),starts,owners,skin_points,faces,tree,inverse)
    old = actual + (roots-actual[starts])[owners]
    t = (np.arange(len(old))-starts[owners])/(lengths[owners]-1)
    sign = 1 if side == 'L' else -1
    u = sign*old[:,1]/PIXEL
    row = 361.5 - (old[:,2]-FRONT_Z)/PIXEL
    root_u,root_row = u[starts],row[starts]
    rank = rank_roots(root_u,root_row)
    head = 1 - quintic(27,48,root_u)
    tail = quintic(77,102,root_u)
    rng = np.random.default_rng(47921 if side == 'R' else 47929)
    choice = rng.random((6,len(starts)))

    # Let the hair heads turn outward into the arch, staying rooted. Keep
    # shorter, sparse upright strands in the medial fringe.
    reach = (5.2 + 8.8*choice[0])*(1 - .35*head - .29*tail)
    reach = reach*(1 - .50*head*choice[1])
    outer = profiles[0][-1,0]
    reach = np.clip(reach, 0, np.maximum(outer + .7 - root_u, 0))
    family = (choice[3]>.56).astype(float)
    target_u = root_u[owners] + reach[owners]*t**(.77 + .46*family[owners])
    blend = (.36 + .53*head[owners])*quintic(.04,.69,t)
    u += (target_u-u)*blend

    top,bottom = outline(profiles,u)
    center = top + (bottom-top)*(.49 + .54*(rank[owners]-.5) + .20*(choice[2,owners]-.5))
    target_row = root_row[owners] + .88*t*(center-root_row[owners])
    target_row -= 1.15*t*head[owners]*quintic(.35,.8,rank[owners])
    target_row -= (1.3 + .8*family[owners])*(rank[owners]-.42)*t
    target_row += 2.4*(choice[4,owners]-.5)*t*np.sin(np.pi*t*.85)
    row += (target_row-row)*blend
    crest = np.exp(-.5*((u-(73 if side == 'R' else 67))/12.8)**2)
    row -= (2.05 if side == 'R' else 2.48)*crest*t*(1-.59*rank[owners])
    # Guide stray tips back to the soft perimeter without pulling a root
    # out of its material triangle. Thin any overhanging start of a shaft.
    edge = np.maximum(top+.75-row,0) + np.minimum(bottom-.75-row,0)
    row += edge*quintic(.06,.65,t)*(.47 + .42*head[owners])
    new = old.copy()
    new[:,1] = sign*u*PIXEL
    new[:,2] = FRONT_Z + (361.5-row)*PIXEL
    new_depth = surface_depth(skin,new)
    # Curve coordinates precede the dynamic GN attachment. Fit to the
    # actual evaluated surface rather than inheriting the pre-sculpt loft.
    loft = (.000087+.000079*choice[3,owners])*(1-.30*tail[owners])
    clearance = loft*np.sin(.89*np.pi*t)**1.10 - .000082*(1-t)**5 + .000009*t
    new[:,0] = new_depth + clearance
    new[starts] = roots
    new = distinct_stations(brow,old,new,starts,owners)
    u = sign*new[:,1]/PIXEL
    row = 361.5 - (new[:,2]-FRONT_Z)/PIXEL
    top,bottom = outline(profiles,u)

    # Preserve material variety without a packed dark lower bank. The
    # visible fringe is tapered by the measured hair outline on the plate.
    span = quintic(top-1.8,top+2.20,row)*(1-quintic(bottom-1.20,bottom+2.0,row))
    inner,upper = min(p[0,0] for p in profiles),max(p[-1,0] for p in profiles)
    span *= quintic(inner-1.5,inner+9.5,u)*(1-quintic(upper-9,upper+3,u))
    body = np.exp(-.5*((root_u-(50 if side == 'R' else 53))/13.)**2)
    diameter = (.47+.57*choice[1,owners]+.14*body[owners])*(1-.38*head[owners])*(.055+.945*span)
    brow.data.materials.clear()
    for material in materials:
        brow.data.materials.append(material)
    slots = .10 + .76*choice[5] + .28*head + .20*tail + .14*abs(2*rank-1) - .08*body
    for i, strand in enumerate(brow.data.splines):
        for j,point in zip(range(starts[i],ends[i]+1),strand.points):
            point.radius *= float(diameter[j])
        strand.material_index = min(int(slots[i]*len(materials)),len(materials)-1)
    return new


def update_coarse(brow, points, fine, levels):
    """Retarget the coarse follicle and shaft stations to the new skin."""
    current = coarse_lookup(brow)
    temporary = make_table(brow,points,np.arange(len(points)),np.ones(len(points),dtype=int),fine,levels)
    try:
        for name in ('triangle','weights','residual'):
            existing = current.attributes[name].data
            revised = np.empty(2*len(points)*3,dtype='f')
            temporary.data.attributes[name].data.foreach_get('vector',revised.ravel())
            existing.foreach_set('vector',revised)
        current.update()
    finally:
        data = temporary.data
        bpy.data.objects.remove(temporary)
        bpy.data.meshes.remove(data)


def arrange_shaft_nodes(group, existing, output):
    added = [node for node in group.nodes if node.name not in existing]
    frame = group.nodes.new('NodeFrame')
    frame.label = 'Shaft clearance on posed skin'
    frame.location = (max(node.location.x+node.width for node in group.nodes if node.name in existing)+280,0)
    depths, rows = {name:-1 for name in existing}, {}

    def depth(node):
        if node.name not in depths:
            inputs = (depth(edge.from_node) for socket in node.inputs for edge in socket.links)
            depths[node.name] = 1 + max(inputs,default=-1)
        return depths[node.name]

    for node in added:
        column = depth(node)
        row = rows.setdefault(column,0)
        node.parent = frame
        node.location = (column*226,-row*260)
        rows[column] = row+1
    output.location = (frame.location.x + (max(rows)+1)*226 + 220,0)


def follow_shaft_surface(brow, body, rest, skin):
    """Prevent a moving crease from swallowing shafts after their roots move."""
    lengths = np.array([len(strand.points) for strand in brow.data.splines])
    starts = np.cumsum(lengths) - lengths
    steps = np.arange(len(rest)) - np.repeat(starts,lengths)
    minimum = np.minimum(.000049,rest[:,0]-surface_depth(skin,rest)-.000009)
    for modifier_name, table, banks in ((DETAILED,detailed_table(brow),1),
                                        (COARSE,coarse_lookup(brow),2)):
        # A separate channel preserves the material-bound root rings, and
        # gives intentionally close-to-skin strands their own rest clearance.
        field = table.attributes.new('shaft seat','FLOAT_VECTOR','POINT')
        settings = np.column_stack((steps!=0,minimum,np.zeros(len(rest))))
        field.data.foreach_set('vector',np.tile(settings,(banks,1)).astype('f').ravel())
        table.update()

        group = brow.modifiers[modifier_name].node_group
        nodes, links = group.nodes, group.links
        existing = {node.name for node in nodes}
        add, link = nodes.new, links.new
        output = next(node for node in nodes if node.bl_idname == 'NodeGroupOutput')
        geometry = output.inputs[0].links[0].from_socket
        sample = next(node for node in nodes if node.bl_idname == 'GeometryNodeSampleIndex'
                      and node.inputs['Value'].is_linked
                      and node.inputs['Value'].links[0].from_node.bl_idname == 'GeometryNodeInputNamedAttribute')
        lookup = add('GeometryNodeSampleIndex')
        lookup.data_type = 'FLOAT_VECTOR'
        attribute = add('GeometryNodeInputNamedAttribute')
        attribute.data_type = 'FLOAT_VECTOR'
        attribute.inputs['Name'].default_value = 'shaft seat'
        link(attribute.outputs['Attribute'],lookup.inputs['Value'])
        for name in ('Geometry','Index'):
            link(sample.inputs[name].links[0].from_socket,lookup.inputs[name])
        settings = add('ShaderNodeSeparateXYZ')
        link(lookup.outputs['Value'],settings.inputs[0])

        def vector(operation, first, second):
            node = add('ShaderNodeVectorMath')
            node.operation = operation
            link(first,node.inputs[0])
            socket = node.inputs['Scale'] if operation == 'SCALE' else node.inputs[1]
            if isinstance(second,Vector):
                socket.default_value = second
            else:
                link(second,socket)
            return node.outputs['Value' if operation == 'DOT_PRODUCT' else 'Vector']

        # Sample the center of each ring once so the shaft keeps its section.
        index = add('GeometryNodeInputIndex').outputs[0]
        step = add('ShaderNodeMath')
        step.operation = 'FLOORED_MODULO'
        step.inputs[1].default_value = 4
        link(index,step.inputs[0])
        first = add('ShaderNodeMath')
        first.operation = 'SUBTRACT'
        link(index,first.inputs[0])
        link(step.outputs[0],first.inputs[1])
        last = add('ShaderNodeMath')
        last.operation = 'ADD'
        last.inputs[1].default_value = 2
        link(first.outputs[0],last.inputs[0])
        position = add('GeometryNodeInputPosition').outputs[0]
        corners = []
        for corner in (first,last):
            point = add('GeometryNodeSampleIndex')
            point.data_type = 'FLOAT_VECTOR'
            link(geometry,point.inputs['Geometry'])
            link(position,point.inputs['Value'])
            link(corner.outputs[0],point.inputs['Index'])
            corners.append(point.outputs['Value'])
        half = add('ShaderNodeValue')
        half.outputs[0].default_value = .5
        center = vector('SCALE',vector('ADD',*corners),half.outputs[0])

        direction = (brow.matrix_world.inverted().to_3x3()@Vector((1,0,0))).normalized()
        ray = add('GeometryNodeRaycast')
        ray.inputs['Ray Direction'].default_value = -direction
        ray.inputs['Ray Length'].default_value = .0046
        target = next(node for node in nodes if node.bl_idname == 'GeometryNodeObjectInfo'
                      and node.inputs['Object'].default_value == body)
        link(target.outputs['Geometry'],ray.inputs['Target Geometry'])
        link(vector('ADD',center,direction*.0023),ray.inputs['Source Position'])
        gap = vector('DOT_PRODUCT',vector('SUBTRACT',center,ray.outputs['Hit Position']),direction)
        deficit = add('ShaderNodeMath')
        deficit.operation = 'SUBTRACT'
        link(settings.outputs['Y'],deficit.inputs[0])
        link(gap,deficit.inputs[1])
        positive = add('ShaderNodeMath')
        positive.operation = 'MAXIMUM'
        positive.inputs[1].default_value = 0
        link(deficit.outputs[0],positive.inputs[0])
        limited = add('ShaderNodeMath')
        limited.operation = 'MINIMUM'
        limited.inputs[1].default_value = .0015
        link(positive.outputs[0],limited.inputs[0])
        unit = add('ShaderNodeCombineXYZ')
        for axis,value in zip('XYZ',direction):
            unit.inputs[axis].default_value = value
        select = add('FunctionNodeBooleanMath')
        select.operation = 'AND'
        link(settings.outputs['X'],select.inputs[0])
        link(ray.outputs['Is Hit'],select.inputs[1])
        seat = add('GeometryNodeSetPosition')
        link(geometry,seat.inputs['Geometry'])
        link(select.outputs[0],seat.inputs['Selection'])
        link(vector('SCALE',unit.outputs[0],limited.outputs[0]),seat.inputs['Offset'])
        link(seat.outputs['Geometry'],output.inputs[0])
        arrange_shaft_nodes(group,existing,output)


@contextmanager
def neutral_brow_pose(work):
    body = work.objects['Alexander II | Body']
    sculpt = body.modifiers['Portrait | Sculpt surface']
    rig = work.objects['Alexander II | Audience rig']
    window = bpy.context.window
    scene, frame = window.scene, work.frame_current
    level, pose = sculpt.levels, rig.data.pose_position
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    controls = [keys.key_blocks[name] for name in (STERN,'Blink.L','Blink.R',SMILE)]
    values = [key.value for key in controls]
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = 'REST'
        animation.action = None
        for key in controls:
            key.value = 0
        yield body,sculpt,controls
    finally:
        for key,value in zip(controls,values):
            key.value = value
        animation.action = action
        if slot:
            animation.action_slot = slot
        rig.data.pose_position = pose
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()


def seat_exposed_lod1_roots(work, body, sculpt):
    skin = surface(body,sculpt,1)[2]
    taper = np.array((1.,.58,.22))
    changes = {}
    for side in 'LR':
        brow = work.objects[f'Brows | {side} | Arch fibers']
        lengths = np.array([len(strand.points) for strand in brow.data.splines])
        starts = np.cumsum(lengths) - lengths
        inverse = np.linalg.inv(np.asarray(brow.matrix_world)[:3,:3]).T
        table = coarse_lookup(brow)
        attr = table.attributes['residual'].data
        residual = np.empty((len(attr),3),dtype='f')
        attr.foreach_get('vector',residual.ravel())
        side_changes = []
        for index,root in enumerate(checked_roots(brow)):
            center = Vector(root)
            hit,normal,_,distance = skin.find_nearest(center)
            gap = np.copysign(distance,(center-hit).dot(normal))
            if gap <= .000030:
                continue
            goal = hit - .000018*normal
            offset = np.asarray(goal-center)@inverse
            start = starts[index]
            count = min(len(taper),lengths[index])
            # L1 is the first bank. Feather the residual along the shaft
            # without changing its material barycentrics or the L0 bank.
            residual[start:start+count] += taper[:count,None]*offset
            side_changes.append({'strand': index, 'previous_clearance_mm': float(gap*1000),
                                 'shift_mm': (goal-center).length*1000})
        if side_changes:
            attr.foreach_set('vector',residual.ravel())
            table.update()
            changes[side] = side_changes
    body[LOD1_SEAT_MARKER] = True
    return changes


def fix_lod1_root_seats(work):
    """Seat exposed coarse roots on a portrait whose final comb already exists."""
    body = work.objects['Alexander II | Body']
    if body.get(LOD1_SEAT_MARKER):
        return {}
    if not body.get(MARKER):
        raise ValueError('The L1 root correction requires the final brow comb')
    with neutral_brow_pose(work) as (body,sculpt,_):
        return seat_exposed_lod1_roots(work,body,sculpt)


def soften_temporal_fibers(work):
    """Break up the dark outer edge with finer groups of lighter brow hairs."""
    marker = '1860s | Feathery temporal brow'
    if work.objects['Alexander II | Body'].get(marker):
        return
    with neutral_brow_pose(work) as (body,sculpt,_):
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        lighter = []
        for i,base in enumerate(PIGMENTS):
            ash = np.asarray(base)*[1.30,1.44,1.54]+[.032,.024,.022]
            lighter.append(surface_mat(f'Groom | Ash brow {i+1}',ash,.72,.24))
        for side,profiles in reference_banks().items():
            sign = -1 if side=='R' else 1
            brow = work.objects[f'Brows | {side} | Arch fibers']
            ev = brow.evaluated_get(graph)
            mesh = ev.to_mesh()
            try:
                coordinates = np.empty((len(mesh.vertices),3),dtype='f')
                mesh.vertices.foreach_get('co',coordinates.ravel())
                matrix = np.asarray(ev.matrix_world)
                centers = coordinates.reshape(-1,4,3).mean(axis=1)@matrix[:3,:3].T+matrix[:3,3]
            finally:
                ev.to_mesh_clear()
            lengths = np.array([len(s.points) for s in brow.data.splines])
            if len(centers)!=sum(lengths):
                raise ValueError(f'Cannot resolve the bevel sections of {brow.name}')
            starts = np.cumsum(lengths)-lengths
            middle = np.add.reduceat(centers,starts,axis=0)/lengths[:,None]
            u = sign*middle[:,1]/PIXEL
            row = 361.5-(middle[:,2]-FRONT_Z)/PIXEL
            top,bottom = outline(profiles,u)
            height = (row-top)/np.maximum(bottom-top,3.)
            temple = quintic(53,91,u)
            fringe = quintic(.22,.58,abs(height-.5))
            groups = .5+.5*np.cos(u/3.3+np.sin(u/7.8)+height*4.9)
            share = .03+temple*(.27+.38*fringe+.23*groups)
            for material in lighter:
                brow.data.materials.append(material)
            for i,strand in enumerate(brow.data.splines):
                variation = np.random.default_rng(starts[i]+(44 if side=='R' else 193))
                if variation.random()<share[i]:
                    strand.material_index += len(PIGMENTS)
                if groups[i]>.56 and u[i]>56:
                    taper = 1-temple[i]*(.20+.22*fringe[i])*quintic(0,.70,np.linspace(0,1,lengths[i]))
                    for point,value in zip(strand.points,taper):
                        point.radius *= float(value)
        body[marker] = True


def apply(work):
    body = work.objects['Alexander II | Body']
    if body.get(MARKER):
        fix_lod1_root_seats(work)
        return
    if any(key.startswith(MARKER_PREFIX) for key in body.keys()):
        raise ValueError('Apply the revised comb to the original brow strands')
    with neutral_brow_pose(work) as (body,sculpt,controls):
        levels = [surface(body,sculpt,i) for i in (1,0)]
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        skin_points, faces = skin_surface(body,triangles=True)
        skin = brow_surface(skin_points,faces)
        tree = BVHTree.FromPolygons(skin_points,faces,all_triangles=True)
        graph = bpy.context.evaluated_depsgraph_get()
        materials = [surface_mat(f'Groom | Auburn brow {i+1}',rgb,.70,.19) for i,rgb in enumerate(PIGMENTS)]
        brows = {}
        for side,profiles in reference_banks().items():
            brow = work.objects[f'Brows | {side} | Arch fibers']
            brows[side] = (brow,comb(brow,side,profiles,skin,skin_points,faces,tree,graph,materials))
        attach_motion(body,brows,skin_points,faces,controls)
        for brow,points in brows.values():
            update_coarse(brow,points,skin,levels)
        reseat_coarse_roots(body,sculpt,[brow for brow,_ in brows.values()],controls)
        for brow,points in brows.values():
            follow_shaft_surface(brow,body,points,skin)
        seat_exposed_lod1_roots(work,body,sculpt)
        body[MARKER] = True
