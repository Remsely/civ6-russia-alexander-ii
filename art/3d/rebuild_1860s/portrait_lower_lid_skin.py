"""Fit the fine skin folds and local complexion below the eyes to the lid sculpt."""
import bpy
import numpy as np

from facial_pose import smoothstep
from portrait_expression_lines import LEFT, TOP, SCALE, HEIGHT_RANGE, cheek_tracks, crease, tissue_noise
from portrait_infraorbital_volume import smooth_sections


MARKER = "1860s | Infraorbital skin"


def finish_dry_rolls(height):
    """Round the tarsal skin fold along each separately traced rest-space arc."""
    arcs = (
        ((175.71,182.23,188.65,194.57,199.23,205.72,214.10,220.90),
         (278.99,280.76,282.64,283.87,284.40,284.94,283.03,278.04)),
        ((285.59,294.08,301.72,311.90,321.34,333.85,343.96),
         (276.51,282.25,286.54,286.36,284.04,281.13,277.07)),
    )
    for side,(cols,rows) in zip(("R","L"),arcs):
        x0,x1 = int(cols[0])-5,int(cols[-1])+6
        y0,y1 = 265,313
        tile = height[(y0-TOP)*SCALE:(y1-TOP)*SCALE,(x0-LEFT)*SCALE:(x1-LEFT)*SCALE]
        x = x0+(np.arange(tile.shape[1])+.5)/SCALE
        y = y0+(np.arange(tile.shape[0])[:,None]+.5)/SCALE
        if side=="R":
            # Alternating grain ridges converged just below the main roll
            # on this cheek. Local fairing retains the ends of the wrinkles.
            knot = np.hypot((x-199.15)/12.1,(y-299.45)/6.7)
            blurred = smooth_sections(smooth_sections(tile,1.52*SCALE,1),1.67*SCALE,0)
            tile += .91*(1-smoothstep(.32,1.,knot))*(blurred-tile)

        curve = np.polynomial.Polynomial.fit(cols,rows,3)
        distance = (y-curve(x))/np.sqrt(1+curve.deriv()(x)**2)
        span = smoothstep(cols[0],cols[0]+8,x)*(1-smoothstep(cols[-1]-8,cols[-1],x))
        # A rounded bank above the crease catches light as the face turns.
        # Both it and the shallow groove die away before the eye corners.
        bank = np.exp(-.5*((distance+2.10)/2.30)**2)
        groove = np.exp(-.5*((distance-.63)/1.44)**2)
        roll = (.00019*bank-.000118*groove)*span*(1-smoothstep(5.5,8,abs(distance)))
        tile += roll/HEIGHT_RANGE


