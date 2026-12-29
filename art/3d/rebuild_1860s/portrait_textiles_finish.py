"""Shade the silver waist braid, its slide and the watered silk shoulder sash."""
import bpy
import numpy as np

PREFIX = 'Portrait textiles | '


def _clear(mat):
    nodes = mat.node_tree.nodes
    for node in list(nodes):
        if node.name.startswith(PREFIX):
            nodes.remove(node)


def _node(nodes, kind, name, location):
    n = nodes.new(kind)
    n.name = PREFIX + name
    n.label = name
    n.location = location
    return n


def _wave(nodes, links, coords, axis, scale, name, location):
    wave = _node(nodes, 'ShaderNodeTexWave', name, location)
    wave.wave_type = 'BANDS'
    wave.bands_direction = axis
    wave.inputs['Scale'].default_value = scale
    links.new(coords.outputs['Generated'], wave.inputs['Vector'])
    return wave


def _finish_belt(mat):
    _clear(mat)
    n, l = mat.node_tree.nodes, mat.node_tree.links
    bsdf = n.get('Principled BSDF')
    coord = _node(n, 'ShaderNodeUVMap', 'Woven coordinates', (-1080, -590))
    coord.uv_map = 'Portrait textile coordinates'
    # Three chevrons across the width of a continuous strip.
    separate = _node(n, 'ShaderNodeSeparateXYZ', 'Braid axes', (-850, -600))
    l.new(coord.outputs['UV'], separate.inputs[0])
    def math_node(name, op, value, source, y):
        node = _node(n, 'ShaderNodeMath', name, (-650, y))
        node.operation = op
        l.new(source, node.inputs[0]); node.inputs[1].default_value = value
        return node
    z = math_node('Braid rows', 'MULTIPLY', 6, separate.outputs['Y'], -570)
    zig = math_node('Zigzag', 'PINGPONG', 1, z.outputs[0], -670)
    zig_scale = math_node('Zigzag width', 'MULTIPLY', 3.8, zig.outputs[0], -760)
    length = math_node('Thread spacing', 'MULTIPLY', 1000, separate.outputs['X'], -850)
    add = _node(n, 'ShaderNodeMath', 'Chevron phase', (-440, -650))
    add.operation='ADD'; l.new(zig_scale.outputs[0],add.inputs[0]); l.new(length.outputs[0],add.inputs[1])
    sine = math_node('Thread profile', 'SINE', 0, add.outputs[0], -950)
    threads = math_node('Thread brightness', 'MULTIPLY_ADD', .5, sine.outputs[0], -1050)
    threads.inputs[2].default_value=.5
    ramp = _node(n, 'ShaderNodeValToRGB', 'Silver thread tonal variation', (-210, -220))
    dark, light = ramp.color_ramp.elements
    dark.position, light.position = .34, .78
    dark.color, light.color = (.31,.295,.27,1), (.39,.37,.34,1)
    ramp.color_ramp.interpolation = 'EASE'
    l.new(threads.outputs[0], ramp.inputs[0])
    l.new(ramp.outputs[0], bsdf.inputs['Base Color'])
    bump = _node(n, 'ShaderNodeBump', 'Shallow thread relief', (-200, -440))
    bump.inputs['Strength'].default_value = .27
    bump.inputs['Distance'].default_value = .00014
    l.new(threads.outputs[0], bump.inputs['Height'])
    l.new(bump.outputs[0], bsdf.inputs['Normal'])


def _finish_slide(mat):
    _clear(mat)
    n, l = mat.node_tree.nodes, mat.node_tree.links
    bsdf = n.get('Principled BSDF')
    bsdf.inputs['Roughness'].default_value = .48
    coord = _node(n, 'ShaderNodeTexCoord', 'Slide coordinates', (-800,-200))
    rows = _wave(n,l,coord,'Z',4,'Fine engraved lines',(-600,-200))
    bump = _node(n, 'ShaderNodeBump', 'Engraving relief',(-320,-250))
    bump.inputs['Strength'].default_value = .3
    bump.inputs['Distance'].default_value = .00006
    ramp = _node(n, 'ShaderNodeValToRGB', 'Engraved silver variation', (-320,-80))
    ramp.color_ramp.elements[0].color=(.52,.49,.44,1)
    ramp.color_ramp.elements[1].color=(.60,.57,.52,1)
    l.new(rows.outputs['Fac'],ramp.inputs[0]); l.new(ramp.outputs[0],bsdf.inputs['Base Color'])
    l.new(rows.outputs['Fac'],bump.inputs['Height']); l.new(bump.outputs[0],bsdf.inputs['Normal'])


