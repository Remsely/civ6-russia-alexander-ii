"""Give the dress broadcloth a fine twill and the shoulder loops a real laid cord."""
import bpy
import numpy as np

from portrait_materials import packed_map
from facial_pose import smoothstep


STATE = "Portrait | Broadcloth twill and gold twist"
CLOTH = ("Tunic | Dark green broadcloth","Tunic | Scarlet cloth")


def twill_image():
    # Four-shaft 2/2 twill. A small, periodic tile repeats in rest space.
    t = (np.arange(128)+.5)/128*8
    x,y = np.meshgrid(t,t)
    over = (np.floor(x)-np.floor(y))%4<2
    warp = .5+.5*np.cos(2*np.pi*(x-.5))
    weft = .5+.5*np.cos(2*np.pi*(y-.5))
    crown = np.where(over,.65*warp+.13*weft,.65*weft+.13*warp)
    nap = .065*np.sin(2*np.pi*(3*x+y/8))*np.cos(2*np.pi*(y-x/8))
    return packed_map("Wool | Fulled 2-2 twill",np.repeat((.16+crown+nap)[:,:,None],3,axis=2))


def cloth_grain(work):
    mats = [bpy.data.materials[name] for name in CLOTH]
    for obj in work.objects:
        if obj.type!='MESH' or not any(m in mats for m in obj.data.materials):
            continue
        mesh = obj.data
        attr = mesh.attributes.get("Cloth rest coordinates") or mesh.attributes.new("Cloth rest coordinates",'FLOAT_VECTOR','POINT')
        local = np.empty((len(mesh.vertices),3),dtype='f')
        mesh.vertices.foreach_get("co",local.ravel())
        # Equal physical yarn pitch on the torso, sleeves, cuffs and collar.
        matrix = np.asarray(obj.matrix_world)
        rest = local@matrix[:3,:3].T + matrix[:3,3]
        attr.data.foreach_set("vector",(rest/.0065).astype('f').ravel())
    tile = twill_image()
    for m in mats:
        nodes,links = m.node_tree.nodes,m.node_tree.links
        bsdf = nodes.get('Principled BSDF')
        coord = nodes.new('ShaderNodeAttribute')
        coord.attribute_name = "Cloth rest coordinates"
        coord.label = "Fabric coordinates before posing"
        coord.location = (-670,-390)
        woven = nodes.new('ShaderNodeTexImage')
        woven.image = tile
        woven.projection = 'BOX'
        woven.projection_blend = .30
        woven.location = (-450,-390)
        links.new(coord.outputs['Vector'],woven.inputs['Vector'])
        bump = nodes.new('ShaderNodeBump')
        bump.label = "Twill beneath the fulled surface"
        bump.location = (-10,-275)
        bump.inputs['Strength'].default_value = .21
        bump.inputs['Distance'].default_value = .00013
        if bsdf.inputs['Normal'].is_linked:
            links.new(bsdf.inputs['Normal'].links[0].from_socket,bump.inputs['Normal'])
        links.new(woven.outputs['Color'],bump.inputs['Height'])
        links.new(bump.outputs['Normal'],bsdf.inputs['Normal'])
        # Short, dyed nap catches grazing light. A broad white sheen washes
        # out both the dark uniform wool and the scarlet collar and cuffs.
        scarlet = m.name == CLOTH[1]
        bsdf.inputs['Sheen Weight'].default_value = .15 if scarlet else .22
        bsdf.inputs['Sheen Tint'].default_value = (.76,.35,.29,1.) if scarlet else (.56,.64,.55,1.)
        bsdf.inputs['Sheen Roughness'].default_value = .61


