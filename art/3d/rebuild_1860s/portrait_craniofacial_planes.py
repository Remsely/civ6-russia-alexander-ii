"""Fit the forehead, cheek compartments and chin pad to the registered head studies."""
import bpy
import numpy as np

from facial_pose import skin_surface, smoothstep
from portrait_anatomy_finish import seat_follicles
from portrait_eye_registration import FRONT_Z, PIXEL, PROFILE_PIXEL, PROFILE_Z
from portrait_groom_registration import write_offset
from portrait_motion_review import positions
from scalp_groom import ORIGIN
from whisker_contact import strand_layout


NAME = "Portrait | Frontal and buccal planes"


def facial_volume(p):
    x,y,z = p.T
    u = abs(y)/PIXEL
    row = 362 - (z-FRONT_Z)/PIXEL
    profile = 362 - (z-PROFILE_Z)/PROFILE_PIXEL
    def bell(v, center, width):
        return np.exp(-.5*((v-center)/width)**2)
    def oval(uu, vv, width, height):
        return bell(u,uu,width)*bell(row,vv,height)

    out = np.zeros_like(p)
    # Forehead setback taken from the two profiles, aligned at the nasal dorsum.
    # Map the forelock with its supporting skin at the frontal hairline.
    setback = np.interp(profile, (68,88,106,119,130,144,157,173,190,206,220,231),
                        (0,-2,-10,-10,-8,-5,-4,-4,-2.6,-1.8,-.7,0))
    forward = smoothstep(.006,.058,x)
    out[:,0] += PROFILE_PIXEL*setback*forward
    # Shallow paired frontal eminences and separate temporal turning planes.
    # Their position is measured in the frontal guides, outside the orbital shelf.
    out[:,0] += forward*(.00110*oval(47,175,24,34) - .00152*oval(102,188,17,31)
                         - .00052*oval(5,160,17,35))*(1-smoothstep(208,233,row))
    # The registered skin/hair boundary on the character's right turns inward
    # above the temple, then returns toward the ear. Preserve the low sideburn.
    outer = smoothstep(76,151,u)*smoothstep(62,95,row)*(1-smoothstep(235,263,row))
    sweep = np.where(y<0, -.0077*bell(row,173,32)+.0011*bell(row,234,15), -.0057*bell(row,126,35))
    out[:,1] += np.sign(y)*outer*sweep*smoothstep(-.041,-.007,x)

    # Settle the zygomatic shelf and restore fullness to the upper buccal
    # compartment beneath it. Both fade before the moving lower eyelid.
    cheek = (-.00255*oval(88,311,29,13) + .0039*oval(83,350,30,22)
             + .00185*oval(96,378,22,18) + .0012*oval(52,349,20,18))
    nose_gate = smoothstep(24,43,u)
    surface = smoothstep(.037,.070,x)*smoothstep(296,306,row)*(1-smoothstep(392,409,row))
    out[:,0] += .58*cheek*nose_gate*surface
    out[:,1] += .58*np.sign(y)*surface*nose_gate*(-.0011*oval(106,311,17,12)
                                               + .0013*oval(99,359,24,24))
    # The oblique fold turns outward from the side of the ala. Use its two
    # banks to change the surface normal without putting a dark line in skin.
    fold = np.interp(row,(329,342,354,366,382,396),(28,32,38,47,59,66))
    path = smoothstep(332,346,row)*(1-smoothstep(370,391,row))*smoothstep(.068,.089,x)
    out[:,0] += path*(-.00112*bell(u,fold,4.8)+.00102*bell(u,fold+9,7.5))
    # Both profiles retain the foremost point of the mental pad near row 448.
    # Turn its sides away; set back the upper slope under the vermilion.
    out[:,0] -= (.00185*bell(profile,420,8)*bell(u,0,46)
                 + .00110*oval(53,442,17,13))*smoothstep(.066,.092,x)*smoothstep(406,415,row)
    return out


def map_points_on_cage(work, cage, points):
    """Evaluate the same B-spline displacement on the rest groom as on the skin."""
    mesh = bpy.data.meshes.new("Scalp sample points")
    probe = bpy.data.objects.new(mesh.name,mesh)
    try:
        mesh.vertices.add(len(points))
        mesh.vertices.foreach_set("co",np.asarray(points,dtype="f").ravel())
        mesh.update()
        work.collection.objects.link(probe)
        mod = probe.modifiers.new(NAME,'LATTICE')
        mod.object = cage
        bpy.context.view_layer.update()
        data = probe.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        array = np.empty((len(points),3),dtype="f")
        data.vertices.foreach_get("co",array.ravel())
        return array-points
    finally:
        bpy.data.objects.remove(probe,do_unlink=True)
        bpy.data.meshes.remove(mesh)


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.modifiers.get(NAME):
        return
    window = bpy.context.window
    previous_scene, frame = window.scene, work.frame_current
    sculpt = next(m for m in body.modifiers if m.type == "MULTIRES")
    level = sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        initial,faces = skin_surface(body,triangles=True)
        lattice = bpy.data.lattices.new(NAME)
        lattice.points_u,lattice.points_v,lattice.points_w = 20,49,61
        lattice.interpolation_type_u = lattice.interpolation_type_v = lattice.interpolation_type_w = "KEY_BSPLINE"
        cage = bpy.data.objects.new(NAME,lattice)
        body.users_collection[0].objects.link(cage)
        center,step = np.array((.030,0.,.912)),np.array((.010,.0032,.0037))
        cage.location,cage.scale = center,step
        cage.hide_render,cage.hide_select,cage.display_type = True,True,'WIRE'
        for sc in bpy.data.scenes:
            for vl in sc.view_layers:
                if cage.name in vl.objects:
                    cage.hide_set(True,view_layer=vl)
        xyz = np.empty((len(lattice.points),3),dtype='f')
        lattice.points.foreach_get("co",xyz.ravel())
        lattice.points.foreach_set("co_deform",(xyz+facial_volume(center+xyz*step)/step).astype('f').ravel())
        mod = body.modifiers.new(NAME,'LATTICE')
        mod.object = cage
        first_rig = next(i for i,m in enumerate(body.modifiers) if m.type=='ARMATURE')
        body.modifiers.move(len(body.modifiers)-1,first_rig)
        bpy.context.view_layer.update()
        seat_follicles(work,initial,faces,skin_surface(body)-initial)
        graph = bpy.context.evaluated_depsgraph_get()
        scalp = list(work.collection.children["Scalp"].all_objects)
        stations = [positions(obj,graph)[0] for obj in scalp]
        offsets = map_points_on_cage(work,cage,np.concatenate(stations))
        for obj,points,part in zip(scalp,stations,np.split(offsets,np.cumsum([len(s) for s in stations])[:-1])):
            if obj.name=="Scalp | Hairline feathering":
                # Seat the emergence at the turned forehead in the stern pose.
                # Follow the local scalp ray, tapering to zero along the shaft.
                _,_,_,arc = strand_layout(obj,points)
                radial = points-np.asarray(ORIGIN)
                unit = radial/np.linalg.norm(radial,axis=1)[:,None]
                part -= .000055*unit*(1-smoothstep(.00028,.0016,arc))[:,None]
            write_offset(obj,part)
    finally:
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = previous_scene
        bpy.context.view_layer.update()
