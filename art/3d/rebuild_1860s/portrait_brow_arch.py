"""Round the outer supraorbital margin and drape the eyebrow over its crest."""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import STERN, bind_roots, connect, coordinates, root_motion, skin_surface, smoothstep
from portrait_brow_finish import NAMES
from portrait_eye_registration import FRONT_Z, MODIFIER, PIXEL, brow_surface
from portrait_groom_registration import write_offset
from portrait_motion_review import positions


MARKER = "1860s | Descending supraorbital arch"
POSES = ((0, 0), (1, 0), (0, 1), (.5, 0), (0, .5), (1, 1))


def arch(points):
    x, y, z = points.T
    u = abs(y) / PIXEL
    row = 362 - (z - FRONT_Z) / PIXEL
    # Broad origin on the frontal bone, apex above the outer iris, then
    # a hooked descent outside the canthus visible in both profile plates.
    crest = 241.6 + .0028 * (u - 60) ** 2 + .014 * np.maximum(u - 76, 0) ** 2
    d = row - crest
    support = smoothstep(15, 40, u) * (1 - smoothstep(102, 128, u)) * smoothstep(.047, .074, x)
    # Fade before the upper tarsal margin; the temporal buttress continues
    # lower outside the aperture. An asymmetric cross-section forms the lip.
    support *= 1 - smoothstep(251 + .7 * np.maximum(u - 84, 0),
                              257 + .7 * np.maximum(u - 84, 0), row)
    crest_volume = np.exp(-.5 * (d / np.where(d < 0, 17.0, 10.5)) ** 2)
    lateral = np.exp(-.5 * ((u - 91) / 21) ** 2)
    forward = (.0006 + .00135 * smoothstep(39, 70, u) + .00160 * lateral) * crest_volume
    outward = .00225 * lateral * crest_volume
    down = -.00100 * lateral * np.exp(-.5 * ((d - 2) / 7.0) ** 2)
    out = support[:, None] * np.column_stack((forward, np.sign(y) * outward, down))
    # Round the glabellar transition and the oblique lower bank beneath the
    # orbital rim. This face rolls in different directions at the inner and
    # outer brow; one uniform extrusion casts a straight shadow across it.
    glabella = np.exp(-.5 * ((u - 17) / 13) ** 2 - .5 * ((row - 234) / 12) ** 2)
    near = np.exp(-.5 * ((u - 39) / 19) ** 2)
    upper = np.exp(-.5 * ((row - (240 + .0015 * (u - 45) ** 2)) / 7) ** 2)
    bank_row = 254.4 + .0032 * (u - 57) ** 2 + .012 * np.maximum(u - 78, 0) ** 2
    bank = np.exp(-.5 * ((row - bank_row) / 5.8) ** 2)
    bank *= smoothstep(23, 38, u) * (1 - smoothstep(92, 112, u))
    # The ascending end of the outer upper-eyelid crease blends into the
    # temple. Fill the short notch beyond the lid margin, keeping the canthus.
    corner = np.exp(-.5 * ((u - 99) / 8) ** 2 - .5 * ((row - 269) / 4.7) ** 2)
    out[:, 0] += smoothstep(.073, .085, x) * (.00072 * glabella - .00105 * near * upper)
    bank *= 1 - smoothstep(253, 259, row) * (1 - smoothstep(88, 101, u))
    out[:, 0] += smoothstep(.076, .085, x) * .00195 * bank
    out[:, 0] += smoothstep(.060, .073, x) * .00115 * corner * smoothstep(87, 96, u)
    # The wet margins touch behind the forward orbital shelf. Keep their
    # registered separation as the upper lid sweeps over the globe.
    out[:, 0] *= 1 - smoothstep(246, 252, row) * (1 - smoothstep(.086, .091, x))
    return out


def fit_targets(body, work, faces, before=None):
    tree = brow_surface(skin_surface(body), faces)
    result = {}
    graph = bpy.context.evaluated_depsgraph_get()
    for name in NAMES:
        p = positions(work.objects[name], graph)[0]
        target = p.copy()
        if before is not None:
            original, clearance = before[name]
            # Keep the width of the inner tuft. The tail moves outward and
            # turns down over the brow's lateral, posterior-facing plane.
            u = abs(original[:, 1]) / PIXEL
            k = smoothstep(55, 99, u)
            target[:, 1] = original[:, 1] + np.sign(original[:, 1]) * .00075 * k
            target[:, 2] = original[:, 2] - .00155 * k
        depth = []
        for point in target:
            hit = tree.ray_cast(Vector((.16, point[1], point[2])), Vector((-1, 0, 0)), .13)[0]
            if hit is None:
                raise ValueError(f"Missing skin beneath {name}")
            depth.append(hit.x)
        if before is None:
            result[name] = (p, p[:, 0] - depth)
        else:
            target[:, 0] = depth + clearance
            result[name] = target - p
    return result


