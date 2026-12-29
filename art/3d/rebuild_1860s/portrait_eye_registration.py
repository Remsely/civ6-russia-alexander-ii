"""Register the complete eye, lid margin and eyebrow to the 1860s head sheets."""

from math import cos, sin

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import coordinates, skin_surface, smoothstep
from face_sculpt import positions as mesh_positions
from orbital_sculpt import fold
from portrait_age_registration import PAD
from portrait_motion_review import positions

MODIFIER = "Portrait | Registered orbits and nasal root"
PIXEL = .249773115 / 724
PROFILE_PIXEL = .245332718 / 724
FRONT_Z = .891672969
PROFILE_Z = .894276500
MAGNIFICATION = 1.105
CANT = -.045
INSET = 3.2 * PIXEL
LIFT = 1.05 * PIXEL


def orbit_delta(points, centers):
    """Use one affine map through the contact region, tapering into adjacent skin."""
    x, y, z = points.T
    u = abs(y) / PIXEL
    row = 362 - (z - FRONT_Z) / PIXEL
    fade = (smoothstep(7, 27, u) * (1 - smoothstep(86, 126, u))
            * smoothstep(229, 252, row) * (1 - smoothstep(281, 310, row))
            * smoothstep(.044, .061, x))
    delta = np.zeros_like(points)
    for sign, center in centers:
        dx, dy, dz = (points-center).T
        c, s = cos(sign*CANT), sin(sign*CANT)
        delta[:, 0] += (y*sign > 0) * (MAGNIFICATION-1) * dx
        delta[:, 1] += (y*sign > 0) * (MAGNIFICATION*(c*dy-s*dz)-dy-sign*INSET)
        delta[:, 2] += (y*sign > 0) * (MAGNIFICATION*(s*dy+c*dz)-dz+LIFT)
        # Tilt the medial upper lid over the globe. The front tracing puts
        # this shoulder lower than the high point directly over the pupil.
        hood = np.exp(-.5*((u-44)/10.5)**2) * (1-smoothstep(266,274,row))
        outer = smoothstep(65,80,u) * smoothstep(267,273,row)
        angle = (.103*hood-.049*outer) * smoothstep(.0004,.0048,dx)
        angle *= smoothstep(244,255,row) * (1-smoothstep(276,285,row))
        inner = y*sign > 0
        delta[:,0] += inner*((np.cos(angle)-1)*dx+np.sin(angle)*dz)
        delta[:,2] += inner*(-np.sin(angle)*dx+(np.cos(angle)-1)*dz)
    delta *= fade[:, None]
    # Preserve the supraorbital crest in front of the enlarged globe.
    delta[:,0] *= 1-smoothstep(.0845,.0915,x)
    # Both profile silhouettes agree after translating the opposite sheet to its
    # forehead. The original brow projects too far at 246–255 and its concave
    # inflection is ten rows too low. Blend the correction into the nasal dorsum.
    prow = 362 - (z-PROFILE_Z) / PROFILE_PIXEL
    profile = np.interp(prow, (202,217,229,238,247,252,257,262,269,276,284,295),
                        (0,0,-1.1,-2.3,-6.5,-8.4,-1.5,6.1,8.7,7.2,4.4,0)) * PROFILE_PIXEL
    delta[:, 0] += (profile * np.exp(-.5*(u/np.where(profile < 0, 51., 17.))**2)
                    * smoothstep(.071,.085,x))
    # The paired superciliary pads meet the bridge obliquely. Release the inner
    # pad behind the midline profile, and carry the glabellar surface down into
    # the radix. This breaks the transverse ledge seen in the frontal light.
    glabella = (.00086*np.exp(-.5*((u-6)/7)**2-.5*((row-247)/8)**2)
                - .00144*np.exp(-.5*((u-22)/9)**2-.5*((row-(248-.20*u))/6.7)**2)
                + .00046*np.exp(-.5*((u-18)/11)**2-.5*((row-251)/7.8)**2))
    delta[:,0] += glabella * smoothstep(.079,.092,x)
    return delta


