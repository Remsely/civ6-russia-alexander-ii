"""Fit the fleshy brow ridge and its underside to the registered head drawing."""
import json
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from facial_pose import STERN, skin_surface
from portrait_brow_arch import PROFILE
from portrait_brow_socket_fit import blur
from portrait_expression_lines import HEIGHT_RANGE, cheek_tracks, crease
from portrait_lid_likeness import add_field
from portrait_lid_surface import lid_coordinates
from portrait_oblique_orbit import chart, quintic, read_depth, sample


MARKER = "1860s | Superciliary soft tissue"
TRACES = Path(__file__).with_name("portrait_orbit_traces.json")


def fit_glabellar_folds():
    image = bpy.data.images["Portrait | Sculpted expression lines"]
    if image.get(MARKER):
        return
    width,height = image.size
    pixels = np.empty((height,width,4),dtype=np.float32)
    image.pixels.foreach_get(pixels.ravel())
    old = np.zeros((height,width),dtype=np.float32)
    cheek_tracks(old,{0:.93,1:.86})
    new = np.zeros_like(old)
    # Registered skin UVs of the oblique boundaries of the two corrugators.
    # The creases narrow as they ascend towards the forehead midline.
    right = [(247.99,221.74),(246.03,232.82),(242.12,241.35),(238.13,243.51),(233.08,249.76)]
    left = [(264.01,222.06),(265.94,233.11),(269.82,240.27),(273.72,242.40),(277.73,248.54)]
    crease(new,right,.000089,1.08,2.1)
    crease(new,left,.000082,1.16,4.2)
    pixels[::-1,:,0] += (new-old)/HEIGHT_RANGE
    image.pixels.foreach_set(pixels.ravel())
    image.update()
    image.pack()
    image[MARKER] = True


def interpolate(trace, x):
    a,b = np.asarray(trace).T
    return np.interp(x,a,b)