def medal_ribbons(work):
    # Each drape has a fabric selvedge and a transverse faille rib. Metal and
    # enamel belong to the separate hanging signs immediately below the cloth.
    indigo, crimson = (.012,.036,.076,1), (.28,.018,.019,1)
    azure, straw, black = (.024,.11,.20,1), (.49,.20,.043,1), (.014,.012,.009,1)
    layouts = (
        ("St George", ((0,black),(.17,straw),(.32,black),(.48,straw),(.63,black),(.79,straw),(.92,black))),
        ("Medal I", ((0,straw),(.06,crimson),(.17,indigo),(.30,crimson),(.79,indigo),(.89,crimson),(.96,straw))),
        ("Medal II", ((0,crimson),(.10,azure),(.21,indigo),(.33,azure),(.77,crimson),(.86,azure),(.96,indigo))),
        ("Medal III", ((0,straw),(.07,crimson),(.22,indigo),(.39,crimson),(.82,indigo),(.91,crimson))),
        ("Medal IV", ((0,crimson),(.10,indigo),(.24,azure),(.76,indigo),(.87,crimson),(.96,indigo))),
    )
    for label, stops in layouts:
        mesh = work.objects[f'Orders | {label} ribbon'].data
        mat = bpy.data.materials.new(f'Ribbon | {label} woven silk')
        mat.use_nodes = True
        mat.diffuse_color = stops[len(stops)//2][1]
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = nodes.get('Principled BSDF')
        bsdf.inputs['Roughness'].default_value = .53
        bsdf.inputs['Sheen Weight'].default_value = .12
        coord = nodes.new('ShaderNodeTexCoord')
        separate = nodes.new('ShaderNodeSeparateXYZ')
        links.new(coord.outputs['Generated'],separate.inputs[0])
        color = nodes.new('ShaderNodeValToRGB')
        ramp = color.color_ramp
        ramp.interpolation = 'CONSTANT'
        ramp.elements.remove(ramp.elements[1])
        for i,(pos,rgb) in enumerate(stops):
            stop = ramp.elements.new(pos) if i else ramp.elements[0]
            stop.color = rgb
        links.new(separate.outputs['Y'],color.inputs[0])
        links.new(color.outputs['Color'],bsdf.inputs['Base Color'])
        rib = nodes.new('ShaderNodeTexWave')
        rib.bands_direction = 'Z'
        rib.inputs['Scale'].default_value = 24
        links.new(coord.outputs['Generated'],rib.inputs['Vector'])
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = .18
        bump.inputs['Distance'].default_value = .000045
        links.new(rib.outputs['Fac'],bump.inputs['Height'])
        links.new(bump.outputs[0],bsdf.inputs['Normal'])
        mesh.materials.clear()
        mesh.materials.append(mat)
        for face in mesh.polygons:
            face.material_index = 0


def twist_loops(work):
    body = work.objects["Aiguillette.R | braided loops"]
    twisted = work.objects["Aiguillette.R | twisted gold"]
    # Preserve the existing rig attachment and the endpoints under epaulette
    # and ribbon. Replace the single surface spiral with three laid yarns.
    core = body.data
    curve = twisted.data
    if curve.shape_keys or core.shape_keys:
        raise ValueError("Expected bone-attached cords with an editable neutral centerline")
    curve.splines.clear()
    curve.bevel_depth = .00130
    curve.bevel_resolution = 2
    core.bevel_depth = .00202
    to_local = np.asarray(twisted.matrix_world.inverted() @ body.matrix_world)
    for spline in core.splines:
        q = np.empty((len(spline.points),4),dtype='f')
        spline.points.foreach_get("co",q.ravel())
        path = q[:,:3]@to_local[:3,:3].T+to_local[:3,3]
        length = np.r_[0,np.cumsum(np.linalg.norm(np.diff(path,axis=0),axis=1))]
        arc = np.linspace(0,length[-1],int(np.ceil(length[-1]/.00055))+1)
        centers = np.column_stack([np.interp(arc,length,path[:,i]) for i in range(3)])
        t = arc/arc[-1]
        free = smoothstep(.008,.09,t)*(1-smoothstep(.86,.985,t))
        centers[:,0] += .00115*free
        tangent = np.gradient(centers,axis=0)
        tangent /= np.linalg.norm(tangent,axis=1)[:,None]
        axis = np.cross(tangent,[1.,0,0])
        axis /= np.maximum(1e-8,np.linalg.norm(axis,axis=1))[:,None]
        other = np.cross(tangent,axis)
        for j in range(3):
            phase = 2*np.pi*(arc/.0105+j/3)
            radial = np.cos(phase)[:,None]*axis+np.sin(phase)[:,None]*other
            xyz = centers+radial*(.00166*(.42+.58*free))[:,None]
            strand = curve.splines.new('POLY')
            strand.points.add(len(t)-1)
            strand.points.foreach_set('co',np.column_stack((xyz,np.ones(len(t)))).astype('f').ravel())
            strand.points.foreach_set('radius',(.55+.45*free).astype('f'))
    curve.update_tag()


def tuck_cord_ends(work):
    """Fit the three breast ties between the finished silk and coat."""
    from mathutils import Vector
    from regalia import garment_tree
    marker = "Portrait | Braided cord breast attachment"
    core = work.objects["Aiguillette.R | braided loops"].data
    if core.get(marker):
        return
    gold = work.objects["Aiguillette.R | twisted gold"].data
    coat = garment_tree([work.objects[name] for name in ("Tunic | Broadcloth body","Tunic | Scarlet breast facing")])
    silk = garment_tree([work.objects["Order of St Andrew | shoulder sash"]])
    def front(tree,y,z):
        hit,*_ = tree.ray_cast(Vector((.35,y,z)),Vector((-1,0,0)),.55)
        return hit.x if hit is not None else -.3

    for channel, centerline in enumerate(core.splines):
        path = np.array([p.co[:3] for p in centerline.points])
        n = len(path)
        arc = np.r_[0,np.cumsum(np.linalg.norm(np.diff(path,axis=0),axis=1))]
        cloth = np.array([front(coat,y,z) for _,y,z in path])
        band = np.array([front(silk,y,z) for _,y,z in path])
        inside = np.flatnonzero((np.arange(n) > n*.5) & (band > cloth+.0006))
        if not len(inside):
            raise ValueError("A breast cord missed the edge of the shoulder sash")
        i = inside[0]
        behind = arc - (arc[i-1]+arc[i])*.5
        join = smoothstep(-.012,-.003,behind)
        narrow = smoothstep(-.006,.001,behind)
        gap = np.maximum(.001,band-cloth-.00075)
        gap[:i] = gap[i]
        radius = (1-narrow)*.00325+narrow*np.minimum(.00142,.42*gap)
        factor = 1-join+join*radius/.00325
        new_x = (1-join)*path[:,0]+join*(cloth+.00012+radius)
        for point,x,k in zip(centerline.points,new_x,factor):
            point.co.x = x
            point.radius *= k
        for strand in list(gold.splines)[3*channel:3*channel+3]:
            along = np.linspace(0,arc[-1],len(strand.points))
            scale = np.interp(along,arc,factor)
            previous = np.interp(along,arc,path[:,0])
            center = np.interp(along,arc,new_x)
            # Sampled strand centres follow a helix about the same cord axis.
            # Retain the visible plait and flatten only its bound end.
            for point,k,old,x in zip(strand.points,scale,previous,center):
                point.co.x = x+(point.co.x-old)*k
                point.radius *= k
    core.update_tag()
    gold.update_tag()
    core[marker] = True


def apply(work):
    if work.get(STATE):
        return tuck_cord_ends(work)
    cloth_grain(work)
    medal_ribbons(work)
    twist_loops(work)
    tuck_cord_ends(work)
    work[STATE] = True