def _finish_silk(obj):
    from portrait_materials import packed_map
    mesh = obj.data
    stride = 9
    count, rem = divmod(len(mesh.vertices),stride)
    if rem or count != 144:
        raise ValueError('Expected the closed shoulder sash strip')
    uv = mesh.uv_layers.get('Watered silk grain')
    if uv is None:
        # Keep the rest weave when the dressed scene is reopened and refitted.
        centers = np.array([v.co[:] for v in mesh.vertices])[stride//2::stride]
        distance = np.r_[0,np.cumsum(np.linalg.norm(np.diff(np.vstack((centers,centers[0])),axis=0),axis=1))]
        along = distance / distance[-1] * round(distance[-1]/.083)
        uv = mesh.uv_layers.new(name='Watered silk grain')
        for face in mesh.polygons:
            rows = [mesh.loops[i].vertex_index//stride for i in face.loop_indices]
            wrap = min(rows) == 0 and max(rows) == count-1
            for index in face.loop_indices:
                row,j = divmod(mesh.loops[index].vertex_index,stride)
                uv.data[index].uv = (j/(stride-1),along[count if wrap and row==0 else row])
    mat = mesh.materials[0]
    _clear(mat)
    n,l = mat.node_tree.nodes,mat.node_tree.links
    shader=n.get('Principled BSDF')
    # Longitudinal watered figures break up where neighbouring pressure marks
    # meet. The much finer transverse rib supplies the highlight at close range.
    name = 'Silk | Watered grain and transverse threads'
    image = bpy.data.images.get(name)
    if image is None:
        x,y = np.meshgrid((np.arange(256)+.5)/256,(np.arange(512)+.5)/512)
        a,b = 2*np.pi*x,2*np.pi*y
        bend = .82*np.sin(b+.50*np.sin(a)) + .30*np.sin(2*b+a)
        figure = np.cos(5*a+5.5*bend+1.6*np.sin(a-b))
        ghost = np.cos(7*a-3.2*bend+2*np.sin(b+a))
        ribs = np.cos(128*b+.24*np.sin(3*a+b))
        ink = np.clip(.49+.28*figure+.16*ghost+.06*np.cos(2*a+b),0,1)
        image = packed_map(name,np.stack((ink,.5+.5*ribs,.5+.5*figure),axis=2))
    coord = _node(n,'ShaderNodeUVMap','Shoulder sash grain',(-1050,-150))
    coord.uv_map = uv.name
    tex = _node(n,'ShaderNodeTexImage','Watered ribbed silk',(-835,-150))
    tex.image = image
    l.new(coord.outputs[0],tex.inputs['Vector'])
    channels = _node(n,'ShaderNodeSeparateColor','Silk figure and rib',(-600,-150))
    l.new(tex.outputs['Color'],channels.inputs[0])
    ramp = _node(n,'ShaderNodeValToRGB','Blue watered highlights',(-385,15))
    ramp.color_ramp.elements[0].color=(.033,.116,.234,1)
    ramp.color_ramp.elements[1].color=(.064,.217,.374,1)
    l.new(channels.outputs['Red'],ramp.inputs[0])
    l.new(ramp.outputs['Color'],shader.inputs['Base Color'])
    bump=_node(n,'ShaderNodeBump','Watered silk micro relief',(-120,-230))
    bump.inputs['Strength'].default_value=.22
    bump.inputs['Distance'].default_value=.000055
    l.new(channels.outputs['Green'],bump.inputs['Height'])
    l.new(bump.outputs[0],shader.inputs['Normal'])
    shader.inputs['Roughness'].default_value=.42


def apply(scene):
    required=('Imperial waist sash','Waist sash | silver slide','Order of St Andrew | shoulder sash')
    missing=[x for x in required if x not in scene.objects]
    if missing: raise ValueError('Missing textile objects: '+', '.join(missing))
    belt,slide,silk=(scene.objects[x] for x in required)
    # Closed 144 x 9 strip built by regalia.ribbon. UV unwrap by strip index,
    # with the wrap seam concealed under the slide.
    mesh=belt.data
    if len(mesh.vertices) != 144*9:
        raise ValueError('Unexpected waist sash topology; refusing to assign UVs')
    uv=mesh.uv_layers.get('Portrait textile coordinates') or mesh.uv_layers.new(name='Portrait textile coordinates')
    mesh.uv_layers.active=uv
    for face in mesh.polygons:
        indices=[mesh.loops[i].vertex_index//9 for i in face.loop_indices]
        seam=min(indices)==0 and max(indices)==143
        for loop_index in face.loop_indices:
            vertex=mesh.loops[loop_index].vertex_index
            ring,across=divmod(vertex,9)
            uv.data[loop_index].uv=((144 if seam and ring==0 else ring)/144,across/8)
    belt_mat=belt.data.materials[0]
    if belt_mat.name != PREFIX+'Waist weave':
        copy=bpy.data.materials.get(PREFIX+'Waist weave')
        if copy is None:
            copy=belt_mat.copy(); copy.name=PREFIX+'Waist weave'
        belt.data.materials[0]=copy
        belt_mat=copy
    _finish_belt(belt_mat)
    # Silver braid is shared by many objects; copy only for the slide.
    mat=slide.data.materials[0]
    if mat.name != PREFIX+'Silver slide':
        copy=bpy.data.materials.get(PREFIX+'Silver slide')
        if copy is None:
            copy=mat.copy(); copy.name=PREFIX+'Silver slide'
        slide.data.materials[0]=copy
        mat=copy
    _finish_slide(mat)
    _finish_silk(silk)
