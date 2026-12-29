"""Carry the lid margins over the cornea as the portrait looks up or down."""
import bpy
import numpy as np

from portrait_eye_registration import FRONT_Z, PIXEL
from portrait_oblique_orbit import quintic


MARKER = "1860s | Vertical gaze follow"


def install(work, body, side, sign):
    name = "Upper lid | Vertical gaze " + side
    data = bpy.data.lattices.new(name)
    # B-spline cages extrapolate their boundary outside the box. Leave
    # stationary control rings beyond each end of the moving skin, so a
    # change of gaze cannot carry through to the nose, lips or neck.
    data.points_u, data.points_v, data.points_w = 15, 33, 41
    data.interpolation_type_u = data.interpolation_type_v = data.interpolation_type_w = 'KEY_BSPLINE'
    cage = bpy.data.objects.new(name, data)
    body.users_collection[0].objects.link(cage)
    center = np.array([.077, sign*.0197, .926])
    step = np.array([.0043, .00086, .00065])
    cage.location, cage.scale = center, step
    cage.hide_render = cage.hide_select = True
    cage.display_type = 'WIRE'
    for scene in bpy.data.scenes:
        for layer in scene.view_layers:
            if cage.name in layer.objects:
                cage.hide_set(True, view_layer=layer)

    coordinates = np.empty(3*len(data.points), dtype='f')
    data.points.foreach_get("co", coordinates)
    local = coordinates.reshape(-1, 3)
    x, y, z = (center + local*step).T
    u = sign*y/PIXEL
    row = 361.5 - (z-FRONT_Z)/PIXEL
    margin = np.interp(u, (26,35,42,49,56,63,70,76,82),
                          (270,268,265,261.4,259,259.2,261.75,265.5,269))
    dist = row - margin
    upper = quintic(-11,-3,dist)*(1-quintic(1,7,dist))
    lower_margin = np.interp(u, (27,39,50,59,68,76,82),
                                (270,273,275.5,276.8,276.2,274.4,271.5))
    below = row-lower_margin
    lower = quintic(-5,-.5,below)*(1-quintic(1.5,12,below))
    weight = (quintic(27,44,u)*(1-quintic(68,82,u)) * np.maximum(upper, .32*lower)
              * quintic(.060,.074,x)*(1-quintic(.088,.096,x)))
    # Rotate the dry and wet surfaces together about the globe's lateral
    # axis. The lower margin follows more gently to retain its rounded
    # contact with the globe. The two canthi and brow remain fixed.
    eye = work.objects["Eye."+side].matrix_world.translation
    angle = .084*weight
    dx, dz = x-eye.x, z-eye.z
    shift = np.zeros_like(local)
    shift[:,0] = (np.cos(angle)-1)*dx - np.sin(angle)*dz
    shift[:,2] = np.sin(angle)*dx + (np.cos(angle)-1)*dz
    data.points.foreach_set("co_deform", np.asarray(local+shift/step, dtype='f').ravel())
    modifier = body.modifiers.new(name, 'LATTICE')
    modifier.object = cage
    first_rig = next(i for i, item in enumerate(body.modifiers) if item.type == 'ARMATURE')
    body.modifiers.move(len(body.modifiers)-1, first_rig)
    driver = modifier.driver_add("strength").driver
    for varname, id_type, owner, path in (
        ("pitch","OBJECT",work.objects["Eyes | Gaze"],'["Pitch"]'),
        ("blink","KEY",body.data.shape_keys,'key_blocks["Blink.'+side+'"].value'),
    ):
        var = driver.variables.new()
        var.name = varname
        var.targets[0].id_type = id_type
        var.targets[0].id = owner
        var.targets[0].data_path = path
    driver.expression = "max(-1,min(1,pitch/0.22))*(1-blink)**2"


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    for side, sign in (("R",-1),("L",1)):
        install(work, body, side, sign)
    body[MARKER] = True