PROFILE = "Portrait | Superciliary sweep"
GRID = "1860s | Intermediate orbital root binding"
COMB = "1860s | Temporal brow sweep over the smooth rim"


def profile_field(points):
    """Turn the temple backward while lifting the central bony crest."""
    x, y, z = points.T
    u = abs(y) / PIXEL
    row = 362 - (z - FRONT_Z) / PIXEL
    left = np.interp(u, (16,21,28,39,52,66,79,92,101,108,118),
                     (253,251,244,239,236,235,236,241,246,252,256))
    right = np.interp(u, (15,18,25,34,45,57,70,83,94,103,108,116),
                      (253,251,245,240,237,236,236,238,244,252,258,260))
    crest = 246.5 + 3.4 * np.exp(-.5 * ((u-35)/13)**2)
    gate = smoothstep(10,23,u) * (1-smoothstep(107,125,u)) * smoothstep(.049,.069,x)
    field = -.20 * arch(points)
    field[:, 0] -= np.where(y<0, .010, .0045) * gate * smoothstep(20,84,u) * np.exp(-.5*((row-245)/20)**2)
    field[:, 2] += (crest-np.where(y>0,left,right)) * PIXEL * gate * smoothstep(195,230,row) * (
        1-smoothstep(246,265+.28*np.maximum(u-76,0),row))
    return field


def profile_fibers(p, side):
    # Recomb the medial tuft onto its oblique slope. The outer hairs turn
    # down in front and backwards in profile along the temporal margin.
    target = p.copy()
    u = abs(p[:, 1]) / PIXEL
    ease = smoothstep(55, 100, u)
    target[:, 1] -= np.sign(p[:, 1]) * .18 * .00075 * ease
    target[:, 2] += .18 * .00155 * ease
    u = abs(target[:, 1]) / PIXEL
    target[:, 1] -= np.sign(p[:, 1]) * PIXEL * (5 if side == "R" else 2.5) * smoothstep(46,111,u)
    def bell(center, spread):
        return np.exp(-.5*((u-center)/spread)**2)
    if side == "R":
        row = 361.5 - (target[:, 2]-FRONT_Z)/PIXEL
        mid = np.interp(u, (15,28,46,65,81,95,108,119), (254,250,245,243,244,249,256,260))
        shift = (-3*bell(33,18) - 2.3*bell(72,22) + .47*np.maximum(u-99,0)
                 - 2.6*smoothstep(-1,4,row-mid)*bell(54,27) + 4.3*bell(67,17)
                 + 2.7*bell(85,13) + 3.2*smoothstep(98,110,u) + 1.5*bell(74,21)
                 - 2.65*bell(90,13) - 3.6*smoothstep(92,108,u))
    else:
        shift = 2*bell(51,22) - 2*smoothstep(74,99,u)
    target[:, 2] -= PIXEL*shift
    return target


def comb_temporal_fibers(points, skin):
    """Turn the upper row of the right eyebrow along the temporal skin plane."""
    u = abs(points[:,1]) / PIXEL
    row = 361.5 - (points[:,2]-FRONT_Z) / PIXEL
    profile = 255.5 + (points[:,0]-.044) / (.245332718/724)
    middle = np.interp(u, (60,70,80,90,100,110), (243,243,244,247,252,257))
    fringe = .65 + .35*smoothstep(-.5,3,middle-row)
    turn = 6*PIXEL*smoothstep(72,100,u)*fringe
    rise = np.interp(profile, (316,331,344,359,373,385,396,407),
                     (0,5,8.4,7.8,5.6,2.3,0,0))
    rise *= .97*PIXEL*smoothstep(70,91,u)*fringe
    ray = Vector((-1,0,0))
    for i in np.flatnonzero((turn>0)|(rise>0)):
        p = points[i]
        old = skin.ray_cast(Vector((.16,*p[1:])),ray,.13)[0]
        p[1] -= turn[i]
        p[2] += rise[i]
        new = skin.ray_cast(Vector((.16,*p[1:])),ray,.13)[0]
        if old is None or new is None:
            raise ValueError("Right temporal brow lies outside the registered skin surface")
        p[0] += new.x-old.x