def install_lattice(scene, body, centers):
    # The bodies share a modifier stack. Put the registration after the
    # evaluated lid contact and before head motion, preserving partial blinks
    # and allowing the same rest-space map at every subdivision level.
    lattice = bpy.data.lattices.new(MODIFIER)
    lattice.points_u, lattice.points_v, lattice.points_w = 11, 43, 63
    lattice.interpolation_type_u = lattice.interpolation_type_v = lattice.interpolation_type_w = 'KEY_BSPLINE'
    cage = bpy.data.objects.new(MODIFIER, lattice)
    body.users_collection[0].objects.link(cage)
    center = np.array([.071, 0, .927])
    step = np.array([.010, .00225, .00092])
    cage.location, cage.scale = center, step
    cage.hide_render = True
    cage.hide_select = True
    cage.display_type = 'WIRE'
    for view_scene in bpy.data.scenes:
        for layer in view_scene.view_layers:
            if cage.name in layer.objects:
                cage.hide_set(True, view_layer=layer)
    p = np.empty(3*len(lattice.points), dtype='f')
    lattice.points.foreach_get("co", p)
    local = p.reshape(-1, 3)
    delta = orbit_delta(center + local*step, centers)
    lattice.points.foreach_set("co_deform", np.asarray(local+delta/step, dtype='f').ravel())
    modifier = body.modifiers.new(MODIFIER, 'LATTICE')
    modifier.object = cage
    first_rig = next(i for i,m in enumerate(body.modifiers) if m.type == 'ARMATURE')
    body.modifiers.move(len(body.modifiers)-1, first_rig)


def fit_globe(eye, sign):
    """Keep fixation and visible iris diameter when enlarging the globe."""
    mesh = eye.data
    shell = [poly.vertices[:] for poly in mesh.polygons if poly.material_index == 0]
    iris = sorted({i for poly in mesh.polygons if poly.material_index != 0 for i in poly.vertices})
    c, s = cos(sign*CANT), sin(sign*CANT)
    rotation = np.array(((1,0,0),(0,c,-s),(0,s,c)))
    # The donor and fitted portrait have separate globe shapes. Update each
    # against its own sclera so the active key and stored mesh agree.
    for key in mesh.shape_keys.key_blocks:
        p = coordinates(key)
        globe = BVHTree.FromPolygons(p, shell)
        # The original fixed-camera pupils nearly match the plate. Slide the
        # scaled iris along the cornea to retain its measured neutral fixation.
        cap = p[iris].copy()
        cap[:, 1:] *= .930 / MAGNIFICATION
        cap[:, 1] += (sign*2.69-.95) * PIXEL / MAGNIFICATION
        cap[:, 2] -= .45 * PIXEL
        back = Vector((-1,0,0))
        for spot in cap:
            hit, *_ = globe.ray_cast(Vector((.019,spot[1],spot[2])), back, .04)
            spot[0] = hit.x + .000092
        p[iris] = cap
        values = np.asarray(MAGNIFICATION * (p @ rotation.T),dtype='f').ravel()
        key.data.foreach_set("co", values)
        if key == mesh.shape_keys.reference_key:
            mesh.vertices.foreach_set("co", values)
    mesh.update()
    eye.location.y -= sign*INSET
    eye.location.z += LIFT


def brow_surface(v, triangles):
    mask = (v[:,0] > .055) & (v[:,2] > .907) & (v[:,2] < .951)
    return BVHTree.FromPolygons(v, triangles[mask[triangles].any(axis=1)], all_triangles=True)