def register_detail(image):
    # Dry orbital skin is a rest UV. The old expression atlas sampled the
    # area as several long creases across the upper cheek. Keep its relief
    # outside the pad, and retain the independent high-frequency pore shader.
    width, height = image.size
    rgba = np.empty((height, width, 4), dtype=np.float32)
    image.pixels.foreach_get(rgba.ravel())
    pixels = rgba[::-1]
    fine = np.zeros((height, width), dtype=np.float32)
    retired = np.zeros_like(fine)
    # Remove the overlapping old lid/cheek paths by their authored height
    # contributions, leaving the underlying grain and the lateral fan intact.
    cheek_tracks(retired, {8:.84,9:.69,10:.48,11:.85,12:.72})
    # Short interruptions under the lid and the lateral turn of the cheek.
    # Coordinates are in the registered dry-skin UV, at original plate scale.
    for sign in (-1, 1):
        arcs = (
            (((38,278.7),(47,281.9),(54,282.7),(63,282.1)), .000095, .85),
            (((59,284.1),(67,282.8),(75,280.8),(80,278.3)), .000090, .85),
            (((72,292.0),(81,287.9),(89,283.9),(96,282.0)), .000052, .85),
            (((83,292.0),(89,289.0),(94,286.7)), .000034, .67),
        )
        for i, (path, depth, width_px) in enumerate(arcs):
            line = [(255.5+sign*u, r+sign*.40*np.sin(u/11+i)) for u, r in path]
            crease(fine,line,depth,width_px,sign+1.65*i)

    col = LEFT+(np.arange(width, dtype=np.float32)+.5)/SCALE
    row = TOP+(np.arange(height, dtype=np.float32)[:,None]+.5)/SCALE
    u = np.abs(col-255.5)
    rim = np.interp(u, (25,34,43,53,62,72,81,91),
                       (270.5,272.6,276.6,277.1,277.1,276.7,274.4,271.0))
    below = row-rim
    width_mask = smoothstep(19,33,u)*(1-smoothstep(82,106,u))
    zone = width_mask*smoothstep(.7,4.4,below)*(1-smoothstep(18,34,below))
    # Short, shallow changes in slope weave across the pad; their axes
    # gradually fan out towards the temple. They live solely in relief.
    # Work in the strip containing the eyes to keep atlas generation small.
    active = np.flatnonzero(np.any(zone>.00001,axis=1))
    strip = slice(active[0],active[-1]+1)
    span = below[strip] + .63*np.sin(col/6.4) + .0021*(u-55)**2
    rng = np.random.default_rng(5186)
    drift = tissue_noise(col/12.3,span/4.5,rng)
    grain = tissue_noise(col/5.6+.34*drift,span/1.53+.47*drift,rng)
    grain += .42*tissue_noise(col/3.15+span/8.3,span/2.1-.14*drift,rng)
    fine[strip] += .000041*grain
    relief = pixels[:,:,0]
    relief += zone*(fine-retired)/HEIGHT_RANGE
    finish_dry_rolls(relief)

    # A muted warm undertone spreads through the thin lid into the cheek.
    # It crosses the sculpted trough with a broad falloff. The directional
    # band of light and its attached shadow come from the surface normals.
    undertone = width_mask*smoothstep(.3,4.0,below)*np.exp(-.5*((below-5.0)/10.5)**2)
    undertone *= 1-smoothstep(21,34,below)
    tissue = tissue_noise(col/11.2,below[strip]/9.3,rng)
    tissue += .4*tissue_noise(col/4.5,below[strip]/4.9,rng)
    undertone[strip] *= .83+.14*tissue
    pixels[:,:,1] = undertone
    pixels[:,:,2] = width_mask*smoothstep(.5,2.5,below)*np.exp(-.5*((below-2.8)/3.2)**2)
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()


def apply(work):
    skin = work.objects["Alexander II | Body"].material_slots[0].material
    if skin.get(MARKER):
        return
    nodes, links = skin.node_tree.nodes, skin.node_tree.links
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bump = shader.inputs["Normal"].links[0].from_node
    tex = bump.inputs["Height"].links[0].from_node
    if tex.type != "TEX_IMAGE" or tex.image.name != "Portrait | Sculpted expression lines":
        raise ValueError("The registered expression relief must precede the lower-lid skin layer.")
    register_detail(tex.image)
    separate = nodes.new("ShaderNodeSeparateColor")
    separate.label = "Fold height, lower-lid pigment and sheen"
    separate.location = (tex.location.x+90,tex.location.y-290)
    links.new(tex.outputs["Color"], separate.inputs["Color"])
    links.new(separate.outputs["Red"], bump.inputs["Height"])

    def skin_mask(channel, name, offset):
        node = nodes.new("ShaderNodeMath")
        node.operation = "MULTIPLY"
        node.label = name
        node.location = (separate.location.x+190,separate.location.y+offset)
        links.new(separate.outputs[channel],node.inputs[0])
        links.new(bump.inputs["Strength"].links[0].from_socket,node.inputs[1])
        return node.outputs[0]

    tint = nodes.new("ShaderNodeMixRGB")
    tint.label = "Lower-lid complexion"
    tint.blend_type = "MULTIPLY"
    tint.location = (shader.location.x-197,shader.location.y+90)
    base = shader.inputs["Base Color"]
    links.new(base.links[0].from_socket,tint.inputs[1])
    tint.inputs[2].default_value = (.978,.865,.747,1)
    links.new(skin_mask("Green","Infraorbital pigment mask",0),tint.inputs[0])
    links.new(tint.outputs[0],base)

    rough = shader.inputs["Roughness"]
    sheen = nodes.new("ShaderNodeMath")
    sheen.label = "Dry lid near the wet margin"
    sheen.operation = "MULTIPLY_ADD"
    sheen.location = (shader.location.x-195,shader.location.y-205)
    links.new(skin_mask("Blue","Lid sheen mask",-180),sheen.inputs[0])
    sheen.inputs[1].default_value = -.036
    links.new(rough.links[0].from_socket,sheen.inputs[2])
    links.new(sheen.outputs[0],rough)
    skin[MARKER] = True