def seat_temporal_row(work):
    """Upgrade the previously fitted smooth rim without changing skin geometry."""
    body = work.objects["Alexander II | Body"]
    if body.get(COMB):
        return
    if not body.modifiers.get(PROFILE):
        raise ValueError("Fit the smooth orbital arch before seating its temporal strands")
    window = bpy.context.window
    scene, frame = window.scene, work.frame_current
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    level = sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        surface = brow_surface(*skin_surface(body, triangles=True))
        obj = work.objects[NAMES[1]]
        original = positions(obj, bpy.context.evaluated_depsgraph_get())[0]
        target = original.copy()
        comb_temporal_fibers(target, surface)
        write_offset(obj, target-original)
        body[COMB] = True
        for key in (ROOT_BINDING, GRID):
            if key in body:
                del body[key]
    finally:
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()

def attach_profile_fields(body, offsets):
    """Select the field measured for the current subdivision level."""
    group = bpy.data.node_groups.new(PROFILE, "GeometryNodeTree")
    for direction in ("INPUT", "OUTPUT"):
        group.interface.new_socket(name="Geometry", in_out=direction, socket_type="NodeSocketGeometry")
    nodes, link = group.nodes, group.links.new
    source = nodes.new("NodeGroupInput").outputs["Geometry"]
    output = nodes.new("NodeGroupOutput")
    size = nodes.new("GeometryNodeAttributeDomainSize")
    link(source, size.inputs["Geometry"])
    index = nodes.new("GeometryNodeInputIndex")
    xyz = nodes.new("GeometryNodeInputPosition")
    current = source
    for level, field in offsets.items():
        label = f"{PROFILE} L{level}"
        mesh = bpy.data.meshes.new(label)
        mesh.vertices.add(len(field))
        mesh.vertices.foreach_set("co", field.astype("f").ravel())
        mesh.update()
        table = bpy.data.objects.new(label, mesh)
        lookup = nodes.new("GeometryNodeObjectInfo")
        lookup.inputs["Object"].default_value = table
        sample = nodes.new("GeometryNodeSampleIndex")
        sample.data_type = "FLOAT_VECTOR"
        sample.domain = "POINT"
        link(lookup.outputs["Geometry"], sample.inputs["Geometry"])
        link(xyz.outputs[0], sample.inputs["Value"])
        link(index.outputs[0], sample.inputs["Index"])
        valid = nodes.new("FunctionNodeCompare")
        valid.data_type, valid.operation = "INT", "EQUAL"
        pins = {i.name: i for i in valid.inputs if i.enabled}
        link(size.outputs["Point Count"], pins["A"])
        pins["B"].default_value = len(field)
        move = nodes.new("GeometryNodeSetPosition")
        link(current, move.inputs["Geometry"])
        link(valid.outputs[0], move.inputs["Selection"])
        link(sample.outputs["Value"], move.inputs["Offset"])
        current = move.outputs["Geometry"]
    link(current, output.inputs["Geometry"])
    mod = body.modifiers.new(PROFILE, "NODES")
    mod.node_group = group
    first_rig = next(i for i, m in enumerate(body.modifiers) if m.type == "ARMATURE")
    body.modifiers.move(len(body.modifiers)-1, first_rig)


