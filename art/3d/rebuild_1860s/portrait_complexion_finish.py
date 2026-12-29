"""Register fine pigment and surface relief to bare skin on the approved head studies."""
from pathlib import Path

import bpy
import numpy as np

from portrait_materials import add_uv, packed_map, smooth, texture_node


REFERENCES = Path(__file__).resolve().parents[3] / "art/source/alexander-ii-1860s/modeling/heads"
VERSION = "Registered complexion and ocular response"


def image_pixels(image):
    w, h = image.size
    data = np.empty((h, w, 4), dtype=np.float32)
    image.pixels.foreach_get(data.ravel())
    return data


def update_image(image, data):
    image.pixels.foreach_set(np.clip(data, 0, 1).astype("f").ravel())
    image.update()
    image.pack()


def blur(field, sigma):
    dh, dw = field.shape
    ky = np.fft.fftfreq(dh)[:, None]
    kx = np.fft.rfftfreq(dw)[None, :]
    return np.fft.irfft2(np.fft.rfft2(field) * np.exp(-2*np.pi**2*sigma**2*(kx*kx+ky*ky)),
                         s=(dh, dw), axes=(0, 1))


def ellipse(x, y, cx, cy, width, height):
    r = np.hypot((x-cx)/width, (y-cy)/height)
    return 1-smooth(.64, 1, r)


def sample(field, x, y):
    x = np.clip(x, 0, field.shape[1]-1.001)
    y = np.clip(y, 0, field.shape[0]-1.001)
    i, j = x.astype(int), y.astype(int)
    u, v = x-i, y-j
    return ((1-u)*(1-v)*field[j, i] + u*(1-v)*field[j, i+1] +
            (1-u)*v*field[j+1, i] + u*v*field[j+1, i+1])


def skin_study(filename):
    image = bpy.data.images.load(str(REFERENCES/filename), check_existing=False)
    try:
        rgb = image_pixels(image)[::-1, :, :3].copy()
    finally:
        bpy.data.images.remove(image)
    log = np.log(np.maximum(rgb, .018))
    oxy = log[:,:,0]-log[:,:,1]
    amber = log[:,:,1]-log[:,:,2]
    # Resolve colour variation only within the same neighbourhood. The value
    # channel of the image never becomes a base colour or ambient occlusion map.
    chroma = np.clip(blur(oxy,.62)-blur(oxy,15), -.14, .14)
    pigment = np.clip(blur(amber,.48)-blur(amber,5.2),-.085,.085)
    lum = np.log(np.maximum(rgb @ [.213, .715, .072], .026))
    band = blur(lum,.44)-blur(lum,1.52)
    # Integrate the fine reference gradient along its oblique key light. Only
    # the resulting height is lit again on the moving three-dimensional skin.
    ky = 2*np.pi*np.fft.fftfreq(lum.shape[0])[:,None]
    kx = 2*np.pi*np.fft.rfftfreq(lum.shape[1])[None,:]
    slope = .53*kx+.85*ky
    filt = -1j*slope / (.07+.30*(kx*kx+ky*ky)+slope*slope)
    detail = np.fft.irfft2(np.fft.rfft2(band)*filt, s=lum.shape, axes=(0,1))
    return chroma, np.clip(detail/.046,-1.25,1.25), pigment


