"""Author the mid-scale skin folds in the head's neutral material coordinates."""
import bpy
import numpy as np

from facial_pose import smoothstep
from portrait_age_registration import FOREHEAD


MARKER = "1860s | Authored expression folds"
# Crop in the registered 512 x 724 frontal plane. A texel on this plate
# covers a quarter of a registration pixel in each direction.
LEFT, TOP, WIDTH, HEIGHT, SCALE = 107, 130, 298, 354, 4
HEIGHT_RANGE = .00080


def crease(field, controls, depth, width, phase):
    points = np.asarray(controls, dtype=float)
    span = np.ptp(points, axis=0)
    axis = int(span[1] > span[0])
    if points[0, axis] > points[-1, axis]:
        points = points[::-1]
    along, across = points[:, axis], points[:, 1-axis]
    if np.any(np.diff(along) <= 0):
        raise ValueError("A skin fold must advance along its length")
    slopes = np.gradient(across, along)
    origin = np.array((LEFT, TOP))
    low = np.maximum(0, np.floor((points.min(axis=0)-6*width-2-origin)*SCALE).astype(int))
    high = np.minimum((WIDTH*SCALE, HEIGHT*SCALE),
                      np.ceil((points.max(axis=0)+6*width+2-origin)*SCALE).astype(int))
    x, y = low
    right, bottom = high
    if right <= x or bottom <= y:
        return
    xx, yy = np.meshgrid(LEFT+(np.arange(x,right)+.5)/SCALE, TOP+(np.arange(y,bottom)+.5)/SCALE)
    a, b = (xx, yy) if axis == 0 else (yy, xx)
    i = np.clip(np.searchsorted(along, a)-1, 0, len(along)-2)
    step = along[i+1]-along[i]
    t = np.clip((a-along[i])/step, 0, 1)
    center = ((1+2*t)*(1-t)**2*across[i] + t*(1-t)**2*step*slopes[i]
              + (3-2*t)*t**2*across[i+1] + t**2*(t-1)*step*slopes[i+1])
    # The crease peters out into shorter, shallower stretches of skin.
    taper = min(13., .24*(along[-1]-along[0]))
    weight = smoothstep(0, taper, a-along[0])*smoothstep(0, taper, along[-1]-a)
    weight *= .70 + .21*np.sin(a/12+phase) + .09*np.sin(a/5.3-phase)
    center += width*(.31*np.sin(a/5.4+phase) + .12*np.sin(a/2.5-phase))
    slope = (1-t)*slopes[i]+t*slopes[i+1]
    normal = (b-center)/np.sqrt(1+slope*slope)
    radius = width*(.94+.10*np.sin(a/11-phase))
    groove = np.exp(-.5*(normal/radius)**2)
    shoulder = np.exp(-.5*((normal+1.9*radius)/(1.65*radius))**2)
    field[y:bottom, x:right] += depth*weight*(.36*shoulder-groove)


def tissue_noise(x, y, rng):
    """Quintic interpolation gives the height and slope continuous derivatives."""
    ix = np.floor(x).astype(np.int32)
    iy = np.floor(y).astype(np.int32)
    fx, fy = x-ix, y-iy
    sx = fx**3*(fx*(6*fx-15)+10)
    sy = fy**3*(fy*(6*fy-15)+10)
    ix -= ix.min()
    iy -= iy.min()
    lattice = rng.uniform(-1, 1, (iy.max()+2, ix.max()+2)).astype(np.float32)
    top = (1-sx)*lattice[iy,ix] + sx*lattice[iy,ix+1]
    bottom = (1-sx)*lattice[iy+1,ix] + sx*lattice[iy+1,ix+1]
    return (1-sy)*top + sy*bottom


def skin_grain(field):
    """Shallow rolling relief between the structural folds and individual pores."""
    rng = np.random.default_rng(1861)
    col, row = np.meshgrid(LEFT+(np.arange(WIDTH*SCALE)+.5)/SCALE,
                           TOP+(np.arange(HEIGHT*SCALE)+.5)/SCALE)
    u = np.abs(col-255.5)

    def oval(cu, cr, su, sr):
        return np.exp(-.5*(((u-cu)/su)**2 + ((row-cr)/sr)**2))

    # The grain follows one principal direction in each region and bends
    # gradually with the cheek. The smooth interpolation of tissue heights
    # gives an open network of softly rounded ridges instead of cut lines.
    drift_x = tissue_noise(col/14.3, row/15.7, rng)
    drift_y = tissue_noise(col/10.8, row/12.2, rng)
    x = col + 2.4*drift_x
    y = row + 2.0*drift_y
    slope = .31*np.tanh((col-255.5)/38)
    cheek = oval(75, 314, 28, 19) + .36*oval(55, 341, 18, 12)
    cheek *= smoothstep(288, 302, row) * smoothstep(25, 50, u)
    forehead = oval(0, 190, 76, 25)*(1-smoothstep(211, 227, row))
    chin = oval(0, 440, 36, 12)*smoothstep(421, 430, row)
    lids = oval(56, 292, 19, 5)*smoothstep(279, 285, row)
    temple = oval(103, 275, 12, 14)
    # Both sides have their own surface. Never mirror the actual height field.
    across = y + slope*(u-68) + .003*(u-64)**2
    cheek_grain = tissue_noise(x/5.3, across/2.5, rng)
    cheek_grain += .46*tissue_noise((x+.30*y)/3.2, (y-.32*x)/3.7, rng)
    forehead_grain = tissue_noise(x/6.4, (y-.0017*(u-15)**2)/2.8, rng)
    chin_grain = tissue_noise((x-.27*y)/3.4, (y+.15*x)/3.0, rng)
    chin_grain += .30*tissue_noise(x/1.82, y/1.95, rng)
    field += (.000109*cheek*cheek_grain + .000065*forehead*forehead_grain
              + .000077*chin*chin_grain + (.000035*lids + .000064*temple)*cheek_grain)