def fair_outer_plane(source, target, faces, eye):
    """Blend the right lateral brow onto its original continuous frontal plane."""
    # A steep roll into the temple can fold a sparse strip of triangles up
    # against the hood. Smooth only the new depth, preserving the existing
    # skin folds. Sample across both banks of the affected orbital arc.
    height, width = 99, 110
    x0, r0 = 119, 200
    trees = [brow_surface(v, faces) for v in (source, target)]
    dz = np.zeros((height, width))
    valid = np.zeros_like(dz)
    ray = Vector((-1,0,0))
    for j in range(height):
        z = FRONT_Z + (361.5-r0-j)*PIXEL
        for i in range(width):
            start = Vector((.16, (x0+i-255.5)*PIXEL, z))
            hits = [tree.ray_cast(start, ray, .13)[0] for tree in trees]
            if all(p is not None for p in hits):
                offset = hits[1].x-hits[0].x
                if abs(offset) < .012:
                    dz[j,i], valid[j,i] = offset, 1
    g = np.exp(-.5*(np.arange(-21,22)/7)**2)
    g /= g.sum()
    def smooth(image):
        for dim in (0,1):
            image = np.apply_along_axis(lambda row: np.convolve(row,g,"same"), dim, image)
        return image
    low = smooth(dz) / np.maximum(smooth(valid), .05)
    u = -source[:,1]/PIXEL
    row = 361.5-(source[:,2]-FRONT_Z)/PIXEL
    strength = (smoothstep(38,82,u) * (1-smoothstep(112,136,u))
                * smoothstep(209,236,row) * (1-smoothstep(259,276,row))
                * smoothstep(.046,.068,source[:,0]))
    selected = np.flatnonzero(strength > 0)
    ix = np.clip(255.5-u[selected]-x0, 0, width-1.001)
    iy = np.clip(row[selected]-r0, 0, height-1.001)
    px, py = ix.astype(int), iy.astype(int)
    a, b = ix-px, iy-py
    value = ((1-a)*(1-b)*low[py,px] + a*(1-b)*low[py,px+1]
             + (1-a)*b*low[py+1,px] + a*b*low[py+1,px+1])
    plane = source[selected].copy()
    # Preserve the entire swept eye socket. The repaired surface continues
    # towards the canthus from above without pushing the tarsal plate back.
    radius = np.linalg.norm(plane-eye,axis=1)
    plane[:,0] += .57 * value * smoothstep(.0123,.0150,radius)
    target[selected] += strength[selected,None] * (plane-target[selected])

def fit_arch_profiles(work):
    """Seat the measured arch above the unchanged wet margins at all three LODs."""
    body = work.objects["Alexander II | Body"]
    if body.modifiers.get(PROFILE):
        return seat_temporal_row(work)
    window = bpy.context.window
    scene, frame = window.scene, work.frame_current
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    level = sculpt.levels
    cage = body.modifiers[MODIFIER].object
    points = cage.data.points
    original = np.empty((len(points), 3), dtype="f")
    points.foreach_get("co_deform", original.ravel())
    matrix = np.asarray(cage.matrix_world)
    world = original @ matrix[:3,:3].T + matrix[:3,3]
    # Invert the preceding mild arch displacement to evaluate this correction
    # at the original sculpt coordinates, including older assembled portraits.
    rest = world.copy()
    for _ in range(16):
        rest = world - arch(rest)
    correction = profile_field(rest) @ np.linalg.inv(matrix[:3,:3]).T
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        p, faces = skin_surface(body, triangles=True)
        before = brow_surface(p, faces)
        offsets = {}
        for lod in range(sculpt.render_levels + 1):
            sculpt.levels = lod
            bpy.context.view_layer.update()
            current, lod_faces = skin_surface(body, triangles=True)
            points.foreach_set("co_deform", (original+correction).astype("f").ravel())
            cage.data.update_tag()
            bpy.context.view_layer.update()
            delta = skin_surface(body)-current
            points.foreach_set("co_deform",original.ravel())
            cage.data.update_tag()
            bpy.context.view_layer.update()
            # A smooth spatial flow fixes the entire eye socket, including
            # its back wall. Following each step toward the destination keeps
            # the receding brow from crossing the eyelid or its own inner skin.
            moved = current.copy()
            centres = [np.array(work.objects["Eye."+side].location) for side in ("L","R")]
            active = np.linalg.norm(delta,axis=1) > 1e-8
            region, velocity = moved[active], delta[active] / 24
            # The two closed tarsal plates sweep across the iris, ending at
            # its lateral corner. Outside that corner the immobile temporal
            # rim can turn farther backward without entering the socket.
            lateral = smoothstep(85, 96, abs(region[:,1]) / PIXEL)
            inner_radius = .0123 - .0020*lateral
            outer_radius = .0180 - .0043*lateral
            for _ in range(24):
                radius = np.minimum.reduce([np.linalg.norm(region-c,axis=1) for c in centres])
                region += velocity * smoothstep(inner_radius,outer_radius,radius)[:,None]
            moved[active] = region
            fair_outer_plane(current, moved, lod_faces, centres[1])
            offsets[lod] = (moved-current) @ np.linalg.inv(np.asarray(body.matrix_world)[:3,:3]).T
        attach_profile_fields(body, offsets)
        bpy.context.view_layer.update()
        after = brow_surface(skin_surface(body), faces)
        ray = Vector((-1,0,0))
        for side, name in zip(("L","R"), NAMES):
            obj = work.objects[name]
            current = positions(obj, bpy.context.evaluated_depsgraph_get())[0]
            target = profile_fibers(current, side)
            for j, (p0, p1) in enumerate(zip(current, target)):
                old = before.ray_cast(Vector((.16,*p0[1:])),ray,.13)[0]
                new = after.ray_cast(Vector((.16,*p1[1:])),ray,.13)[0]
                if old is None or new is None:
                    raise ValueError(f"Cannot seat {name} point {j} on the swept arch")
                p1[0] = p0[0] + new.x - old.x
            if side == "R":
                comb_temporal_fibers(target, after)
            write_offset(obj,target-current)
        body[COMB] = True
        for key in (ROOT_BINDING, GRID):
            if key in body:
                del body[key]
    finally:
        points.foreach_set("co_deform",original.ravel())
        cage.data.update_tag()
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()