def front_finish(scene):
    albedo = bpy.data.images["Portrait • skin and vermilion"]
    surface = bpy.data.images["Portrait • surface response"]
    rgb, response = image_pixels(albedo), image_pixels(surface)
    w, h = albedo.size
    q = (np.arange(w)+.5)/w
    y,z = np.meshgrid((q-.5)*.15, .81+.204*(np.arange(h)+.5)/h)
    plane = scene.objects["HEAD_FRONT"]
    unit = plane.empty_display_size/plane.data.size[1]
    x = 256+y/unit
    row = 362-(z-plane.matrix_world.translation.z)/unit
    offset = abs(x-256)
    chroma, height, pigment = skin_study("front.png")
    bare = np.maximum.reduce([ellipse(offset,row,6,183,118,62),
                              ellipse(offset,row,77,317,51,39),
                              ellipse(offset,row,0,297,18,46),
                              ellipse(offset,row,0,446,64,32),
                              ellipse(offset,row,54,289,36,13),
                              ellipse(offset,row,106,276,22,25)])
    warmth = sample(chroma,x,row)*bare
    channels = rgb[:,:,:3]
    # Remove the isolated large flecks in the earlier hand-painted base.
    # Keep its broad blush and the vermilion, then restore delicate local
    # pigment differences from the study on the cheeks, nose and forehead.
    for i in range(3):
        channels[:,:,i] += .82*bare*(blur(channels[:,:,i],8)-channels[:,:,i])
    melanin = sample(pigment,x,row)*bare
    channels *= np.exp(warmth[:,:,None]*[.16,-.28,-.40] -
                       melanin[:,:,None]*[.50,.78,1.12])
    channels *= 1+bare[:,:,None]*[.066,.006,-.030]
    # Preserve the muscle-shaped lower pad and reduce the dark parallel
    # grooves from the old procedural crease map. Restore short irregular
    # skin lines over the pad and bridge from the actual frontal study.
    bag = ellipse(offset,row,57,291,40,11)
    forehead = ellipse(offset,row,4,184,128,65)
    chin = ellipse(offset,row,0,448,64,34)
    soften = np.maximum.reduce((.40*bare,.52*bag,.78*forehead,.68*chin))
    response[:,:,1] = .5+(response[:,:,1]-.5)*(1-soften)
    depth = .072+.025*forehead+.055*ellipse(offset,row,0,302,16,34)
    response[:,:,1] += depth*sample(height,x,row)*bare
    response[:,:,0] -= (.036*ellipse(offset,row,0,321,26,32) +
                        .018*ellipse(offset,row,67,310,37,20))
    update_image(albedo,rgb)
    update_image(surface,response)


