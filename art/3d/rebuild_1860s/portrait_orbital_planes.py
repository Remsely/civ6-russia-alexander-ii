"""Model the superior orbital rim and follow its curved surface with the brows."""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import (STERN, bind_roots, connect, coordinates, root_motion,
                         skin_surface, smoothstep, strand_roots, triangle_frames)
from face_sculpt import positions as mesh_positions
from orbital_sculpt import fold
from portrait_age_registration import PAD
from portrait_brow_finish import NAMES
from portrait_eye_guides import BROW
from portrait_eye_registration import FRONT_Z, MODIFIER, PIXEL, brow_surface
from portrait_lid_surface import lid_coordinates
from portrait_groom_registration import write_offset
from portrait_motion_review import positions


MARKER = "1860s | Superior orbital planes and brow fibers"


def raised_rim(points):
    """Model the rounded superciliary pad and the descending outer orbital rim."""
    x, y, z = points.T
    u = np.abs(y)/PIXEL
    row = 362 - (z-FRONT_Z)/PIXEL

    def pad(center, width, height, radius):
        return np.exp(-.5*(((u-center)/width)**2 + ((row-height)/radius)**2))

    # The crest rises to the middle of the brow. Its lower border turns
    # down around the lateral canthus, continuing past the end of the hair.
    crest = 240.5 + .0030*(u-54)**2
    rim = 249 + .46*(u-65) + .0032*(u-65)**2
    # Give the broad upper-facing facet volume. Below it, ease the pointed
    # medial overhang into the socket so it does not read as a horizontal bar.
    depth = .00215*pad(52, 25, crest, 6.3) - .00130*pad(34, 15, 251, 4.6)
    depth += .00215*pad(94, 14, rim, 9.0)
    # The heavy lateral hood hangs from the brow, with a narrow rolled edge
    # between the brow hairs and the skin above the upper lid.
    depth += .00145*pad(81, 21, crest+2.5, 5.3) - .00115*pad(72,17,crest+12,4.7)
    width = .00135*pad(99, 13, rim+1.4, 8.5)
    drop = -.00070*pad(96, 11, rim+1.2, 7.7)
    support = (smoothstep(12,26,u) * (1-smoothstep(106,120,u))
               * smoothstep(224,230,row) * (1-smoothstep(269,277,row))
               * smoothstep(.059,.078,x))
    # Leave two lattice spans between the rolled edge and the moving lid
    # contact. Even a small displacement at the lateral seam can open it.
    support *= 1 - (1-smoothstep(89,105,u))*smoothstep(246,254,row)
    return np.column_stack((depth*support, np.sign(y)*width*support, drop*support))


def shape_rim(body):
    # The existing rest-space lattice follows eyelid contact and precedes
    # both armatures. Evaluate the new form in its already registered space.
    cage = body.modifiers[MODIFIER].object
    points = cage.data.points
    co = np.empty((len(points),3), dtype=np.float32)
    points.foreach_get("co_deform",co.ravel())
    matrix = np.asarray(cage.matrix_world)
    world = co @ matrix[:3,:3].T + matrix[:3,3]
    delta = raised_rim(world) @ np.linalg.inv(matrix[:3,:3]).T
    return points, co, np.asarray(co+delta, dtype=np.float32)