ROOT_BINDING = "1860s | Material anchors for the supraorbital arch"


def root_attachment(body, work, graph, faces, neutral_skin, rest, bindings, state, intermediate=False,
                    translate_shafts=False):
    """Seat each follicle on its material point and ease the shaft around it."""
    surface = skin_surface(body)
    tree = None if translate_shafts else brow_surface(surface, faces)
    ray = Vector((-1, 0, 0))
    stern, blink = state
    for side, name in zip(("L", "R"), NAMES):
        obj = work.objects[name]
        neutral = rest[name]
        p, starts, ends = positions(obj, graph)
        follicle = neutral[starts] + root_motion(bindings[name], surface - neutral_skin)
        error = follicle - p[starts]
        if np.linalg.norm(error, axis=1).max() < .000002:
            continue
        counts = ends - starts + 1
        strand = np.repeat(np.arange(len(starts)), counts)
        if translate_shafts:
            # After the last sculpt, preserve every shaft's established
            # shape in each expression. Translate it with its own follicle.
            target = p + error[strand]
        else:
            t = (np.arange(len(p)) - starts[strand]) / (counts[strand] - 1)
            weight = 1 - .76 * smoothstep(0, 1, t)
            target = p + error[strand] * weight[:, None]
            for i, (point, dest) in enumerate(zip(p, target)):
                old = tree.ray_cast(Vector((.16, point[1], point[2])), ray, .13)[0]
                new = tree.ray_cast(Vector((.16, dest[1], dest[2])), ray, .13)[0]
                if old is None or new is None:
                    raise ValueError(f"Missing skin while binding {name}")
                # Preserve the groomer's skin clearance after sliding the shaft.
                # The follicle itself must follow its original skin triangle.
                follow_skin = smoothstep(0, .58, t[i])
                dest[0] += follow_skin * (point[0] + new.x - old.x - dest[0])
        if intermediate:
            # The existing midpoint controls fit each axis independently.
            # Lattice interpolation and a simultaneously lowered brow add a
            # small nonlinear residual in between. Local bilinear weights
            # keep these corrections zero at the fitted endpoint poses.
            label = f"Follicle | {stern:g} stern {blink:g} blink"
            key = obj.data.shape_keys.key_blocks.get(label)
            if key is None:
                key = obj.shape_key_add(name=label, from_mix=False)
                connect(key, body.data.shape_keys, "Blink." + side)
                driver = key.driver_add("value").driver
                driver.type = "SCRIPTED"
                var = driver.variables.new()
                var.name = "stern"
                var.targets[0].id_type = "KEY"
                var.targets[0].id = body.data.shape_keys
                var.targets[0].data_path = body.data.shape_keys.key_blocks[STERN].path_from_id("value")
                driver.expression = f"max(0,1-abs(4*stern-{4*stern:g}))*max(0,1-abs(4*pose-{4*blink:g}))"
        else:
            label = "Attachment | Stern blink" if stern and blink else STERN if stern else "Blink." + side
            if .5 in state:
                label += " | Midpoint attachment"
            key = obj.data.shape_keys.key_blocks[label]
        local = (target - p) @ np.linalg.inv(np.asarray(obj.matrix_world)[:3, :3]).T
        key.data.foreach_set("co", (coordinates(key) + local).astype('f').ravel())
        obj.data.update_tag()


