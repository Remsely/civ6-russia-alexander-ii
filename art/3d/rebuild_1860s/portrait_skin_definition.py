"""Pigment and fine surface response in the portrait's material coordinates."""

import bpy
import numpy as np

from orbital_sculpt import fold
from portrait_materials import packed_map, smooth, texture_node


BODY = "Alexander II | Body"
REST = "PortraitRest"
REGIONS = "Portrait | Skin regions"
FINISH = "1860s | Skin pigment and microrelief"
BASE = (.604, .267, .157)


def pigment_chart():
    """Paint the broad complexion and the fine detail inside the vermilion."""
    resolution = 1536
    axis = (np.arange(resolution, dtype=np.float32) + .5) / resolution
    y, z = np.meshgrid((axis - .5) * .15, .81 + axis * .204)
    a = abs(y)
    rgb = np.broadcast_to(np.array(BASE, dtype=np.float32), (*y.shape, 3)).copy()

    def patch(cy, cz, sy, sz):
        return np.exp(-.5 * (((a - cy) / sy)**2 + ((z - cz) / sz)**2))

    def tint(mask, color):
        rgb[:] += mask[:, :, None] * (np.asarray(color, dtype=np.float32) - rgb)

    tint(.45 * patch(.032, .904, .014, .012), (.626, .208, .132))
    tint(.44 * patch(.003, .899, .010, .009), (.627, .205, .128))
    tint(.32 * patch(.011, .897, .005, .0045), (.585, .200, .122))
    tint(.25 * patch(.022, .915, .012, .0052), (.557, .237, .169))
    tint(.13 * patch(.017, .949, .024, .012), (.647, .295, .172))

    # The wet edge follows the fitted contact, retaining its color when shut.
    unit = .95 * .26291906834 / 724
    u = a / unit
    row = 362 - (z - 1 - .95 * (.88597154617 - 1)) / unit
    wet_line = fold(((26, 272), (35, 274), (53, 276), (66, 275.5), (78, 274), (89, 271)), u)
    wet_lid = (smooth(23, 31, u) * (1 - smooth(79, 90, u)) *
               np.exp(-.5 * ((row - wet_line) / 1.65)**2))
    inner_canthus = np.exp(-.5 * (((u - 32) / 3.1)**2 + ((row - 271) / 1.9)**2))
    # Register the diffuse undertone to points measured on the neutral skin
    # and traced back to its material coordinates. The broad band dissolves
    # into the cheek and stays clear of the red contact line.
    pad_center = fold(((.0118, .9168), (.0158, .9143), (.0205, .9137),
                       (.0251, .9142), (.0291, .9176), (.0322, .9198)), a)
    pad_span = smooth(.0085, .0135, a) * (1 - smooth(.027, .035, a))
    undertone = (pad_span * np.exp(-.5 * ((z - pad_center) / .0049)**2) *
                 (1 - np.maximum(wet_lid, inner_canthus)))
    rgb *= 1 + undertone[:, :, None] * np.array([.002, -.018, .073], dtype=np.float32)
    tint(.44 * wet_lid + .30 * inner_canthus, (.56, .153, .111))

    # The cusp, taper and short irregular striations follow the sculpted lip.
    seam = .87891 + .00035 * np.exp(-((a - .0075) / .0045)**2) - .00145 * (a / .018)**2
    span = np.clip(1 - (a / .0188)**2, 0, 1)
    top = seam + (.00255 + .00093 * np.exp(-((a - .0051) / .0029)**2)) * span**.81
    bottom = seam - .0039 * span**.73
    lip = (smooth(bottom - .00059, bottom + .00049, z) *
           (1 - smooth(top - .0003, top + .00038, z)) *
           (1 - smooth(.0166, .0195, a)))
    tint(lip, (.481, .158, .110))
    tint(lip * (1 - smooth(seam - .0012, seam + .00055, z)) * .52, (.555, .191, .141))
    rng = np.random.default_rng(1858)
    striae = np.zeros_like(z)
    offset = z - seam
    for center in np.linspace(-.016, .016, 23):
        track = center + rng.uniform(-.00055, .00055) + rng.uniform(-.26, .26) * offset + 30 * offset**2
        length = rng.uniform(.0007, .00155)
        level = rng.uniform(-.0028, -.0010) if rng.random() < .70 else rng.uniform(.0010, .0022)
        width = rng.uniform(.00012, .00024)
        amplitude = rng.uniform(.25, .81)
        striae += amplitude * np.exp(-.5 * (((y - track) / width)**2 + ((offset - level) / length)**2))
    striae = np.clip(striae, 0, 1)
    tint(lip * striae * .025, (.56, .202, .161))
    rough = .59 - .145 * lip - .035 * wet_lid - .046 * patch(.006, .900, .012, .010)
    relief = .5 - .36 * lip * striae
    protected = np.maximum(lip, .9 * wet_lid)
    return (
        packed_map("Portrait | Complexion pigment", rgb),
        packed_map("Portrait | Vermilion response", np.stack((rough, relief, protected), axis=-1)),
    )