def shafts(obj, before, after):
    p, starts, ends = positions(obj,bpy.context.evaluated_depsgraph_get())
    count = ends-starts+1
    strand = np.repeat(np.arange(len(starts)),count)
    t = (np.arange(len(p))-starts[strand])/(count[strand]-1)
    side = "L" if np.median(p[:,1])>0 else "R"
    sign = 1 if side == "L" else -1
    u = sign*p[:,1]/PIXEL
    row = 362 - (p[:,2]-FRONT_Z)/PIXEL
    # Register the middle, lower and upper edges to the frontal study.
    path = sorted((sign*(col-255.5),r) for col,r in BROW[side])
    stations, trace = np.array(path).T
    middle = np.interp(u,stations,trace)
    root_u = u[starts]
    inner = 1-smoothstep(17,51,root_u)
    tail = smoothstep(67,102,root_u)
    seed = .5+.5*np.sin(np.arange(len(starts))*57.893+sign*3.1)
    observed = np.interp(root_u, (18,29,39,49,59,69,79,89,99),
                         (253,249,246,245,243,242,243,246.5,250.4)
                         if side=="R" else (249.1,246.4,244.1,243.1,242.2,242.2,244,247.4,252.3))
    # Carry the follicle into the tufts. Inner shafts fan upwards and out.
    # More lateral shafts lie along the orbital pad and follow its turn.
    target = p.copy()
    offset = middle[starts]-observed
    target[:,2] -= PIXEL*(offset*(.65-.30*tail))[strand]
    # The optical center is lower than the median of all shaft stations:
    # the exposed inner hairs run upwards, while their bases lie under skin.
    target[:,2] -= PIXEL*(1.25+1.55*inner)[strand]
    target[:,1] -= sign*PIXEL*(inner*(.9+3.0*seed))[strand]
    outward = smoothstep(66,99,root_u)
    sweep = 6.2*np.exp(-.5*((root_u-79)/13)**2)
    target[:,1] += sign*PIXEL*(sweep+outward*(7.4+3.0*seed))[strand]
    target[:,2] -= PIXEL*(outward*(2.2+2.8*seed))[strand]
    root = target[starts][strand]
    root_row = row[starts]
    root_mid = middle[starts]
    reach = (8.9+5.4*seed)*(1-.49*inner)*(1-.33*tail)
    end_u = np.minimum(root_u + reach, 102 + 1.7*seed)
    arc = np.interp(end_u,stations,trace) - root_mid
    slope = arc + .31*(root_mid-root_row) - inner*(3.0+3.6*seed)
    rise = -(.9+1.5*inner)*(1-.45*tail)
    target[:,1] = root[:,1]+sign*PIXEL*(end_u-root_u)[strand]*(.9*t+.1*t*t)
    target[:,2] = root[:,2]-PIXEL*(slope[strand]*t+rise[strand]*np.sin(np.pi*t))
    # The silhouette tapers into the outer hood. The final outer fibers
    # vary in reach; a shared endpoint would create a hard painted-looking tip.
    tip = smoothstep(83,99,root_u)[strand]
    target[:,1] -= sign*PIXEL*tip*t*(1.2+3.3*seed[strand])
    back = Vector((-1,0,0))
    for i,(a,b) in enumerate(zip(p,target)):
        old = before.ray_cast(Vector((.16,a[1],a[2])),back,.13)[0]
        new = after.ray_cast(Vector((.16,b[1],b[2])),back,.13)[0]
        if old is None or new is None:
            raise ValueError(f"No orbital skin beneath {obj.name} shaft {i}")
        clearance = a[0]-old.x
        expose = smoothstep(0,.32,t[i])
        lift = .000035 + .000105*np.sin(np.pi*t[i])*(.65+.55*seed[strand[i]])
        b[0] = new.x + clearance*(1-expose) + lift*expose
    return target-p


def restore_strand_taper(obj):
    # Curve shape keys include radius as well as position. The assembled
    # splines retain the groomer's individual feathering, but the evaluated
    # curves use the much thicker historical radii stored on every pose.
    keys = obj.data.shape_keys
    raw = np.concatenate([np.array([point.radius for point in spline.points])
                          for spline in obj.data.splines])
    radius = np.empty(len(raw),dtype=np.float32)
    keys.reference_key.data.foreach_get("radius",radius)
    ratio = np.divide(raw,radius,out=np.ones_like(raw),where=radius>0)
    for key in keys.key_blocks:
        key.data.foreach_get("radius",radius)
        key.data.foreach_set("radius",np.asarray(radius*ratio,dtype=np.float32))
    obj.data.update_tag()


