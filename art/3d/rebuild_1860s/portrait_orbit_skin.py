"""Transfer the fine relief and pigment of exposed orbital and malar skin in rest space."""
import bpy
import numpy as np
from facial_pose import skin_surface
from portrait_complexion_finish import REFERENCES, blur, ellipse, image_pixels
from portrait_eye_registration import FRONT_Z, PIXEL
from portrait_materials import add_uv, packed_map, smooth, texture_node

MARKER = '1860s | Orbital skin grain'

def surface_maps():
    ref = bpy.data.images.load(str(REFERENCES/'front.png'), check_existing=False)
    try:
        rgb = np.maximum(image_pixels(ref)[::-1,:,:3], .014)
    finally:
        bpy.data.images.remove(ref)
    rows, xs = np.indices(rgb.shape[:2])
    u = abs(xs-255.5)
    # Do not transfer lashes, eyebrows, eyeballs, or the boundary of the beard.
    under = ellipse(u,rows,59,296,49,26) * smooth(277,281,rows)
    cheek = ellipse(u,rows,74,330,45,38)
    temple = ellipse(u,rows,106,279,24,30) * smooth(86,97,u)
    mask = np.maximum.reduce((under, cheek, temple))
    lum = np.log(rgb @ [.213,.715,.072])
    ky = 2*np.pi*np.fft.fftfreq(len(rows))[:,None]
    kx = 2*np.pi*np.fft.rfftfreq(len(xs[0]))[None,:]
    slope = .56*kx+.83*ky
    narrow = blur(lum,.55)-blur(lum,3.8)
    filt = -1j*slope/(.058+.23*(kx*kx+ky*ky)+slope*slope)
    height = np.fft.irfft2(np.fft.rfft2(narrow)*filt, s=rows.shape, axes=(0,1))
    # Colour comes from opponent channels and the broad skin hue.
    # Geometric shadows around the eye and nose are supplied by scene lights.
    green_ratio = np.log(rgb[:,:,0]/rgb[:,:,1])
    blue_ratio = np.log(rgb[:,:,0]/rgb[:,:,2])
    def local(value):
        baseline = np.median(value[305:335,174:219])
        return np.clip(.55*(blur(value,.65)-blur(value,14))+.45*(blur(value,3)-baseline),-.22,.22)
    heat, amber = local(green_ratio), local(blue_ratio)
    variation = np.stack((.36*heat+.09*amber, -.12*heat-.028*amber,
                          -.055*heat-.235*amber),axis=-1)
    variation -= (variation @ [.39,.55,.06])[:,:,None]
    linear = 128/255 + mask[:,:,None]*variation
    return packed_map('Portrait | Periorbital pigment', linear[::-1]), packed_map(
        'Portrait | Periorbital relief', np.repeat((.50+mask*.42*np.tanh(height/.067))[::-1,:,None],3,axis=-1))

def apply(work):
    body = work.objects['Alexander II | Body']
    shader_mat=body.material_slots[0].material
    if shader_mat.get(MARKER):
        return
    sculpt=body.modifiers['Portrait | Sculpt surface']
    level=sculpt.levels
    try:
        sculpt.levels=0
        bpy.context.view_layer.update()
        points=skin_surface(body)
    finally:
        sculpt.levels=level
        bpy.context.view_layer.update()
    if len(points)!=len(body.data.vertices):
        raise ValueError('Orbital UV requires the neutral control cage')
    pigment, relief=surface_maps()
    xs=255.5+points[:,1]/PIXEL
    rows=361.5-(points[:,2]-FRONT_Z)/PIXEL
    uv_name='Dry orbital skin'
    render_uv = next((layer.name for layer in body.data.uv_layers if layer.active_render),None)
    add_uv(body.data,uv_name,np.column_stack(((xs+.5)/512,1-(rows+.5)/724)))
    if render_uv:
        body.data.uv_layers[render_uv].active_render = True
    gate=body.data.attributes.new('Orbital skin facing','FLOAT','POINT')
    gate.data.foreach_set('value',np.asarray(smooth(.048,.076,points[:,0]),'f'))
    nodes,links=shader_mat.node_tree.nodes,shader_mat.node_tree.links
    coords=nodes.new('ShaderNodeUVMap')
    coords.uv_map=uv_name
    attr=nodes.new('ShaderNodeAttribute')
    attr.attribute_name=gate.name
    color,height=[texture_node((nodes,links),im,coords) for im in (pigment,relief)]
    shader=nodes['Principled BSDF']
    bump=nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value=.00019
    links.new(attr.outputs['Fac'],bump.inputs['Strength'])
    links.new(height.outputs['Color'],bump.inputs['Height'])
    links.new(shader.inputs['Normal'].links[0].from_socket,bump.inputs['Normal'])
    links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    pigment_gain=nodes.new('ShaderNodeVectorMath')
    pigment_gain.operation='SCALE'
    pigment_gain.inputs['Scale'].default_value=255/128
    links.new(color.outputs['Color'],pigment_gain.inputs[0])
    tint=nodes.new('ShaderNodeMixRGB')
    tint.blend_type='MULTIPLY'
    links.new(attr.outputs['Fac'],tint.inputs[0])
    links.new(shader.inputs['Base Color'].links[0].from_socket,tint.inputs[1])
    links.new(pigment_gain.outputs[0],tint.inputs[2])
    links.new(tint.outputs[0],shader.inputs['Base Color'])
    for node,x,y in ((coords,20,-1260),(attr,290,-1510),(color,245,-1050),(height,245,-1270),
                     (pigment_gain,535,-1050),(tint,770,-860),(bump,770,-1240)):
        node.location=(x,y)
    shader_mat[MARKER]=True