DETAIL_BINDING = "1860s | Final portrait brow attachments"


def bind_material_roots(work, *, final_detail=False):
    """Can also be run once on an already assembled arch, without resculpting."""
    body = work.objects["Alexander II | Body"]
    marker = DETAIL_BINDING if final_detail else GRID
    if body.get(marker):
        return
    if not body.get(MARKER):
        raise ValueError("Shape the supraorbital arch before binding its follicles")
    window = bpy.context.window
    scene, frame = window.scene, work.frame_current
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    level = sculpt.levels
    keys = body.data.shape_keys
    anim = keys.animation_data
    action, slot = anim.action, anim.action_slot
    controls = [keys.key_blocks[n] for n in (STERN, "Blink.L", "Blink.R")]
    values = [key.value for key in controls]
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        anim.action = None
        for control in controls:
            control.value = 0
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        neutral, faces = skin_surface(body, triangles=True)
        tree = BVHTree.FromPolygons(neutral, faces, all_triangles=True)
        rest, bindings = {}, {}
        for name in NAMES:
            p, starts, _ = positions(work.objects[name], graph)
            rest[name] = p
            bindings[name] = bind_roots(p[starts], tree, faces, neutral)
        samples = [(s, b, False) for s, b in POSES[1:]] if final_detail or not body.get(ROOT_BINDING) else []
        grid_values = (0, .25, .5, .75, 1)
        samples.extend((s, b, True) for s in grid_values for b in grid_values if (s, b) not in POSES)
        for stern, blink, intermediate in samples:
            for control, value in zip(controls, (stern, blink, blink)):
                control.value = value
            bpy.context.view_layer.update()
            root_attachment(body, work, graph, faces, neutral, rest, bindings, (stern, blink),
                            intermediate, translate_shafts=final_detail)
        body[ROOT_BINDING] = True
        body[marker] = True
    finally:
        for control, value in zip(controls, values):
            control.value = value
        anim.action = action
        if slot:
            anim.action_slot = slot
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()

def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        fit_arch_profiles(work)
        return bind_material_roots(work)
    window = bpy.context.window
    scene, frame = window.scene, work.frame_current
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    level = sculpt.levels
    keys = body.data.shape_keys
    anim = keys.animation_data
    action, slot = anim.action, anim.action_slot
    controls = [keys.key_blocks[n] for n in (STERN, "Blink.L", "Blink.R")]
    values = [control.value for control in controls]

    def pose(stern, blink):
        for control, value in zip(controls, (stern, blink, blink)):
            control.value = value
        bpy.context.view_layer.update()

    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        anim.action = None
        pose(0, 0)
        _, faces = skin_surface(body, triangles=True)
        before = {}
        for state in POSES:
            pose(*state)
            before[state] = fit_targets(body, work, faces)
        cage = body.modifiers[MODIFIER].object
        points = cage.data.points
        rest = np.empty((len(points), 3), dtype='f')
        points.foreach_get("co_deform", rest.ravel())
        matrix = np.asarray(cage.matrix_world)
        world = rest @ matrix[:3, :3].T + matrix[:3, 3]
        delta = arch(world) @ np.linalg.inv(matrix[:3, :3]).T
        points.foreach_set("co_deform", (rest + delta).astype('f').ravel())
        cage.data.update_tag()
        for state in POSES:
            pose(*state)
            shifts = fit_targets(body, work, faces, before[state])
            for side, name in zip(("L", "R"), NAMES):
                obj = work.objects[name]
                if state == (0, 0):
                    write_offset(obj, shifts[name])
                    continue
                stern, blink = state
                key_name = "Attachment | Stern blink" if stern and blink else STERN if stern else "Blink." + side
                if .5 in state:
                    key_name += " | Midpoint attachment"
                key = obj.data.shape_keys.key_blocks[key_name]
                local = shifts[name] @ np.linalg.inv(np.asarray(obj.matrix_world)[:3, :3]).T
                key.data.foreach_set("co", (coordinates(key) + local).astype('f').ravel())
                obj.data.update_tag()
        body[MARKER] = True
    finally:
        for control, value in zip(controls, values):
            control.value = value
        anim.action = action
        if slot:
            anim.action_slot = slot
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()
    fit_arch_profiles(work)
    bind_material_roots(work)