def skin_regions(mesh):
    """Fields shared by the subdivided, animated skin at every playback frame."""
    rest = np.empty((len(mesh.vertices), 3), dtype=np.float32)
    mesh.attributes[REST].data.foreach_get("vector", rest.ravel())
    x, y, z = rest.T
    a = abs(y)

    def oval(center, radius):
        return np.exp(-.5 * sum(((value - c) / r)**2
                               for value, c, r in zip((x, a, z), center, radius)))

    nose = oval((.099, .007, .903), (.018, .011, .014))
    cheek = oval((.064, .035, .906), (.026, .016, .017))
    forehead = oval((.077, .012, .949), (.023, .030, .018))
    temple = oval((.047, .048, .932), (.023, .011, .015))
    lids = oval((.077, .020, .918), (.017, .014, .0052))
    lower_orbit = oval((.082, .022, .914), (.017, .014, .0043))
    chin = oval((.075, .011, .854), (.023, .019, .008))
    neck = smooth(.784, .835, z)
    # Fine, soft eyelid skin contrasts with the nose and medial cheek.
    pore = (.17 + .53 * nose + .32 * cheek + .22 * forehead) * (1 - .80 * lids) * neck
    grain = (.27 + .30 * cheek + .31 * forehead + .13 * temple +
             .28 * lower_orbit + .17 * chin) * (1 - .58 * lids) * neck
    exposed = (.12 + .66 * forehead + .73 * cheek + .29 * temple +
               .64 * chin) * (1 - .71 * lids) * neck
    values = np.column_stack((pore, grain, exposed))
    attr = mesh.attributes.get(REGIONS) or mesh.attributes.new(REGIONS, "FLOAT_VECTOR", "POINT")
    attr.data.foreach_set("vector", np.clip(values, 0, 1).astype("f").ravel())