def comb_brows(scene, old_surface, new_surface):
    # Match each shaft to the skin using a fresh depth sample. This keeps
    # the built-in follicle seating and permits a separate expressive rebind.
    graph = bpy.context.evaluated_depsgraph_get()
    back = Vector((-1,0,0))
    for obj in scene.collection.children["Brows"].all_objects:
        p, starts, ends = positions(obj,graph)
        u = abs(p[:,1])/PIXEL
        row = 362 - (p[:,2]-FRONT_Z)/PIXEL
        # The reference rises at the tail and descends into a thicker, fanned
        # medial head. The baseline straight lower edge crosses the latter.
        mid = np.interp(u, (6,23,45,64,88,109), (247,245,244,243,247,253))
        medial = 1-smoothstep(17,65,u)
        lateral = smoothstep(60,102,u)
        drow = 5.6*medial + 1.5*(1-lateral) - 4.6*lateral
        drow += .20 * medial * (row-mid)
        # The portrait's two brow crests are at different heights. The
        # stations are measured from each rendered shaft median in head-front.
        if np.median(p[:,1]) < 0:
            drow += np.interp(u, (12,23,32,45,59,75,89,101,110),
                              (0,0,-1.2,-.3,-2,-3.9,-.9,1.7,1.7))
        else:
            drow += np.interp(u, (12,22,33,47,60,75,88,98,110),
                              (-2,-3.2,-3,-3.5,-3.4,-2.8,-.4,2.7,2.7))
        dst = p.copy()
        dst[:,2] -= PIXEL*drow
        # Broaden the inner fan with fine tips rather than a truncated strip.
        sizes = ends-starts+1
        owner = np.repeat(np.arange(len(starts)), sizes)
        t = (np.arange(len(p))-starts[owner]) / (sizes[owner]-1)
        fan = np.exp(-.5*((u-29)/14.)**2)
        variation = np.sin(8133*p[starts,1]+6701*p[starts,2])
        dst[:,2] += PIXEL*fan*(1.3+2.0*variation[owner])*t
        dst[:,1] -= np.sign(p[:,1]) * PIXEL*(1.9*medial*t)
        # Comb the medial tuft from the follicle upwards before the tips bend
        # outwards. The inherited ends otherwise all point toward one dark
        # wedge. Each strand keeps a distinct length and a tapered point.
        root_u = u[starts]
        inner = 1-smoothstep(22,61,root_u)
        fan = inner[owner]
        seed = .5+.5*variation[owner]
        root = dst[starts][owner]
        side = np.sign(root[:,1])
        spread_y = PIXEL*(1.4+4.3*seed)*t**1.42
        sweep_z = PIXEL*(3.0+5.2*(1-seed))*np.sin(1.35*t)
        dst[:,1] += fan*(root[:,1] + side*spread_y-dst[:,1])
        dst[:,2] += fan*(root[:,2] + sweep_z-dst[:,2])
        # Break the shared endpoint at each temple, keeping the outer hairs
        # short and their origins embedded in the skin.
        terminal = smoothstep(86,104,root_u)[owner]
        dst[:,1] += terminal*(dst[:,1]-root[:,1])*(seed-.62)*.90
        exposure = smoothstep(.03,.32,t)
        clearance_min = .000025+(.000065+.000055*seed)*np.sin(np.pi*t)
        for i,(a,b) in enumerate(zip(p,dst)):
            old, *_ = old_surface.ray_cast(Vector((.16,a[1],a[2])),back,.11)
            new, *_ = new_surface.ray_cast(Vector((.16,b[1],b[2])),back,.11)
            if old is not None and new is not None:
                # Carry buried roots through to the new skin. Lay the exposed
                # ends closer to it so they read as hair even in profile.
                clearance = a[0]-old.x
                # Older edits buried entire central shafts, leaving separated
                # black clumps. Follow the new skin at each exposed station;
                # preserve the follicle's original depth at its first station.
                seated = np.clip(clearance, clearance_min[i], .00021)
                dst[i,0] = new.x + clearance + exposure[i]*(seated-clearance)
            else:
                dst[i] = a
        delta = (dst-p) @ np.linalg.inv(np.asarray(obj.matrix_world)[:3,:3]).T
        for key in obj.data.shape_keys.key_blocks:
            key.data.foreach_set('co', np.asarray(coordinates(key)+delta, dtype='f').ravel())
        for i,spline in enumerate(obj.data.splines):
            feather = 1-smoothstep(17,40,root_u[i])
            sparse = .30 if variation[i] > .55 else .81
            fringe = smoothstep(3.3,7.5,abs(row[starts[i]]-mid[starts[i]]))
            taper_end = smoothstep(81,105,root_u[i])
            if (fringe>.55 or taper_end>.68 or feather>.44) and variation[i]>.04:
                spline.material_index = min(len(obj.material_slots)-1, 3+(variation[i]>.8))
            for j,point in enumerate(spline.points):
                tail = lateral[starts[i]+j]
                k = starts[i]+j
                taper = 1 - .22*tail - .09*t[k]
                taper *= 1-feather*(1-sparse)
                taper *= 1-.22*inner[i]*(.55+.45*t[k])
                taper *= 1-.31*fringe-.23*taper_end
                point.radius *= taper


