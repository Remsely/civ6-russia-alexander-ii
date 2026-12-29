"""Model a rounded transition between the dry lower eyelid and the malar cheek."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from facial_pose import skin_surface
from portrait_brow_arch import PROFILE
from portrait_lid_likeness import add_field
from portrait_oblique_orbit import chart, quintic, read_depth, sample


MARKER = "1860s | Lower eyelid to cheek"


def lower_sections(surface, side):
    sign = 1 if side == "L" else -1
    columns = np.arange(21, 101, dtype=float)
    rows = np.arange(271., 319., .5)
    depth = read_depth(surface, sign*columns, rows)
    wet = np.interp(columns, (21,33,40,47,54,60,67,74,81,90,100),
                    (271,271,273,274,275.1,275.7,275.2,274,272,271,271))
    correction = np.zeros_like(depth)
    for i, lip in enumerate(wet):
        begin, end = lip + 2.2, lip + 26
        anterior, inferior = np.interp([begin, end], rows, depth[:,i])
        t = np.clip((rows-begin)/(end-begin), 0, 1)
        # A convex pad blends into the cheek below the mobile contact margin.
        rounded = anterior+(inferior-anterior)*t + .00185*np.sin(np.pi*t)**1.35
        blend = quintic(0, .15, t) * (1-quintic(.70, 1, t))
        correction[:,i] = .86 * np.clip(rounded-depth[:,i], -.00165, .0022) * blend
    for _ in range(3):
        extended = np.pad(correction, ((0,0),(1,1)), mode="edge")
        correction = (extended[:,:-2] + 2*correction + extended[:,2:])/4
    return (columns, rows, correction), (columns, rows, depth)


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    original = sculpt.levels
    group = body.modifiers[PROFILE].node_group
    sources = {len(node.inputs["Object"].default_value.data.vertices): node for node in group.nodes
               if node.bl_idname == "GeometryNodeObjectInfo"}
    moves = {}
    for node in group.nodes:
        if node.bl_idname == "GeometryNodeSetPosition":
            condition = node.inputs["Selection"].links[0].from_node
            count = next(pin.default_value for pin in condition.inputs if pin.enabled and pin.name == "B")
            moves[count] = node
    try:
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        surface = BVHTree.FromPolygons(*skin_surface(body,triangles=True), all_triangles=True)
        sections = {side: lower_sections(surface, side) for side in ("R","L")}
        local_forward = np.linalg.inv(np.asarray(body.matrix_world)[:3,:3])[:,0]
        for level in range(sculpt.render_levels+1):
            sculpt.levels = level
            bpy.context.view_layer.update()
            points = skin_surface(body)
            x, u, row = chart(points)
            for side,(delta,front) in sections.items():
                column = u if side == "L" else -u
                strength = quintic(27,42,column)*(1-quintic(77,94,column))*quintic(.056,.075,x)
                strength *= 1-quintic(.001,.0035,abs(x-sample(front,column,row)))
                shift = sample(delta,column,row)*strength
                key = body.data.shape_keys.key_blocks["Blink."+side]
                add_field(group,sources[len(points)],moves[len(points)],shift[:,None]*local_forward,
                          "Lower pad roll "+side,key,"(1-blink)*(1-blink)")
        body[MARKER] = True
    finally:
        sculpt.levels = original
        bpy.context.view_layer.update()