def relief_image():
    field = np.zeros((HEIGHT*SCALE, WIDTH*SCALE), dtype=np.float32)
    for i, guide in enumerate(FOREHEAD):
        crease(field, guide, (.00021,.00019,.00024,.00013,.00013)[i],
               (1.12,.91,1.10,.77,.71)[i], 1.8*i)
    crease(field, [(164,173),(187,168),(208,166),(220,167)], .000083,.71,2.1)
    crease(field, [(244,165),(269,163),(297,166),(315,171)], .000094,.82,.4)
    crease(field, [(164,201),(179,195),(194,191)], .000075,.62,3.8)
    crease(field, [(307,202),(326,205),(340,211)], .000074,.66,1.9)
    # Short oblique ends break the long frontalis folds near the temporal line.
    crease(field, [(147,201),(158,194),(167,190),(176,189)], .00010,.83,2.4)
    crease(field, [(327,184),(337,187),(345,192)], .000083,.86,1.3)
    crease(field, [(275,195),(283,194),(294,195)], .000073,.72,4.1)
    cheek_tracks(field)
    skin_grain(field)
    return pack_height(field)


def cheek_tracks(field, weights=None):
    """Draw all cheek lines, or the selected contributions to an existing atlas."""
    # The lower lid, malar pad and temple draw distinct curves. These
    # short paths branch in different directions and thin out laterally.
    tracks = (
        ([(25,220),(20,230),(16,238),(13,244)], .00015,1.12),
        ([(11,211),(10,222),(8,231),(6,235)], .000083,.89),
        ([(81,266),(91,265),(103,261),(115,257)], .00021,.99),
        ([(86,270),(94,271),(104,272),(119,268)], .00024,1.06),
        ([(87,274),(98,278),(110,283),(121,283)], .00024,1.05),
        ([(83,279),(92,284),(101,293),(111,303)], .00018,.96),
        ([(89,283),(100,288),(110,294),(119,296)], .00011,.85),
        ([(101,298),(105,305),(111,312)], .000085,.77),
        ([(27,281),(36,286),(48,293),(61,295),(75,291)], .00017,1.18),
        ([(67,295),(78,292),(85,287),(91,282)], .00011,.83),
        ([(38,294),(48,299),(58,300),(66,299)], .000080,.76),
        ([(51,294),(61,296),(70,294),(77,290)], .00012,.82),
        ([(73,295),(78,291),(86,286),(96,283)], .00013,.94),
        ([(91,281),(101,284),(112,290)], .000095,.82),
        ([(80,304),(90,299),(98,294),(102,292)], .00010,.89),
        ([(66,311),(75,306),(82,303)], .000085,.81),
        ([(61,322),(68,316),(73,312)], .000080,.87),
        ([(86,317),(93,310),(98,306)], .000060,.88),
        ([(55,341),(59,336),(65,331)], .000058,.86),
        ([(44,345),(48,353),(51,359)], .000076,.84),
        ([(31,329),(36,337),(40,345),(45,354),(48,365)], .00018,1.23),
    )
    for sign in (-1, 1):
        for i, (guide, depth, width) in enumerate(tracks):
            strength = 1. if weights is None else weights.get(i, 0.)
            if not strength:
                continue
            # Vary the ends across the two sides, retaining bilateral placement.
            points = [(255.5+sign*(u+.55*np.sin(r/8+sign)),
                       r+sign*.82*np.sin(u/16+i)) for u, r in guide]
            crease(field, points, depth*strength, width, i*1.7+sign)


def pack_height(field):
    image = bpy.data.images.new("Portrait | Sculpted expression lines",
                                width=WIDTH*SCALE, height=HEIGHT*SCALE,
                                alpha=False, float_buffer=True, is_data=True)
    image.colorspace_settings.name = "Non-Color"
    image.file_format = "OPEN_EXR"
    rgba = np.ones((*field.shape, 4), dtype=np.float32)
    rgba[:,:,:3] = .5 + field[::-1,:,None]/HEIGHT_RANGE
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    return image


def apply(work):
    skin = work.objects["Alexander II | Body"].material_slots[0].material
    if skin.get(MARKER):
        return
    nodes, links = skin.node_tree.nodes, skin.node_tree.links
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "Dry orbital skin"
    mapping = nodes.new("ShaderNodeMapping")
    mapping.label = "Registered face region"
    mapping.inputs["Scale"].default_value = (512/WIDTH, 724/HEIGHT, 1)
    mapping.inputs["Location"].default_value = (-LEFT/WIDTH, -(724-TOP-HEIGHT)/HEIGHT, 0)
    links.new(uv.outputs["UV"], mapping.inputs["Vector"])
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = relief_image()
    tex.extension, tex.interpolation = "EXTEND", "Cubic"
    links.new(mapping.outputs[0], tex.inputs[0])
    gate = nodes.new("ShaderNodeAttribute")
    gate.attribute_name = "Orbital skin facing"
    bump = nodes.new("ShaderNodeBump")
    bump.label = "Expression lines in the moving skin"
    bump.inputs["Distance"].default_value = HEIGHT_RANGE
    links.new(gate.outputs["Fac"], bump.inputs["Strength"])
    links.new(tex.outputs["Color"], bump.inputs["Height"])
    normal = shader.inputs["Normal"]
    if normal.is_linked:
        links.new(normal.links[0].from_socket, bump.inputs["Normal"])
    links.new(bump.outputs["Normal"], normal)
    for i, node in enumerate((uv, mapping, tex, gate, bump)):
        node.location = (shader.location.x-770+i*155, shader.location.y-560)
    skin[MARKER] = True
