"""Shape the outer junction of the two lid margins on the registered skin."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from facial_pose import skin_surface
from portrait_brow_arch import PROFILE
from portrait_eye_registration import PIXEL
from portrait_lid_likeness import add_field
from portrait_oblique_orbit import chart, quintic, read_depth


MARKER = "1860s | Lateral palpebral commissure"


def corner_field(points, sign, stations, banks, center):
    x, signed, row = chart(points)
    u = sign*signed
    front = quintic(.051, .071, x)
    lateral = quintic(75, 84, u)*(1-quintic(85, 99, u))
    vertical = quintic(258, 268, row)*(1-quintic(274, 283, row))
    weight = lateral*vertical*front
    upper, lower = (np.interp(u, stations, edge) for edge in banks)
    t = np.clip((row-265.5)/10.5, 0, 1)
    # Between the turning upper and lower margins the dry commissure has
    # a shallow notch. Preserve the surface in front of this chord and
    # continuously compress the depth of the recess behind it.
    notch = .00026*np.exp(-.5*((row-271.1)/1.5)**2)
    depth = np.maximum(0, upper*(1-t) + lower*t - notch - x)
    delta = np.zeros_like(points)
    delta[:,0] = weight*.000473*np.tanh(depth/.0025)
    # The donor rim ends outside the temporal silhouette of the eyeball.
    # Bring the two lid margins together over the sloping sclera, with a
    # gradual fade into the temple and the outer third of each eyelid.
    delta[:,1] = -sign*1.8705*PIXEL*weight
    # A small pitch leads the last stretch of both margins down to the
    # outer commissure. It ends before the lateral orbital crease.
    delta[:,2] = .43*PIXEL*weight*(.11*(row-271.)-.48)

    # In the oblique tracing the commissure turns around the eyeball.
    # Carry the wet margin and its lining together around its lateral
    # quadrant. The dry skin in front of this corridor stays on the rim.
    wrap = (quintic(66,84,u)*(1-quintic(86,105,u))
            * quintic(248,267,row)*(1-quintic(275,295,row))*quintic(.049,.067,x))
    margin = quintic(256,267,row)*(1-quintic(275,286,row))
    corridor = .49*(1-quintic(.0794,.0835,x))*(.18+.82*margin)
    dx, dy = x-center[0], sign*(points[:,1]-center[1])
    angle = .53*wrap
    c, s = np.cos(angle), np.sin(angle)
    radius = 1-.101*wrap
    delta[:,0] += corridor*(radius*(c*dx-s*dy)-dx)
    delta[:,1] += sign*corridor*(radius*(s*dx+c*dy)-dy)
    delta[:,2] += corridor*PIXEL*(.95+.36*(row-268.5))*wrap
    return delta


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    rig = work.objects["Alexander II | Audience rig"]
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    window = bpy.context.window
    previous, frame, lod, pose = window.scene, work.frame_current, sculpt.levels, rig.data.pose_position
    group = body.modifiers[PROFILE].node_group
    sources = {len(n.inputs["Object"].default_value.data.vertices):n for n in group.nodes
               if n.bl_idname == "GeometryNodeObjectInfo"}
    moves = {}
    for node in group.nodes:
        if node.bl_idname == "GeometryNodeSetPosition":
            condition = node.inputs["Selection"].links[0].from_node
            count = next(pin.default_value for pin in condition.inputs if pin.enabled and pin.name == "B")
            moves[count] = node
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        surface = BVHTree.FromPolygons(*skin_surface(body,triangles=True), all_triangles=True)
        stations = np.arange(76, 96, .5)
        banks = {sign:read_depth(surface, sign*stations, (265.5,276.)) for sign in (-1,1)}
        inverse = np.linalg.inv(np.asarray(body.matrix_world)[:3,:3])
        for level in range(sculpt.render_levels+1):
            sculpt.levels = level
            bpy.context.view_layer.update()
            points = skin_surface(body)
            for side, sign in (("R",-1),("L",1)):
                center = np.asarray(work.objects["Eye."+side].matrix_world.translation)
                delta = corner_field(points, sign, stations, banks[sign], center)
                # The contacting closed plates already have a separate
                # cross-section. The open notch relaxes as that side closes.
                key = body.data.shape_keys.key_blocks["Blink."+side]
                add_field(group,sources[len(points)],moves[len(points)],delta@inverse.T,
                          "Lateral commissure "+side,key,"(1-blink)**3")
        body[MARKER] = True
    finally:
        rig.data.pose_position = pose
        sculpt.levels = lod
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