def apply(scene):
    """Apply once on the assembled neutral work scene; bind performance after all edits."""
    body = scene.objects["Alexander II | Body"]
    if body.modifiers.get(MODIFIER):
        return
    window = bpy.context.window
    previous_scene, frame = window.scene, scene.frame_current
    sculpt = next(m for m in body.modifiers if m.type == 'MULTIRES')
    level = sculpt.levels
    try:
        window.scene = scene
        scene.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        initial, triangles = skin_surface(body, triangles=True)
        old_surface = brow_surface(initial, triangles)
        globes = [(scene.objects['Eye.L'], 1), (scene.objects['Eye.R'], -1)]
        centers = [(sign, np.asarray(eye.matrix_world.translation)) for eye,sign in globes]
        install_lattice(scene, body, centers)
        for eye,sign in globes:
            fit_globe(eye,sign)
        bpy.context.view_layer.update()
        comb_brows(scene, old_surface, brow_surface(skin_surface(body), triangles))
    finally:
        sculpt.levels = level
        scene.frame_set(frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()


def round_lower_lids(scene):
    """Shape the open lower-lid cushion on the final registered L2 surface."""
    body = scene.objects["Alexander II | Body"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    marker = "Registered lower-lid cushion"
    if group.get(marker):
        return
    if not body.modifiers.get(MODIFIER):
        raise ValueError("Register the orbits before fitting their lower lids")
    table = next(node for node in group.nodes if node.bl_idname == "GeometryNodeObjectInfo")
    mesh = table.inputs["Object"].default_value.data
    field = mesh.attributes["Open lid folds"]
    window = bpy.context.window
    previous_scene, frame = window.scene, scene.frame_current
    sculpt = next(m for m in body.modifiers if m.type == "MULTIRES")
    level = sculpt.levels
    try:
        window.scene = scene
        scene.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        p = mesh_positions(body.evaluated_get(graph).data)
        if len(p) != len(field.data):
            raise ValueError("Lower-lid fitting requires the registered L2 lookup")
        u = abs(p[:,1])/PIXEL
        row = 362-(p[:,2]-FRONT_Z)/PIXEL
        valley = fold(PAD, u)
        span = smoothstep(38,54,u)*(1-smoothstep(79,91,u))*smoothstep(.075,.082,p[:,0])
        support = smoothstep(275.8,280.3,row)*(1-smoothstep(295,302,row))*span
        # In the hard-lit frontal view the flat region behind the lash line
        # ran into a narrow dark crease. Round its crest and lift the adjacent
        # cheek gently, keeping the wet margin out of the displacement.
        roll = .00112*np.exp(-.5*((row-valley+10.6)/5.5)**2)
        cheek = .00058*np.exp(-.5*((row-valley-3.)/5.5)**2)
        crest = np.maximum(277.,valley-13.8)
        upper = .00094*np.exp(-.5*((row-crest)/2.65)**2)*smoothstep(275.9,278.1,row)
        offsets = np.empty((len(p),3), dtype="f")
        field.data.foreach_get("vector",offsets.ravel())
        offsets[:,0] += 1.40*(support*(roll+cheek) + span*upper)
        # The existing per-side (1-blink)^2 field preserves fitted full closure.
        field.data.foreach_set("vector",offsets.ravel())
        mesh.update()
        group[marker] = True
    finally:
        sculpt.levels = level
        scene.frame_set(frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()