def bind_combined_blink(work,body):
    # The stern and blink keys are bound individually by the assembly.
    # The orbital cage deforms the moving skin nonlinearly when both act.
    # Measure only that interaction so either isolated control stays intact.
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    controls = [keys.key_blocks[name] for name in (STERN,"Blink.L","Blink.R")]
    values = [key.value for key in controls]
    try:
        animation.action = None
        def pose(stern,blink):
            for key,value in zip(controls,(stern,blink,blink)):
                key.value = value
            bpy.context.view_layer.update()

        pose(0,0)
        neutral,faces = skin_surface(body,triangles=True)
        tree = BVHTree.FromPolygons(neutral,faces,all_triangles=True)
        bindings = {name:bind_roots(strand_roots(work.objects[name],evaluated=True),
                                    tree,faces,neutral) for name in NAMES}
        pose(1,0)
        interaction = neutral-skin_surface(body)
        pose(0,1)
        interaction -= skin_surface(body)
        pose(1,1)
        interaction += skin_surface(body)
        for name,binding in bindings.items():
            obj = work.objects[name]
            key = obj.shape_key_add(name="Attachment | Stern blink",from_mix=False)
            local = root_motion(binding,interaction) @ np.linalg.inv(np.asarray(obj.matrix_world)[:3,:3]).T
            delta = np.repeat(local,[len(s.points) for s in obj.data.splines],axis=0)
            key.data.foreach_set("co",np.asarray(coordinates(key)+delta,dtype=np.float32).ravel())
            side = "L" if name==NAMES[0] else "R"
            connect(key,keys,"Blink."+side)
            driver = key.driver_add("value").driver
            driver.type = "SCRIPTED"
            stern = driver.variables.new()
            stern.name = "stern"
            stern.targets[0].id_type = "KEY"
            stern.targets[0].id = keys
            stern.targets[0].data_path = controls[0].path_from_id("value")
            driver.expression = "stern*pose"
    finally:
        for key,value in zip(controls,values):
            key.value = value
        animation.action = action
        if slot:
            animation.action_slot = slot
        bpy.context.view_layer.update()


def fit_moving_shafts(work):
    """Seat every station on its moving patch, including partially closed lids."""
    marker = "1860s | Brow shaft surface attachment"
    body = work.objects["Alexander II | Body"]
    if body.get(marker):
        return
    if not body.get(MARKER):
        raise ValueError("Shape the orbital rim before seating the moving fibers")
    keys = body.data.shape_keys
    animation = keys.animation_data
    action, slot = animation.action, animation.action_slot
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    window = bpy.context.window
    original, frame, level = window.scene, work.frame_current, sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        animation.action = None
        graph = bpy.context.evaluated_depsgraph_get()

        def pose(stern,blink):
            for name,value in ((STERN,stern),("Blink.L",blink),("Blink.R",blink)):
                keys.key_blocks[name].value = value
            bpy.context.view_layer.update()

        pose(0,0)
        neutral,faces = skin_surface(body,triangles=True)
        tree = BVHTree.FromPolygons(neutral,faces,all_triangles=True)
        strands = []
        for name in NAMES:
            obj = work.objects[name]
            p,starts,ends = positions(obj,graph)
            binding = bind_roots(p,tree,faces,neutral)
            rest_frame = triangle_frames(neutral,binding[0])
            offset = p-root_motion(binding,neutral)
            tangent_offset = np.einsum("nij,nj->ni",rest_frame,offset)
            root = np.repeat(starts,ends-starts+1)
            strands.append((obj,binding,tangent_offset,root))

        for stern,blink in ((1,0),(.5,0),(0,1),(0,.5),(1,1)):
            pose(stern,blink)
            surface = skin_surface(body)
            for obj,binding,tangent_offset,root in strands:
                side = "L" if obj.name==NAMES[0] else "R"
                control = STERN if stern else "Blink."+side
                name = "Attachment | Stern blink" if stern and blink else control
                if stern==.5 or blink==.5:
                    name += " | Midpoint attachment"
                key = obj.data.shape_keys.key_blocks.get(name)
                if key is None:
                    key = obj.shape_key_add(name=name,from_mix=False)
                    connect(key,keys,control)
                    driver = key.driver_add("value").driver
                    driver.type = "SCRIPTED"
                    driver.expression = "4*pose*(1-pose)"
                current = positions(obj,graph)[0]
                basis = triangle_frames(surface,binding[0])
                target = root_motion(binding,surface) + np.einsum("ni,nij->nj",tangent_offset,basis)
                error = target-current
                # The assembly fits the follicle itself. Correct the shaft's
                # relative bend without adding a second root translation.
                local = (error-error[root]) @ np.linalg.inv(np.asarray(obj.matrix_world)[:3,:3]).T
                key.data.foreach_set("co",np.asarray(coordinates(key)+local,dtype=np.float32).ravel())
                obj.data.update_tag()
            bpy.context.view_layer.update()
        body[marker] = True
    finally:
        animation.action = action
        if slot:
            animation.action_slot = slot
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = original
        bpy.context.view_layer.update()


