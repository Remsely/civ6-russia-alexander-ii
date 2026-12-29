"""Fit the neutral pupil and the visible iris stroma of the 1860s portrait."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from facial_pose import smoothstep


MARKER = "1860s | Registered iris and pupil"
NORMAL = "Portrait | Tear film normal"


def register_pupil(eye):
    mesh = eye.data
    names = [slot.name.lower() for slot in eye.material_slots]
    sclera = [tuple(face.vertices) for face in mesh.polygons if "sclera" in names[face.material_index]]
    indices = sorted({i for face in mesh.polygons if "pupil" in names[face.material_index]
                      for i in face.vertices})
    for key in mesh.shape_keys.key_blocks:
        coords = np.empty((len(key.data),3),dtype="f")
        key.data.foreach_get("co",coords.ravel())
        shell = BVHTree.FromPolygons(coords,sclera)
        globe = coords[np.unique(np.concatenate(sclera))]
        globe_center = .5*(globe.min(axis=0)+globe.max(axis=0))
        old = coords[indices]
        center = .5*(old.min(axis=0)+old.max(axis=0))
        axis = center-globe_center
        axis /= np.linalg.norm(axis)
        # A 7.3 px pupil on the 512 px portrait plate. Reproject the disk
        # onto the same curved shell in every gaze shape.
        radial = old-center-np.outer((old-center)@axis,axis)
        new = old-.18*radial
        for i,a,b in zip(indices,old,new):
            before = shell.ray_cast(a+.035*axis,-axis)[0]
            after = shell.ray_cast(b+.035*axis,-axis)[0]
            if before is None or after is None:
                raise ValueError(f"{eye.name}, {key.name}: pupil vertex {i} missed its globe")
            coords[i] = b+axis*np.dot(np.asarray(after)-np.asarray(before),axis)
        key.data.foreach_set("co",coords.ravel())
        if key==mesh.shape_keys.reference_key:
            mesh.vertices.foreach_set("co",coords.ravel())
    mesh.update()


def stromal_pigment(image):
    w,h = image.size
    y,z = np.meshgrid((np.arange(w)+.5)*2/w-1,(np.arange(h)+.5)*2/h-1)
    radius = np.hypot(y,z)
    angle = np.arctan2(z,y)
    rng = np.random.default_rng(1867)

    def angular_noise(theta, count):
        x = (theta/(2*np.pi)%1)*count
        i = np.floor(x).astype(int)
        f = smoothstep(0,1,x-i)
        values = rng.uniform(-1,1,count)
        return values[i%count]*(1-f)+values[(i+1)%count]*f

    texture_angle = angle+.035*np.sin(angle*5+radius*5)+.024*np.cos(angle*11-radius*4)
    spokes = angular_noise(texture_angle,124)
    branches = angular_noise(texture_angle-.06*(radius-.55),73)
    clouds = angular_noise(angle+.055*radius,27)
    collarette = .52+.08*clouds+.018*np.sin(17*angle)
    inner = 1-smoothstep(collarette-.12,collarette+.075,radius)
    amber = np.array((.111,.083,.051))
    grey = np.array((.078,.100,.093))
    rgb = grey + inner[:,:,None]*(amber-grey)
    crypt = np.exp(-.5*((radius-collarette)/.070)**2)*smoothstep(.15,.83,branches)
    fibrils = np.sin(texture_angle*132+1.6*np.sin(angle*15+radius*5))
    fibrils += .63*np.cos(texture_angle*93-2*radius+.6*np.cos(6*angle))
    density = (1+.15*spokes+.09*branches+.08*clouds+.155*fibrils-.24*crypt
               -.33*smoothstep(.83,1,radius))
    rgba = np.ones((h,w,4),dtype="f")
    rgba[:,:,:3] = rgb*density[:,:,None]
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()


def coat_directions():
    group = bpy.data.node_groups.new(NORMAL,"GeometryNodeTree")
    for mode in ("INPUT","OUTPUT"):
        group.interface.new_socket(name="Geometry",in_out=mode,socket_type="NodeSocketGeometry")
    nodes,link = group.nodes,group.links.new
    source = nodes.new("NodeGroupInput")
    source.location = (-640,130)
    geometry = source.outputs[0]
    bounds = nodes.new("GeometryNodeBoundBox")
    bounds.location = (-460,-70)
    link(geometry,bounds.inputs[0])
    mid = nodes.new("ShaderNodeMix")
    mid.data_type = "VECTOR"
    mid.location = (-255,-95)
    mid.inputs[0].default_value = .5
    for name,pin in (("A","Min"),("B","Max")):
        link(bounds.outputs[pin],next(v for v in mid.inputs if v.name==name and v.enabled))
    pos = nodes.new("GeometryNodeInputPosition")
    pos.location = (-235,115)
    radial = nodes.new("ShaderNodeVectorMath")
    radial.operation = "SUBTRACT"
    radial.location = (-40,5)
    link(pos.outputs[0],radial.inputs[0])
    link(next(v for v in mid.outputs if v.enabled),radial.inputs[1])
    store = nodes.new("GeometryNodeStoreNamedAttribute")
    store.domain,store.data_type = "POINT","FLOAT_VECTOR"
    store.location = (155,130)
    store.inputs["Name"].default_value = NORMAL
    link(geometry,store.inputs["Geometry"])
    link(radial.outputs[0],store.inputs["Value"])
    out = nodes.new("NodeGroupOutput")
    out.location = (380,130)
    link(store.outputs[0],out.inputs[0])
    return group


def wet_surface(material):
    nodes,link = material.node_tree.nodes,material.node_tree.links.new
    shader = next(n for n in nodes if n.type=="BSDF_PRINCIPLED")
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = NORMAL
    attr.location = (shader.location.x-620,shader.location.y-420)
    normal = nodes.new("ShaderNodeVectorTransform")
    normal.vector_type = "NORMAL"
    normal.convert_from,normal.convert_to = "OBJECT","WORLD"
    normal.location = (attr.location.x+220,attr.location.y)
    link(attr.outputs["Vector"],normal.inputs[0])
    link(normal.outputs[0],shader.inputs["Coat Normal"])
    shader.inputs["Specular IOR Level"].default_value = .075
    shader.inputs["Coat Weight"].default_value = 1.
    shader.inputs["Coat Roughness"].default_value = .085


def apply(work):
    eyes = [work.objects["Eye."+side] for side in ("R","L")]
    for eye in eyes:
        if not eye.data.get(MARKER):
            register_pupil(eye)
            eye.data[MARKER] = True
    iris = next(slot.material for slot in eyes[0].material_slots if "iris" in slot.name.lower())
    if not iris.get(MARKER):
        texture = next(n for n in iris.node_tree.nodes if n.type=="TEX_IMAGE"
                       and n.image and "radial iris" in n.image.name)
        stromal_pigment(texture.image)
        iris[MARKER] = True
    if not eyes[0].modifiers.get(NORMAL):
        group = coat_directions()
        for eye in eyes:
            eye.modifiers.new(NORMAL,"NODES").node_group = group
        materials = {s.material for eye in eyes for s in eye.material_slots}
        for material in materials:
            wet_surface(material)
    sclera = bpy.data.images["Portrait • scleral pigment"]
    if not sclera.get(MARKER):
        rgba = np.empty((sclera.size[1],sclera.size[0],4),dtype="f")
        sclera.pixels.foreach_get(rgba.ravel())
        # Restore the muted ivory of the registered sclera in the orbit's
        # shadow. Keep the existing peripheral pigment and small vessels.
        rgba[:,:,:3] *= (1.03,1.18,1.20)
        sclera.pixels.foreach_set(rgba.ravel())
        sclera.update()
        sclera.pack()
        sclera[MARKER] = True
    # Keep a bright, moving reflection at the scale of the pupil. The eye
    # light is linked only to the two globes in the assembled studio.
    light = work.objects["Eyes | Softbox"].data
    light.size,light.energy = .094,2.25