def lateral_finish(scene, material):
    # Map each anatomical side independently. Both profile UVs are frozen on
    # the rest cage. Ear folds and the cheek keep their pigment during motion.
    body = scene.objects["Alexander II | Body"]
    mesh = body.data
    ref = scene.objects["HEAD_RIGHT"]
    w, h = ref.data.size
    unit = ref.empty_display_size/h
    rest = np.empty((len(mesh.vertices),3),dtype="f")
    mesh.attributes["PortraitRest"].data.foreach_get("vector", rest.ravel())
    xx = (rest[:,0]-ref.matrix_world.translation.x)/unit
    yy = (rest[:,2]-ref.matrix_world.translation.z)/unit
    left = rest[:,1] > 0
    uv_x = np.where(left, (1.5-xx/w)/2, (.5+xx/w)/2)
    uv_name = "Skin | left and right profiles"
    add_uv(mesh,uv_name,np.column_stack((uv_x,.5+yy/h)))
    yy, xx = np.mgrid[:h,:w]
    tiles = []
    for side, filename in enumerate(("profile-nose-right.png","profile-nose-left.png")):
        chroma, relief, _ = skin_study(filename)
        x = w-1-xx if side else xx
        # The temple, cheekbone, auricle and exposed neck. Transfer stops
        # clear of the hairline, whiskers, eyes, rim of the nose and silhouette.
        mask = np.maximum.reduce([ellipse(x,yy,334,303,50,34),
                                  ellipse(x,yy,321,245,35,40),
                                  ellipse(x,yy,193,320,31,47),
                                  ellipse(x,yy,248,518,67,41)])
        tile = np.stack((.5+1.05*mask*chroma,.5+.085*mask*relief,mask),axis=2)
        tiles.append(tile[::-1])
    atlas = packed_map("Portrait • lateral skin detail", np.concatenate(tiles, axis=1))
    nodes, links = material.node_tree.nodes, material.node_tree.links
    # Rest-space facing removes the smear of a frontal texel across the
    # side plane of the chin or cheek. Rig motion never changes this blend.
    mesh.calc_loop_triangles()
    tris = np.empty((len(mesh.loop_triangles),3),dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices",tris.ravel())
    normals = np.zeros_like(rest)
    area = np.cross(rest[tris[:,1]]-rest[tris[:,0]],rest[tris[:,2]]-rest[tris[:,0]])
    for indices in tris.T:
        np.add.at(normals,indices,area)
    normals /= np.maximum(np.linalg.norm(normals,axis=1,keepdims=True),.00000001)
    facing = mesh.attributes.new("Skin study facing","FLOAT_VECTOR","POINT")
    factors = np.zeros_like(normals)
    factors[:,0] = smooth(.14,.74,normals[:,0])
    factors[:,1] = smooth(.25,.83,abs(normals[:,1]))
    facing.data.foreach_set("vector",factors.ravel())
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = facing.name
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(attr.outputs["Vector"],split.inputs[0])
    crease = nodes["Bump"].inputs["Strength"]
    mask = nodes.new("ShaderNodeMath")
    mask.operation = "MULTIPLY"
    links.new(crease.links[0].from_socket,mask.inputs[0])
    links.new(split.outputs["X"],mask.inputs[1])
    links.new(mask.outputs[0],crease)
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = uv_name
    tex = texture_node((nodes, links),atlas,uv)
    tex.label = "Resting temples, cheeks and ears"
    sep = nodes.new("ShaderNodeSeparateColor")
    links.new(tex.outputs["Color"],sep.inputs[0])
    # Colour-only transfer. No source lighting is multiplied into the diffuse.
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (.89,1.19,1.21,1)
    ramp.color_ramp.elements[1].color = (1.11,.81,.79,1)
    links.new(sep.outputs["Red"],ramp.inputs[0])
    shader = nodes["Principled BSDF"]
    old_color = shader.inputs["Base Color"].links[0].from_socket
    mix = nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1
    links.new(old_color,mix.inputs[1])
    links.new(ramp.outputs[0],mix.inputs[2])
    links.new(mix.outputs[0],shader.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = .00068
    links.new(split.outputs["Y"],bump.inputs["Strength"])
    links.new(sep.outputs["Green"],bump.inputs["Height"])
    previous = shader.inputs["Normal"].links[0].from_socket
    links.new(previous,bump.inputs["Normal"])
    links.new(bump.outputs["Normal"],shader.inputs["Normal"])
    for node,loc in ((attr,(-880,-960)),(split,(-640,-960)),(mask,(-175,-425)),
                     (uv,(-400,-700)),(tex,(-180,-700)),(sep,(50,-690)),(ramp,(260,-600)),
                     (mix,(660,390)),(bump,(640,-280)),(shader,(925,170)),(nodes["Material Output"],(1240,170))):
        node.location = loc


def eyes_and_hair():
    # In the registered front the sclera is warmer and less chalky. Preserve
    # the corneal highlight; its brightness should come from the softbox.
    sclera = bpy.data.images["Portrait • scleral pigment"]
    c = image_pixels(sclera)
    c[:,:,:3] *= [.62,.47,.40]
    update_image(sclera,c)
    iris = bpy.data.images["Portrait • radial iris"]
    c = image_pixels(iris)
    c[:,:,:3] *= [.82,.68,.65]
    update_image(iris,c)
    # The bright strands are concentrated at the temples in the study. Keep
    # the silver hairs, but mute the wide copper highlight on the crown.
    for mat in bpy.data.materials:
        if mat.name.startswith("Groom | Brow "):
            factor = (1.20,1.31,1.37)
        elif mat.name.startswith("Profile waves |") and "grey" not in mat.name.lower():
            factor = (.78,.80,.86)
        else:
            continue
        shader = mat.node_tree.nodes["Principled BSDF"]
        base = shader.inputs["Base Color"]
        base.default_value = (*[v*f for v,f in zip(base.default_value,factor)],1)
        mat.diffuse_color = base.default_value


def apply(scene):
    body = scene.objects["Alexander II | Body"]
    material = body.material_slots[0].material
    if material.get(VERSION):
        return
    front_finish(scene)
    # The broad overlay was masking actual small pigment marks on the cheeks.
    overlay = next(node for node in material.node_tree.nodes
                   if node.type == "MIX_RGB" and node.blend_type == "OVERLAY")
    overlay.inputs[0].default_value = .075
    lateral_finish(scene,material)
    eyes_and_hair()
    material[VERSION] = 1

