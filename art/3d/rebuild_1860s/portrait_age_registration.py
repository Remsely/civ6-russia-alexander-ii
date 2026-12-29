"""Age the cheek compartments and register the mature skin folds to the head studies."""
import json
from pathlib import Path

import bpy
import numpy as np

from facial_pose import coordinates, skin_surface
from face_sculpt import positions
from orbital_sculpt import fold
from portrait_anatomy_finish import seat_follicles
from portrait_lid_surface import lid_coordinates
from portrait_complexion_finish import (REFERENCES, blur, ellipse, image_pixels,
                                        sample, update_image)
from portrait_materials import smooth
from portrait_skin import coordinates as project


SCULPT = "Alexander II | Infraorbital pad and cheek hollow"
SKIN = "Registered mature forehead and malar relief"
TRACES = json.loads(Path(__file__).with_name("portrait_age_landmarks.json").read_text())
FOREHEAD = TRACES["frontalis"]
PAD = TRACES["lower_pad_from_midline"]


def cheek_sculpt(body):
    keys = body.data.shape_keys
    if SCULPT in keys.key_blocks:
        return
    p = coordinates(keys.key_blocks["Alexander II | Adult facial planes"])
    u, row = project(p)
    sign = np.sign(p[:,1])
    medial_bank = np.exp(-.5*(((u-38)/16)**2+((row-311)/15)**2))
    cheekbone = np.exp(-.5*(((u-92)/22)**2+((row-309)/16)**2))
    hollow = np.exp(-.5*(((u-86)/23)**2+((row-340)/18)**2))
    cheek = .00086*cheekbone - .00066*hollow + .00062*medial_bank
    forward = smooth(.054,.077,p[:,0])
    # Changes on the coarser control cage propagate through subdivision.
    # Keep this support one ring farther from the moving lower lid. The
    # separately gated L2 pad supplies the form immediately above it.
    face = forward*smooth(284,290,row)*(1-smooth(348,366,row))
    delta = np.zeros_like(p)
    delta[:,0] = face*cheek
    delta[:,1] = face*sign*(.00040*cheekbone - .00068*hollow)
    key = body.shape_key_add(name=SCULPT,from_mix=False)
    key.data.foreach_set("co",(coordinates(keys.reference_key)+delta).astype("f").ravel())
    key.value = 1


def soften_lower_orbit(body):
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    label = "Malar pad roll"
    if group.get(label):
        return
    lookup = next(n for n in group.nodes if n.bl_idname == "GeometryNodeObjectInfo")
    table = lookup.inputs["Object"].default_value.data
    field = table.attributes["Open lid folds"]
    graph = bpy.context.evaluated_depsgraph_get()
    surface = body.modifiers["Portrait | Sculpt surface"]
    level = surface.levels
    arms = [m for m in body.modifiers if m.type == "ARMATURE" and m.show_viewport]
    try:
        surface.levels = surface.render_levels
        for mod in arms:
            mod.show_viewport = False
        bpy.context.view_layer.update()
        mesh = body.evaluated_get(graph).data
        p = positions(mesh)
        assert len(p)==len(field.data)
        u,row = project(p)
        # Relax the sharp rim in depth along the *connected* skin surface.
        # Vertices behind the eyelid are excluded by the mobile rim distance.
        edges = np.empty((len(mesh.edges),2),dtype=np.int32)
        mesh.edges.foreach_get("vertices",edges.ravel())
        span = smooth(21,33,u)*(1-smooth(78,98,u))
        support = span*smooth(276,282,row)*(1-smooth(298,310,row))*smooth(.067,.080,p[:,0])
        for side,sign in (("L",1),("R",-1)):
            centre = np.asarray(bpy.data.objects["Eye."+side].location)
            dist,_ = lid_coordinates(p,edges,centre,sign)
            support *= smooth(.0005,.0021,dist)
        base = p[:,0].copy()
        src,adj = np.concatenate((edges,edges[:,::-1])).T
        sel = support[src]>0
        src,adj = src[sel],adj[sel]
        ids = np.flatnonzero(support>0)
        degrees = np.bincount(src,minlength=len(p))
        for _ in range(64):
            total = np.bincount(src,weights=base[adj],minlength=len(p))
            base[ids] += .72*support[ids]*(total[ids]/degrees[ids]-base[ids])
        valley = fold(PAD,u)
        soft = np.exp(-.5*((row-valley+4.0)/5.8)**2)
        delta = np.zeros_like(p)
        delta[:,0] = (base-p[:,0])*.75 + .00098*soft*support
        old = np.empty_like(p)
        field.data.foreach_get("vector",old.ravel())
        field.data.foreach_set("vector",(old+delta).astype("f").ravel())
        table.update()
        group[label] = True
    finally:
        for mod in arms:
            mod.show_viewport = True
        surface.levels = level
        bpy.context.view_layer.update()


