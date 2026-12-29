"""Pigment and surface response on the neutral portrait, independent of light and pose."""
import bpy
import numpy as np
from pathlib import Path
from orbital_sculpt import fold


FRONT = Path(__file__).resolve().parents[3] / "art/source/alexander-ii-1860s/modeling/heads/front.png"


def smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def packed_map(name, rgb):
    height, width, _ = rgb.shape
    image = bpy.data.images.new(name, width=width, height=height, alpha=False)
    image.colorspace_settings.name = "Non-Color"
    rgba = np.ones((height, width, 4), dtype="f")
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    return image


def reference_skin(y, z):
    """Sample bare skin chroma and fine relief from the registered head sheet."""
    ref = bpy.data.images.load(str(FRONT), check_existing=False)
    try:
        w, h = ref.size
        pixels = np.empty(h*w*4, dtype="f")
        ref.pixels.foreach_get(pixels)
        linear = pixels.reshape(h,w,4)[:,:,:3]
        log = np.log(np.maximum(linear, .012))
        chroma = log - log.mean(axis=2, keepdims=True)
        # A broad local colour estimate removes the illumination and camera cast.
        local = np.zeros_like(chroma)
        for dy in (-7, 0, 7):
            for dx in (-7, 0, 7):
                local += np.roll(chroma, (dy, dx), (0, 1)) / 9
        unit = .95 * .26291906834 / h
        u = w/2 + y / unit
        v = h/2 - ((z-1)/.95 + 1-.88597154617) / (unit/.95)
        ix = np.clip(u.astype(int), 0, w-1)
        iy = np.clip(h-1-v.astype(int), 0, h-1)
        off = np.clip((chroma-local)[iy,ix], -.14, .14)
        # Recover the fine height gradient along the reference softbox direction.
        # Suppress broad illumination and frequencies unsupported by the picture.
        # The source is viewed upright here, so scanlines increase downwards.
        light = np.log(np.maximum(linear[::-1] @ np.array([.213,.715,.072]), .025))
        padding = 32
        light = np.pad(light, padding, mode="reflect")
        ky = 2*np.pi*np.fft.fftfreq(light.shape[0])[:,None]
        kx = 2*np.pi*np.fft.rfftfreq(light.shape[1])[None,:]
        freq = kx*kx+ky*ky
        directional = .50*kx+.86*ky
        band = np.exp(-.55*freq)*(1-np.exp(-22*freq))
        integrate = -1j*directional/(directional**2+.25*freq+.012)
        height = np.fft.irfft2(np.fft.rfft2(light)*band*integrate,s=light.shape)
        height = height[padding:-padding,padding:-padding]
        scale = np.percentile(np.abs(height[143:222,177:326]), 94)
        height = np.clip(height / max(scale,.01),-1.65,1.65)
        # Interpolate onto the denser model atlas to preserve smooth normals.
        fu=np.clip(u,0,w-1.001)
        fv=np.clip(v,0,h-1.001)
        x0,y0=fu.astype(int),fv.astype(int)
        s,t=fu-x0,fv-y0
        relief = ((1-s)*(1-t)*height[y0,x0]+s*(1-t)*height[y0,x0+1]
                  + (1-s)*t*height[y0+1,x0]+s*t*height[y0+1,x0+1])
        return off,relief
    finally:
        bpy.data.images.remove(ref)