def skin_layers(nodes, links, rest, regions, protection):
    """Generate continuous color, roughness and height, in portrait units."""
    tree = bpy.data.node_groups.new("Portrait | Skin pigment and microrelief", "ShaderNodeTree")
    group = nodes.new("ShaderNodeGroup")
    group.node_tree = tree
    group.label = "Skin in material coordinates"
    group.location = (-185, -300)
    group.width = 240
    for name, kind, value in (("Rest", "Vector", rest), ("Regions", "Vector", regions),
                              ("Protection", "Float", protection)):
        tree.interface.new_socket(name=name, in_out="INPUT", socket_type=f"NodeSocket{kind}")
        links.new(value, group.inputs[name])
    for name, kind in (("Pigment", "Color"), ("Height", "Float"), ("Roughness variation", "Float")):
        tree.interface.new_socket(name=name, in_out="OUTPUT", socket_type=f"NodeSocket{kind}")

    def node(kind, label, xy):
        new = tree.nodes.new(kind)
        new.label = label
        new.location = xy
        return new

    def connect(new, *inputs):
        for socket, source in zip(new.inputs, inputs):
            if isinstance(source, bpy.types.NodeSocket):
                tree.links.new(source, socket)
            else:
                socket.default_value = source

    def math(operation, label, xy, *values):
        new = node("ShaderNodeMath", label, xy)
        new.operation = operation
        connect(new, *values)
        return new.outputs[0]

    def remap(label, xy, value, low, high, start=0, end=1):
        new = node("ShaderNodeMapRange", label, xy)
        new.interpolation_type = "SMOOTHERSTEP"
        connect(new, value, low, high, start, end)
        return new.outputs[0]

    def noise(label, xy, vector, scale, detail, roughness=.5):
        new = node("ShaderNodeTexNoise", label, xy)
        new.inputs["Scale"].default_value = scale
        new.inputs["Detail"].default_value = detail
        new.inputs["Roughness"].default_value = roughness
        tree.links.new(vector, new.inputs["Vector"])
        return new.outputs["Fac"]

    def cell(label, xy, vector, scale):
        new = node("ShaderNodeTexVoronoi", label, xy)
        new.inputs["Scale"].default_value = scale
        tree.links.new(vector, new.inputs["Vector"])
        return new.outputs["Distance"]

    def color_mix(label, xy, factor, a, b, mode="MIX"):
        new = node("ShaderNodeMixRGB", label, xy)
        new.blend_type = mode
        connect(new, factor, a, b)
        return new.outputs[0]

    source = node("NodeGroupInput", "Continuous rest coordinates", (-1260, 250)).outputs
    result = node("NodeGroupOutput", "", (1050, 240))
    masks = node("ShaderNodeSeparateXYZ", "Pores · grain · weathered skin", (-1040, -1210))
    connect(masks, source["Regions"])
    open_skin = math("SUBTRACT", "Protect vermilion and wet eyelid edge", (-820, -1050),
                     1.0, source["Protection"])

    # Polarity changes independently of the light. The coarser colored
    # variations are exceptionally low contrast, including their dark tail.
    circulation = noise("Regional variation", (-1040, 1070), source["Rest"], 160, 2.3, .56)
    spread = remap("Soft pigment variation", (-820, 1070), circulation, .28, .73)
    color = color_mix("Natural variation in warmth", (-550, 1070), spread,
                      (1.018, .935, .909, 1), (.985, 1.051, 1.090, 1))
    tone = noise("Local variation in blood color", (-1040, 680), source["Rest"], 465, 1.7)
    tones = remap("Mottle the undertone", (-820, 680), tone, .30, .70)
    flush = color_mix("Warm and cool undertones", (-550, 680), tones,
                      (1.008, .961, .950, 1), (.995, 1.036, 1.055, 1))
    color = color_mix("Blend regional and local color", (-285, 865), 1.0, color, flush, "MULTIPLY")
    # Soft transitions between drier, lightly weathered skin and the
    # surrounding complexion are larger than the individual pore openings.
    # The same fields affect diffuse tone and the spread of reflected light.
    variation = noise("Wear across cheek, forehead and chin", (-1040, 285), source["Rest"], 332, 1.55, .55)
    dry = remap("Soft transitions across the skin", (-820, 285), variation, .25, .75)
    patina = color_mix("Diffuse tone of drier skin", (-550, 300), dry,
                       (.946, .946, .953, 1), (1.064, 1.050, 1.035, 1))
    color = color_mix("Weathered complexion", (145, 590), masks.outputs["Z"], color, patina, "MULTIPLY")
    color = color_mix("Protect red lip and lid margin", (430, 590), open_skin, (1, 1, 1, 1), color)

    # Short smooth-sided pores interrupt the fine relief. A second, slightly
    # elongated band gives forehead and cheek grain different from the nose.
    pores = cell("Pore openings", (-1040, -160), source["Rest"], 1960)
    pits = remap("Soft pore wall", (-810, -185), pores, .080, .34, -1, 0)
    clusters = noise("Pore size varies over the surface", (-1050, -470), source["Rest"], 595, 1.25)
    clusters = remap("Bound the variation in depth", (-810, -455), clusters, .23, .79, .29, 1)
    pits = math("MULTIPLY", "Individual pore depth", (-550, -185), pits, clusters)
    pits = math("MULTIPLY", "Pores fade across dry lids and neck", (-325, -185), pits, masks.outputs["X"])
    stretch = node("ShaderNodeVectorMath", "Grain stretches across the skin", (-1040, -910))
    stretch.operation = "MULTIPLY"
    connect(stretch, source["Rest"], (.80, .83, 1.32))
    grain = noise("Fine elastic relief", (-800, -750), stretch.outputs["Vector"], 735, 2.3, .56)
    grain = remap("Low profile ridges", (-560, -750), grain, .27, .73, -.39, .39)
    grain = math("MULTIPLY", "Grain stronger on temples and forehead", (-325, -690), grain, masks.outputs["Y"])
    height = math("ADD", "Material microrelief", (145, -185), pits, grain)
    height = math("MULTIPLY", "Keep fine relief outside wet margins", (420, -185), height, open_skin)

    rough = remap("Drier skin scatters the highlights", (-280, -415), dry, 0, 1, -.087, .13)
    rough = math("MULTIPLY", "Mix the local and surrounding sheen", (0, -415), rough, masks.outputs["Z"])
    rough = math("MULTIPLY", "Keep the vermilion response", (425, -415), rough, open_skin)
    connect(result, color, height, rough)
    return group