def study_fields(filename):
    ref = bpy.data.images.load(str(REFERENCES/filename),check_existing=False)
    try:
        rgb = np.maximum(image_pixels(ref)[::-1,:,:3],.018)
    finally:
        bpy.data.images.remove(ref)
    light = np.log(rgb @ [.213,.715,.072])
    # Hessian across a local furrow suppresses broad incident illumination.
    sm = blur(light,.65)
    hy,hx = np.gradient(sm)
    hyy,hyx = np.gradient(hy)
    _,hxx = np.gradient(hx)
    split = np.hypot(.5*(hxx-hyy),hyx)
    ridge = .5*(hxx+hyy)+split
    strength = np.clip((ridge-.006)/.068,0,1)*np.clip(split/(abs(ridge)+.01),0,1)
    chroma = np.log(rgb[:,:,0]/rgb[:,:,1])
    melanin = np.log(rgb[:,:,0]/rgb[:,:,2])
    return strength, chroma, np.clip(blur(melanin,.65)-blur(melanin,4.5),-.14,.14)


def forehead_relief(x, row, ridges):
    relief = np.zeros_like(x)
    for i, track in enumerate(FOREHEAD):
        xs,ys = np.asarray(track).T
        center = np.interp(x,xs,ys)
        # Let the photographed ridge select the local crest within 2 pixels
        # of the larger hand-traced path. Do not print a ruled line on skin.
        weights = [sample(ridges,x,center+k) for k in (-2,-1,0,1,2)]
        total = sum(weights)
        center = center+sum(k*w for k,w in zip((-2,-1,0,1,2),weights))/(.15+total)
        fade = smooth(xs[0],xs[0]+16,x)*(1-smooth(xs[-1]-14,xs[-1],x))
        fade *= .14+.86*np.clip(total/.62,0,1)
        distance = row-center
        relief += fade*(.080*np.exp(-.5*((distance+1.2)/1.45)**2)
                       -(.27-.018*i)*np.exp(-.5*(distance/1.06)**2))
    return relief