def orbital_field(surface):
    trace = json.loads(TRACES.read_text())["head-front"]
    cols = np.arange(-116.,117.)
    rows = np.arange(195.,285.)
    y = rows[:,None]
    u = abs(cols)
    depth = read_depth(surface,cols,rows)
    def bilateral(lines):
        return np.where(cols<0,interpolate(lines[0],255.5+cols),interpolate(lines[1],255.5+cols))
    rim = bilateral(trace["rim"])
    crease = bilateral(trace["fold"][::2])
    wet = bilateral(trace["aperture"][::2])
    # Exclude the socket behind the opening from the surface fit; the
    # descending temporal hood and the nasal bridge remain exterior skin.
    in_eye = quintic(27,39,u)*(1-quintic(79,92,u))
    valid = 1-in_eye*quintic(wet-2,wet-.3,y)
    def fair(sx,sy):
        coverage = blur(blur(valid,sy,0),sx,1)
        return blur(blur(depth*valid,sy,0),sx,1)/np.maximum(.001,coverage)
    rounded = fair(6.6,6.1)
    across = quintic(10,26,u)*(1-quintic(99,114,u))
    t = (y-rim)/(crease-rim)
    # The frontal eminence rolls onto the bony margin, then falls away to
    # the tarsal crease. Its broad medial head tapers into the temporal hood.
    center = rim + .43*(crease-rim)
    sigma = np.where(y<center,9.8,5.75)
    head = np.exp(-.5*((y-center)/sigma)**2)
    inner = np.exp(-.5*((u-30)/18.5)**2)
    tail = quintic(69,91,u)
    bank = (.00160+.00065*inner+.00046*tail)*head
    socket = -.00048*np.exp(-.5*((t-.94)/.22)**2)
    area = across*quintic(210,225,y)*(1-quintic(crease-.5,crease+4.0,y))
    brow = area*(bank+socket+.79*np.clip(rounded-depth,-.0017,.0019))

    # Several converging bumps made the neutral glabella look contracted.
    # Fair their slopes and leave one paired oblique corrugator boundary.
    inner_area = (1-quintic(24,43,u))*quintic(207,222,y)*(1-quintic(250,260,y))
    smoothed = fair(8.7,6.7)
    axis = 8.2+.33*(y-218)
    crease_run = np.exp(-.5*((y-237)/13.9)**2)
    furrow = -.00043*np.exp(-.5*((u-axis)/3.35)**2)
    cushion = .00067*np.exp(-.5*((u-axis-6.)/7.8)**2)
    glabella = inner_area*(.98*np.clip(smoothed-depth,-.0017,.00165)+(cushion+furrow)*crease_run)

    # Reconnect the short lateral creases through a broad descending bank.
    outer = quintic(72,86,u)*(1-quintic(102,115,u))
    fan = outer*quintic(244,254,y)*(1-quintic(crease+3.1,crease+8,y))
    turn = np.exp(-.5*((y-(crease-4.9))/4.2)**2)
    temple = fan*(.78*np.clip(rounded-depth,-.0012,.0016)+.00077*turn)
    return (cols,rows,brow+glabella+temple),(cols,rows,depth)


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    window = bpy.context.window
    rig = work.objects["Alexander II | Audience rig"]
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    previous,frame,level,pose = window.scene,work.frame_current,sculpt.levels,rig.data.pose_position
    group = body.modifiers[PROFILE].node_group
    sources = {len(n.inputs["Object"].default_value.data.vertices):n for n in group.nodes
               if n.bl_idname=="GeometryNodeObjectInfo"}
    moves = {}
    for node in group.nodes:
        if node.bl_idname=="GeometryNodeSetPosition":
            condition = node.inputs["Selection"].links[0].from_node
            count = next(pin.default_value for pin in condition.inputs if pin.enabled and pin.name=="B")
            moves[count] = node
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        tree = BVHTree.FromPolygons(*skin_surface(body,triangles=True),all_triangles=True)
        field,visible_depth = orbital_field(tree)
        forward = np.linalg.inv(np.asarray(body.matrix_world)[:3,:3])[:,0]
        keys = body.data.shape_keys.key_blocks
        for lod in range(sculpt.render_levels+1):
            sculpt.levels = lod
            bpy.context.view_layer.update()
            points = skin_surface(body)
            mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            edges = np.empty((len(mesh.edges),2),dtype="i")
            mesh.edges.foreach_get("vertices",edges.ravel())
            x,u,row = chart(points)
            delta = sample(field,u,row)*(1-quintic(.0008,.0028,abs(x-sample(visible_depth,u,row))))
            if lod==1:
                # The intermediate cage uses a broad face across the medial
                # overhang and upper orbit. At grazing angles it occludes
                # more of the globe than the curved render surface does.
                inside = quintic(8,18,abs(u))*(1-quintic(30,44,abs(u)))
                roll = quintic(244,252,row)*(1-quintic(259,269,row))
                delta *= 1-.72*inside*roll
            mobile = {}
            for side,sign in (("R",-1),("L",1)):
                eye = np.asarray(work.objects["Eye."+side].matrix_world.translation)
                distance,_ = lid_coordinates(points,edges,eye,sign,subdivision=lod)
                delta *= quintic(.00165,.00380,distance)
                mobile[side] = (1-quintic(.004,.0084,distance))*quintic(238,250,row)
            medial = (1-quintic(30,53,abs(u)))*quintic(204,222,row)
            source,move = sources[len(points)],moves[len(points)]
            vectors = delta[:,None]*forward
            add_field(group,source,move,vectors,"Brow pad and neutral glabella")
            add_field(group,source,move,-vectors*medial[:,None],"Medial brow contraction",
                      keys[STERN],"s*s*(3-2*s)",driver_name="s")
            for side in ("R","L"):
                weight = mobile[side]*(1-medial)
                add_field(group,source,move,-vectors*weight[:,None],"Mobile brow hood "+side,
                          keys["Blink."+side],"blink*blink*(3-2*blink)")
        body[MARKER] = True
    finally:
        sculpt.levels = level
        rig.data.pose_position = pose
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