def apply(work):
    """Finish the assembled shared skin material, preserving its optical shader."""
    body = work.objects[BODY]
    material = body.material_slots[0].material
    if material.get(FINISH):
        return
    mesh = body.data
    uv_name = "Portrait • frontal pigments"
    if REST not in mesh.attributes or uv_name not in mesh.uv_layers:
        raise ValueError("The assembled portrait skin requires its rest coordinates and pigment UV")
    albedo, response = pigment_chart()
    skin_regions(mesh)
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = nodes["Principled BSDF"]
    output = nodes["Material Output"]
    for node in list(nodes):
        if node not in (shader, output):
            nodes.remove(node)

    def attribute(name, xy):
        node = nodes.new("ShaderNodeAttribute")
        node.attribute_name = name
        node.label = name
        node.location = xy
        return node.outputs

    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = uv_name
    uv.location = (-1200, 380)
    color, surface = (texture_node((nodes, links), image, uv) for image in (albedo, response))
    for node, y in ((color, 480), (surface, 135)):
        node.interpolation = "Cubic"
        node.location = (-1000, y)
    channels = nodes.new("ShaderNodeSeparateColor")
    channels.location = (-710, 155)
    links.new(surface.outputs["Color"], channels.inputs["Color"])
    facing = attribute("FacialPigment", (-975, -275))["Fac"]
    rest = attribute(REST, (-975, -525))["Vector"]
    regions = attribute(REGIONS, (-975, -785))["Vector"]
    protection = nodes.new("ShaderNodeMath")
    protection.operation = "MULTIPLY"
    protection.location = (-455, -360)
    links.new(facing, protection.inputs[0])
    links.new(channels.outputs["Blue"], protection.inputs[1])
    detail = skin_layers(nodes, links, rest, regions, protection.outputs[0]).outputs

    def mix(label, xy, base, surface, blend="MIX"):
        node = nodes.new("ShaderNodeMixRGB")
        node.label = label
        node.blend_type = blend
        node.location = xy
        links.new(facing, node.inputs[0])
        node.inputs[1].default_value = (*base, 1)
        links.new(surface, node.inputs[2])
        return node

    pigment = mix("Broad skin and vermilion color", (-460, 530), BASE, color.outputs["Color"])
    composite = nodes.new("ShaderNodeMixRGB")
    composite.label = "Complexion with natural pigment variation"
    composite.blend_type = "MULTIPLY"
    composite.location = (140, 540)
    composite.inputs[0].default_value = 1
    links.new(pigment.outputs[0], composite.inputs[1])
    links.new(detail["Pigment"], composite.inputs[2])
    links.new(composite.outputs[0], shader.inputs["Base Color"])

    roughness = mix("Skin and lip sheen", (-460, 185), (.59, .59, .59), channels.outputs["Red"])
    final_roughness = nodes.new("ShaderNodeMath")
    final_roughness.label = "Fine sheen variation"
    final_roughness.operation = "ADD"
    final_roughness.location = (140, 275)
    links.new(roughness.outputs[0], final_roughness.inputs[0])
    links.new(detail["Roughness variation"], final_roughness.inputs[1])
    links.new(final_roughness.outputs[0], shader.inputs["Roughness"])

    vermilion = nodes.new("ShaderNodeBump")
    vermilion.label = "Fine striae inside the vermilion"
    vermilion.location = (-145, 130)
    vermilion.inputs["Distance"].default_value = .00008
    links.new(facing, vermilion.inputs["Strength"])
    links.new(channels.outputs["Green"], vermilion.inputs["Height"])
    bump = nodes.new("ShaderNodeBump")
    bump.label = "Skin pores and fine grain"
    bump.location = (140, -60)
    bump.inputs["Distance"].default_value = .000066
    links.new(vermilion.outputs["Normal"], bump.inputs["Normal"])
    links.new(detail["Height"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    shader.location = (465, 480)
    output.location = (805, 480)
    material.diffuse_color = (*BASE, 1)
    material[FINISH] = True