def finish_skin(scene, material):
    if material.get(SKIN):
        return
    albedo = bpy.data.images["Portrait • skin and vermilion"]
    surface = bpy.data.images["Portrait • surface response"]
    color, response = image_pixels(albedo), image_pixels(surface)
    w,h = albedo.size
    q = (np.arange(w)+.5)/w
    y,z = np.meshgrid((q-.5)*.15,.81+.204*(np.arange(h)+.5)/h)
    plane = scene.objects["HEAD_FRONT"]
    unit = plane.empty_display_size/plane.data.size[1]
    x = 256+y/unit
    row = 362-(z-plane.matrix_world.translation.z)/unit
    u = abs(x-256)
    ridges,chroma,melanin = study_fields("front.png")
    temple = ellipse(u,row,103,287,21,24)
    cheeks = ellipse(u,row,75,322,41,32)
    pad = ellipse(u,row,57,287,36,12)*smooth(275,281,row)
    bridge = ellipse(u,row,3,235,16,22)
    forehead = ellipse(u,row,4,178,107,58)
    chin = ellipse(u,row,0,449,44,24)
    mask = np.maximum.reduce((temple,cheeks,pad,bridge,forehead,chin))
    # The prior map has a sharply delimited blush on each malar prominence.
    # Match the broad diffuse colour to adjacent bare skin before restoring
    # small pigment variations. Leave the natural relief to the studio light.
    blush = ellipse(u,row,85,319,43,28)
    for i, neutral in enumerate((.615,.255,.148)):
        channel = color[:,:,i]
        channel += .72*blush*(neutral-blur(channel,6))
    relief = response[:,:,1]
    relief += .58*blush*(blur(relief,3.6)-relief)
    photo_ridge = sample(ridges,x,row)
    response[:,:,1] += forehead_relief(x,row,ridges)
    response[:,:,1] -= photo_ridge*(.28*temple+.15*cheeks+.245*pad+.16*bridge+.09*chin)
    # Pigmentation uses opponent colour, not luminance. A diffuse darkening
    # from the light over the eyes cannot enter through this transfer.
    median = np.median(chroma[140:208,177:329])
    wide = np.clip(sample(blur(chroma,3)-median,x,row),-.15,.22)
    fine = np.clip(sample(chroma-blur(chroma,5),x,row),-.09,.09)
    blood = mask*(.37*wide+.78*fine)*(1-.42*blush)
    color[:,:,:3] *= np.exp(blood[:,:,None]*[.15,-.54,-.74])
    # Local red/blue density tracks sun pigmentation without baking the
    # study's light direction. Both warm and pale islands are retained.
    marks = sample(melanin,x,row)*np.maximum.reduce((1.50*forehead,.48*cheeks,
                            .67*temple,.82*chin,.62*bridge,.35*pad))
    color[:,:,:3] *= np.exp(-marks[:,:,None]*[.21,.63,1.18])
    # The exposed central lower lip in the target has more vermilion than
    # the pale skin immediately below it. Keep the edge from the existing UV.
    vermilion = ellipse(u,row,0,403,22,6.4)
    color[:,:,:3] *= np.exp(vermilion[:,:,None]*[.16,.035,.015])
    update_image(albedo,color)
    update_image(surface,response)

    atlas = bpy.data.images["Portrait • lateral skin detail"]
    data = image_pixels(atlas)
    aw, ah = atlas.size
    rr,xx = np.mgrid[:ah,:aw//2]
    for i,name in enumerate(("profile-nose-right.png","profile-nose-left.png")):
        ridge,chroma,melanin = study_fields(name)
        advance = xx if i==0 else aw//2-1-xx
        orbit = ellipse(advance,rr,335,289,33,24)
        brow = ellipse(advance,rr,343,196,38,44)
        malar = ellipse(advance,rr,332,325,34,27)
        temple = ellipse(advance,rr,299,247,27,37)
        mask = np.maximum.reduce((orbit,brow,malar,temple))
        tile = data[::-1,i*(aw//2):(i+1)*(aw//2)]
        tile[:,:,1] -= (.24*brow+.39*orbit+.22*malar+.16*temple)*ridge
        # The longest oblique cheek fan on a true profile runs downward
        # toward the zygoma, unlike the almost horizontal eyelid crease.
        for shift,strength in ((-6,.11),(0,.16),(6,.10)):
            path = np.array(((316,311),(327,293),(338,282),(347,279),(356,281),(369,283)))
            trace = fold(path, advance)
            influence = smooth(316,328,advance)*(1-smooth(357,369,advance))
            track = rr-trace-shift*(1-smooth(329,364,advance))
            tile[:,:,1] -= strength*influence*np.exp(-.5*(track/1.1)**2)
        tile[:,:,0] += mask*(np.clip(chroma-blur(chroma,10),-.18,.18)*.38+melanin*.40)
    update_image(atlas,data)
    material[SKIN] = True


def apply(scene):
    body = scene.objects["Alexander II | Body"]
    if SCULPT not in body.data.shape_keys.key_blocks:
        surface = body.modifiers["Portrait | Sculpt surface"]
        level = surface.levels
        try:
            surface.levels = surface.render_levels
            bpy.context.view_layer.update()
            neutral, triangles = skin_surface(body, triangles=True)
            cheek_sculpt(body)
            soften_lower_orbit(body)
            bpy.context.view_layer.update()
            seat_follicles(scene,neutral,triangles,skin_surface(body)-neutral)
        finally:
            surface.levels = level
            bpy.context.view_layer.update()
    finish_skin(scene,body.material_slots[0].material)