def face_maps():
    q = (np.arange(1024) + .5) / 1024
    y, z = np.meshgrid((q - .5) * .15, .81 + q * .204)
    a = abs(y)
    skin = np.array([.602, .265, .149])
    rgb = np.broadcast_to(skin, (1024, 1024, 3)).copy()
    def patch(cy, cz, sy, sz):
        return np.exp(-.5 * (((a - cy) / sy) ** 2 + ((z - cz) / sz) ** 2))
    def tint(mask, color):
        rgb[:] += mask[:, :, None] * (np.array(color) - rgb)
    tint(.47 * patch(.032, .899, .0125, .014), (.595, .192, .122))
    tint(.54 * patch(.004, .899, .0082, .0085), (.598, .205, .129))
    tint(.45 * patch(.020, .916, .0098, .0036), (.449, .172, .124))
    unit = .95*.26291906834/724
    u = a/unit
    row = 362-(z-1-.95*(.88597154617-1))/unit
    wet_line = fold(((26,272),(35,274),(53,276),(66,275.5),(78,274),(89,271)),u)
    lid_edge = smooth(23,31,u)*(1-smooth(79,90,u))*np.exp(-.5*((row-wet_line)/1.65)**2)
    canthus = np.exp(-.5*(((u-32)/3.1)**2+((row-271)/1.9)**2))
    tint(.44*lid_edge+.30*canthus,(.56,.153,.111))
    tint(.17 * patch(.017, .945, .019, .008), (.49, .282, .190))
    bare = np.maximum.reduce([patch(.003,.951,.023,.013), patch(.031,.906,.010,.010),
                              patch(.005,.853,.011,.006)])
    bare = np.maximum(bare, .9*patch(.021,.914,.014,.0068))
    chroma,referenced_relief = reference_skin(y,z)
    rgb *= np.exp(1.55 * bare[:,:,None] * chroma)
    # Sun-exposed cheekbones and nose have scattered individual pigment
    # marks. Make small, irregular islands without darkening their surrounds.
    stained = np.zeros_like(z)
    rng = np.random.default_rng(1864)
    for cy, cz, sy, sz, count in ((.031,.907,.008,.007,100),(.004,.904,.003,.009,45),
                                   (.017,.948,.012,.007,45)):
        for _ in range(count):
            yy, zz = rng.normal(cy, sy) * rng.choice((-1,1)), rng.normal(cz, sz)
            radius = rng.uniform(.00012,.00042)
            x0,x1=np.searchsorted(y[0], (yy-4*radius,yy+4*radius))
            y0,y1=np.searchsorted(z[:,0], (zz-4*radius,zz+4*radius))
            sl=np.s_[y0:y1,x0:x1]
            stained[sl] += rng.uniform(.12,.48)*np.exp(-.5 * (
                ((y[sl]-yy)/radius)**2 + ((z[sl]-zz)/(radius*.76))**2))
    tint(np.minimum(stained,.58)*bare, (.34,.136,.063))
    # The wet line follows the model's measured lip contact. Vermilion tapers
    # into the commissures and forms a shallow Cupid's bow above the philtrum.
    line = .87891 + .00035*np.exp(-((a-.0075)/.0045)**2) - .00145*(a/.018)**2
    span = np.clip(1 - (a / .0188) ** 2, 0, 1)
    top = line + (.00255 + .00093*np.exp(-((a-.0051)/.0029)**2)) * span**.81
    bottom = line - .0039 * span**.73
    lip = smooth(bottom-.00059, bottom+.00049, z) * (1-smooth(top-.0003, top+.00038, z))
    lip *= 1 - smooth(.0166, .0195, a)
    tint(lip, (.465, .158, .110))
    tint(lip * (1-smooth(line-.0012, line+.00055, z)) * .52, (.531, .191, .141))
    # Commissures and the wet contact line stay soft. Short creases terminate
    # inside the vermilion and vary in angle, depth, spacing and length.
    rng = np.random.default_rng(1858)
    fine = np.zeros_like(z)
    for centre in np.linspace(-.016,.016,23):
        off = z-line
        track = centre+rng.uniform(-.00055,.00055)+rng.uniform(-.26,.26)*off+30*off**2
        length = rng.uniform(.0007,.00155)
        level = rng.uniform(-.0028,-.0010) if rng.random()<.70 else rng.uniform(.0010,.0022)
        fine += rng.uniform(.25,.81)*np.exp(-.5*(((y-track)/rng.uniform(.00012,.00024))**2+
                                                   ((off-level)/length)**2))
    fine = np.clip(fine,0,1)
    tint(lip * fine * .025, (.56, .202, .161))
    roughness = .59 - .145 * lip - .052 * patch(.006, .900, .012, .010)
    relief = np.full_like(z, .5)
    for index, height in enumerate((.9448, .9501, .9557, .9614)):
        across = np.exp(-.5*(a/(.030 - .001*index))**4)
        line_z = height + .0012*np.cos(y*135 + .2*index) + .00032*np.sin(y*480 + index)
        relief -= (.29 - .034*index) * across * np.exp(-.5*((z-line_z)/.00052)**2)
    # Shallow fans originate at the outer orbital rim; puckered grooves at
    # the temples fade before the hairline. The eye opening is outside them.
    distance = a - .0307
    fans = smooth(-.0006, .0024, distance) * (1-smooth(.009, .016, distance))
    for angle in (-.54, -.22, .15):
        crease = .9237 + angle*distance + .00042*np.sin(distance*240)
        relief -= .23 * fans * np.exp(-.5*((z-crease)/.00040)**2)
    # Short creases in the lower pad and at its outer corner follow the
    # recorded landmark pixels. Their height affects the surface normal only.
    bag = fold(((22,275),(31,282),(45,288),(59,291),(71,290),(80,286),
                (88,280),(96,278),(106,280),(113,281)), u)
    orbital = smooth(22,37,u)*(1-smooth(79,101,u))
    relief -= .28*orbital*np.exp(-.5*((row-bag+1.4)/1.10)**2)
    relief -= .23*orbital*np.exp(-.5*((row-bag+6.2+.8*np.sin(u*.09))/1.08)**2)
    for j in range(5):
        track = 286+j*1.6+.012*(u-73)**2-.46*(u-73)+.37*np.sin(u*.19+j)
        amp = smooth(58+j*2,70+j*2,u)*(1-smooth(90+j*2,110+j*2,u))
        relief -= (.17-.016*j)*amp*np.exp(-.5*((row-track)/(.95+.08*j))**2)
    nose_fold = .0106 + .29*(.899-z) + .0014*np.sin((.899-z)*100)
    nasolabial = smooth(.878,.885,z) * (1-smooth(.897,.901,z))
    relief -= .23 * nasolabial * np.exp(-.5*((a-nose_fold)/.00068)**2)
    relief -= .045 * lip * fine
    # Only transfer the exposed skin inside the hairline, cheek, nasal bridge
    # and chin. The eyelid aperture, brow hairs, nostrils and mouth stay clear.
    def island(cu,cv,wu,hv):
        return 1-smooth(.70,1.0,np.sqrt(((u-cu)/wu)**2+((row-cv)/hv)**2))
    skin_area = np.maximum.reduce((island(0,183,117,65),island(84,319,45,46),
                                   island(0,301,19,40),island(0,449,59,29),
                                   island(58,290,32,11),island(103,284,22,17)))
    relief += .21*skin_area*referenced_relief
    return skin, packed_map("Portrait • skin and vermilion", rgb), packed_map(
        "Portrait • surface response", np.stack([roughness, relief, np.zeros_like(z)], axis=2))