LOWER_PAD = "Alexander II | Lower orbital cushion"


def protect_lower_lid_contact(work):
    """Let the mobile bank recede as its own lid closes over the stationary pad."""
    body = work.objects["Alexander II | Body"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    marker = "Protected lower orbital cushion"
    if group.get(marker):
        return
    lookup = next(n for n in group.nodes if n.bl_idname=="GeometryNodeObjectInfo")
    table = lookup.inputs["Object"].default_value.data
    field = table.attributes[LOWER_PAD]
    opened = table.attributes["Open lid folds"]
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    window = bpy.context.window
    original,frame,level = window.scene,work.frame_current,sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        p = mesh_positions(body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data)
        delta,previous = np.empty_like(p),np.empty_like(p)
        field.data.foreach_get("vector",delta.ravel())
        opened.data.foreach_get("vector",previous.ravel())
        row = 362-(p[:,2]-FRONT_Z)/PIXEL
        fixed = smoothstep(283,292,row)*smoothstep(0,.0004,delta[:,0])
        mobile = delta*(1-fixed[:,None])
        # This existing field already has an independent quadratic driver
        # for each eye. Both fields sum to the original pose at zero blink.
        opened.data.foreach_set("vector",(previous+mobile).astype("f").ravel())
        field.data.foreach_set("vector",(delta-mobile).astype("f").ravel())
        table.update()
        group[marker] = True
    finally:
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = original
        bpy.context.view_layer.update()


def fit_infraorbital_pad(work):
    """Shape the stationary lower orbital cushion outside the wet lid margin."""
    name = LOWER_PAD
    body = work.objects["Alexander II | Body"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    if any(node.label==name for node in group.nodes):
        return protect_lower_lid_contact(work)
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    window = bpy.context.window
    original,frame,level = window.scene,work.frame_current,sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        p = mesh_positions(mesh)
        edges = np.empty((len(mesh.edges),2),dtype=np.int32)
        mesh.edges.foreach_get("vertices",edges.ravel())
        u = np.abs(p[:,1])/PIXEL
        row = 362-(p[:,2]-FRONT_Z)/PIXEL
        valley = fold(PAD,u)
        support = (smoothstep(22,42,u)*(1-smoothstep(77,92,u))
                   * smoothstep(.071,.081,p[:,0]) * smoothstep(272,277,row)
                   * (1-smoothstep(296,306,row)))
        for side,sign in (("L",1),("R",-1)):
            distance,_ = lid_coordinates(p,edges,np.array(work.objects["Eye."+side].location),sign)
            support *= smoothstep(.00105,.00235,distance)
        # The old section peaked immediately below the lashes and then stayed
        # nearly flat. Move the crest down the face, between the margin and
        # the traced tear trough. The broader inferior slope turns into cheek.
        above = valley-row
        pad = .00158*np.exp(-.5*((above-6.5)/5.4)**2)
        lip = -.00098*np.exp(-.5*((above-12.7)/3.2)**2)
        cheek = .00064*np.exp(-.5*((above+3.1)/6.4)**2)
        # In both profiles the old pad already stood in front of the cheek.
        # Recess its bed, chiefly at the nasal end, as the rounded pad forms.
        bed = -(.00070+.00095*np.exp(-.5*((u-43)/16)**2))*np.exp(-.5*((above-6.3)/12)**2)
        delta = np.zeros_like(p)
        delta[:,0] = support*(pad+lip+cheek+bed)
        # Feather the medial termination obliquely into the side of the nose.
        delta[:,0] += (.00054*np.exp(-.5*((u-36)/11)**2-.5*((above+1.8)/5.0)**2)
                       * support)
        nodes = group.nodes
        lookup = next(n for n in nodes if n.bl_idname=="GeometryNodeObjectInfo")
        table = lookup.inputs["Object"].default_value.data
        if len(table.vertices)!=len(p):
            raise ValueError("The lower orbital cushion requires the registered L2 surface")
        field = table.attributes.new(name,"FLOAT_VECTOR","POINT")
        field.data.foreach_set("vector",delta.astype("f").ravel())
        table.update()
        attr = nodes.new("GeometryNodeInputNamedAttribute")
        attr.data_type = "FLOAT_VECTOR"
        attr.inputs["Name"].default_value = field.name
        sample = nodes.new("GeometryNodeSampleIndex")
        sample.data_type = "FLOAT_VECTOR"
        sample.domain = "POINT"
        output = next(n for n in nodes if n.bl_idname=="NodeGroupOutput")
        valid = next(n for n in nodes if n.bl_idname=="FunctionNodeCompare")
        index = next(n for n in nodes if n.bl_idname=="GeometryNodeInputIndex")
        move = nodes.new("GeometryNodeSetPosition")
        move.label = name
        link = group.links.new
        link(lookup.outputs["Geometry"],sample.inputs["Geometry"])
        link(index.outputs[0],sample.inputs["Index"])
        link(attr.outputs["Attribute"],sample.inputs["Value"])
        link(output.inputs["Geometry"].links[0].from_socket,move.inputs["Geometry"])
        link(valid.outputs[0],move.inputs["Selection"])
        link(sample.outputs["Value"],move.inputs["Offset"])
        link(move.outputs["Geometry"],output.inputs["Geometry"])
        protect_lower_lid_contact(work)
    finally:
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = original
        bpy.context.view_layer.update()


def apply(work):
    """Run after eye registration, before the final expression attachment fit."""
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        fit_moving_shafts(work)
        return fit_infraorbital_pad(work)
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    window = bpy.context.window
    original, frame, level = window.scene, work.frame_current, sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        vertices, tri = skin_surface(body,triangles=True)
        before = brow_surface(vertices,tri)
        points, old, new = shape_rim(body)
        points.foreach_set("co_deform",new.ravel())
        cage = body.modifiers[MODIFIER].object
        cage.data.update_tag()
        try:
            bpy.context.view_layer.update()
            after = brow_surface(skin_surface(body),tri)
            offsets = [(work.objects[name],shafts(work.objects[name],before,after)) for name in NAMES]
        except Exception:
            points.foreach_set("co_deform",old.ravel())
            cage.data.update_tag()
            raise
        for obj,delta in offsets:
            write_offset(obj,delta)
            restore_strand_taper(obj)
        bind_combined_blink(work,body)
        body[MARKER] = True
        fit_moving_shafts(work)
        fit_infraorbital_pad(work)
    finally:
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = original
        bpy.context.view_layer.update()