def cage(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    levels = [(m, m.levels) for m in obj.modifiers if m.type in {"SUBSURF", "MULTIRES"}]
    try:
        for m, _ in levels:
            m.levels = 0
        bpy.context.view_layer.update()
        mesh = obj.evaluated_get(graph).data
        xyz = np.empty(len(mesh.vertices)*3, dtype="f")
        mesh.vertices.foreach_get("co", xyz)
        if len(mesh.vertices) != len(obj.data.vertices):
            raise ValueError(f"Unexpected neutral cage size on {obj.name}")
        return xyz.reshape(-1, 3)
    finally:
        for m, count in levels:
            m.levels = count
        bpy.context.view_layer.update()


def add_uv(mesh, name, vertex_uv):
    previous = mesh.uv_layers.active
    layer = mesh.uv_layers.new(name=name)
    indices = np.empty(len(mesh.loops), dtype="i")
    mesh.loops.foreach_get("vertex_index", indices)
    layer.uv.foreach_set("vector", np.asarray(vertex_uv[indices], dtype="f").ravel())
    if previous:
        mesh.uv_layers.active = previous
        previous.active_render = True


def texture_node(nodes, tex, uv):
    material, links = nodes
    obj = material.new("ShaderNodeTexImage")
    obj.image = tex
    obj.extension = "EXTEND"
    links.new(uv.outputs["UV"], obj.inputs["Vector"])
    return obj


def skin_material(body):
    xyz = cage(body)
    mesh = body.data
    add_uv(mesh, "Portrait • frontal pigments", np.column_stack((.5 + xyz[:, 1]/.15, (xyz[:, 2]-.81)/.204)))
    rest = mesh.attributes.new("PortraitRest", "FLOAT_VECTOR", "POINT")
    rest.data.foreach_set("vector", xyz.ravel())
    weight = mesh.attributes.new("FacialPigment", "FLOAT", "POINT")
    weight.data.foreach_set("value", np.asarray(smooth(.048, .074, xyz[:, 0])
        * smooth(.825, .845, xyz[:, 2]), dtype="f"))

    base, albedo, rough = face_maps()
    mat = bpy.data.materials.new("Portrait | Complexion")
    mat.diffuse_color = (*base, 1)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes.get("Principled BSDF")
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "Portrait • frontal pigments"
    face = texture_node((nodes, links), albedo, uv)
    roughness = texture_node((nodes, links), rough, uv)
    mask = nodes.new("ShaderNodeAttribute")
    mask.attribute_name = "FacialPigment"
    mix = nodes.new("ShaderNodeMixRGB")
    mix.inputs[1].default_value = (*base, 1)
    links.new(mask.outputs["Fac"], mix.inputs[0])
    links.new(face.outputs["Color"], mix.inputs[2])
    rest_node = nodes.new("ShaderNodeAttribute")
    rest_node.attribute_name = "PortraitRest"
    def noise(scale, detail):
        node = nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        links.new(rest_node.outputs["Vector"], node.inputs["Vector"])
        return node.outputs["Fac"]
    speckle = nodes.new("ShaderNodeMixRGB")
    speckle.blend_type = "OVERLAY"
    speckle.inputs[0].default_value = .18
    links.new(mix.outputs[0], speckle.inputs[1])
    links.new(noise(235, 2), speckle.inputs[2])
    links.new(speckle.outputs[0], shader.inputs["Base Color"])
    channels = nodes.new("ShaderNodeSeparateColor")
    links.new(roughness.outputs["Color"], channels.inputs["Color"])
    gloss_mix = nodes.new("ShaderNodeMixRGB")
    gloss_mix.inputs[1].default_value = (.58, .58, .58, 1)
    links.new(mask.outputs["Fac"], gloss_mix.inputs[0])
    links.new(channels.outputs["Red"], gloss_mix.inputs[2])
    links.new(gloss_mix.outputs[0], shader.inputs["Roughness"])
    wrinkle = nodes.new("ShaderNodeBump")
    wrinkle.inputs["Distance"].default_value = .00077
    links.new(mask.outputs["Fac"], wrinkle.inputs["Strength"])
    links.new(channels.outputs["Green"], wrinkle.inputs["Height"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .25
    bump.inputs["Distance"].default_value = .000087
    links.new(noise(1130, 2.5), bump.inputs["Height"])
    links.new(wrinkle.outputs["Normal"], bump.inputs["Normal"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    shader.inputs["Specular IOR Level"].default_value = .29
    shader.inputs["Subsurface Weight"].default_value = .050
    shader.inputs["Subsurface Scale"].default_value = .00065
    # Keep the node graph readable for subsequent painting in Blender.
    for node, xy in ((uv, (-880, 300)), (face,(-640, 320)), (roughness, (-400, -180)),
                     (mask,(-660, 540)), (mix,(-380, 350)), (rest_node,(-900,-380)),
                     (speckle,(-130,350)), (channels,(-110,-130)), (gloss_mix,(80,80)),
                     (wrinkle,(95,-180)), (bump,(330,-220)), (shader,(590,180))):
        node.location = xy
    for i, tex in enumerate(n for n in nodes if n.type == "TEX_NOISE"):
        tex.location = (-650, -270 - i*300)
    nodes.get("Material Output").location = (900, 180)
    mesh.materials[0] = mat


def sclera_texture(eye, xyz, material):
    uv_name = "Scleral pigment"
    sign = -1 if eye.name == "Eye.L" else 1
    add_uv(eye.data, uv_name, .5 + xyz[:,1:]*[sign,1]/.020)
    if any(n.type == "UVMAP" and n.uv_map == uv_name for n in material.node_tree.nodes):
        return
    u = (np.arange(256)+.5)/128-1
    y,z = np.meshgrid(u,u)
    radial = np.hypot(y,z)
    nasal = smooth(.38,.82,y)*(1-smooth(.22,.67,abs(z)))
    peripheral = .26*smooth(.42,.88,radial) + .40*nasal
    white = np.array([.57,.48,.409])
    rgb = white+peripheral[:,:,None]*(np.array([.49,.235,.168])-white)
    for j in range(5):
        vein = -.30+j*.129+.043*np.sin(10*y+1.9*j)+.030*np.sin(17*y+j)
        line = np.exp(-.5*((z-vein)/.012)**2)*smooth(.48,.84,abs(y))
        rgb += .13*line[:,:,None]*(np.array([.45,.184,.152])-rgb)
    atlas = packed_map("Portrait • scleral pigment",rgb)
    nodes,links = material.node_tree.nodes,material.node_tree.links
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = uv_name
    texture = texture_node((nodes,links),atlas,uv)
    uv.location,texture.location = (-640,140),(-420,140)
    links.new(texture.outputs["Color"],nodes["Principled BSDF"].inputs["Base Color"])


def iris_material(eye):
    xyz = cage(eye)
    iris = next(s.material for s in eye.material_slots if "iris" in s.name.lower())
    ring_ids = {i for p in eye.data.polygons if "limbal" in eye.material_slots[p.material_index].name.lower()
                for i in p.vertices}
    radius = float(np.max(np.linalg.norm(xyz[list(ring_ids), 1:], axis=1)))
    add_uv(eye.data, "Iris disk", .5 + xyz[:, 1:] / (2 * radius))
    name = "Portrait | Grey hazel iris"
    material = bpy.data.materials.get(name)
    if material is None:
        material = iris.copy()
        material.name = name
        u = (np.arange(384) + .5)/192 - 1
        yy, zz = np.meshgrid(u, u)
        r = np.sqrt(yy**2 + zz**2)
        a = np.arctan2(zz, yy)
        phase = a + .022*np.sin(6*a + 4*r) + .017*np.cos(9*a - 6*r)
        fibers = (.38*np.cos(88*phase) + .29*np.sin(53*phase + 4*r)
                  + .21*np.sin(145*phase - 6*r) + .12*np.cos(31*phase + 11*r))
        base = np.array([.095, .153, .147])
        rgb = base[None, None, :] * (1 + .56*fibers[:, :, None])
        golden = .43 * np.exp(-((r - .47 - .022*np.sin(11*a)) / .12)**2)
        rgb += (np.array([.19, .14, .077]) - rgb) * golden[:, :, None]
        rgb *= (1 - .42*smooth(.78, .98, r))[:, :, None]
        atlas = packed_map("Portrait • radial iris", rgb)
        nodes, links = material.node_tree.nodes, material.node_tree.links
        uv = nodes.new("ShaderNodeUVMap")
        uv.uv_map = "Iris disk"
        image = texture_node((nodes,links), atlas, uv)
        uv.location, image.location = (-620,130), (-390,130)
        links.new(image.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
    for slot in eye.material_slots:
        if slot.material == iris:
            slot.material = material
        shader = slot.material.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Coat Weight"].default_value = .68
        shader.inputs["Coat Roughness"].default_value = .065
        shader.inputs["Coat IOR"].default_value = 1.376
        if "sclera" in slot.name.lower():
            color = (.525, .447, .398, 1)
            shader.inputs["Base Color"].default_value = color
            shader.inputs["Roughness"].default_value = .30
            slot.material.diffuse_color = color
            sclera_texture(eye,xyz,slot.material)


def build(scene):
    skin_material(scene.objects["Alexander II | Body"])
    for name in ("Eye.L", "Eye.R"):
        iris_material(scene.objects[name])


def match_hair_in_studio():
    # Sampled forehead, crown, moustache and chops in the registered portrait.
    # Hair fibres self-shadow strongly in a dense groom; the visible average
    # colour is considerably darker than the material swatches in the library.
    groups = (("Scalp", (2.45,2.37,2.18)), ("Whiskers",(2.60,2.42,2.23)), ("Brows",(1.38,1.28,1.18)))
    seen = set()
    for name, correction in groups:
        for obj in bpy.data.collections[name].all_objects:
            for slot in obj.material_slots:
                mat = slot.material
                if mat is None or mat in seen:
                    continue
                seen.add(mat)
                shader = mat.node_tree.nodes.get("Principled BSDF")
                color = shader.inputs["Base Color"].default_value
                rgb = tuple(min(.92,color[i]*correction[i]) for i in range(3))
                shader.inputs["Base Color"].default_value = (*rgb,1)
                mat.diffuse_color = (*rgb,1)
