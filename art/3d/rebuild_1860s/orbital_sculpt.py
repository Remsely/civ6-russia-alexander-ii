"""Sculpt the orbital folds against the registered frontal portrait at Multires L2."""
import bpy
import numpy as np

from facial_pose import smoothstep
from face_sculpt import positions
from portrait_skin import coordinates


def fold(points, u):
    """Interpolate a hand-traced crease without corners at its control points."""
    x, y = np.asarray(points, dtype=float).T
    m = np.gradient(y, x)
    i = np.clip(np.searchsorted(x, u) - 1, 0, len(x) - 2)
    span = x[i + 1] - x[i]
    t = np.clip((u - x[i]) / span, 0, 1)
    return ((2*t**3 - 3*t*t + 1)*y[i] + (t**3-2*t*t+t)*span*m[i]
            + (-2*t**3 + 3*t*t)*y[i+1] + (t**3-t*t)*span*m[i+1])


def displacement(p):
    u, row = coordinates(p)
    side = np.sign(p[:, 1])
    # Distances from the midline and scanlines on heads/front.png, at 512 x 724.
    lid = fold(((19,266),(30,259),(45,255),(59,254),(72,256),(83,261),
                (91,269),(98,273),(105,272),(112,268)), u)
    bag = fold(((22,275),(31,282),(45,288),(59,291),(71,290),(80,286),
                (88,280),(96,278),(106,280),(113,281)), u)
    nose = fold(((17,284),(28,288),(43,296),(60,299),(76,304)), u)
    def ridge(curve, centre, radius):
        return np.exp(-.5*((row-curve-centre)/radius)**2)
    def window(a, b, c, d):
        return smoothstep(a,b,u)*(1-smoothstep(c,d,u))

    # The mobile pretarsal lid sits anterior to the supratarsal crease.
    # At the outer corner the fold rolls down onto the cheek and then turns up.
    hood = window(18,29,101,115)
    depth = hood*(.00077*ridge(lid,-4.0,3.4) - .00082*ridge(lid,0,2.3)
                  + .00046*ridge(lid,3.0,2.3))
    outer = window(77,88,101,114)
    depth += outer*(.00028*ridge(lid,4.1,3.0) - .00022*ridge(lid,7.0,2.2))
    # The under-eye pad ends in a curved lid-cheek junction. A loose fold
    # follows the lower margin, with a softer transition onto the malar fat.
    under = window(21,31,83,99)
    depth += under*(.00072*ridge(bag,-5.1,4.8) - .00056*ridge(bag,0,3.1)
                    + .00020*ridge(bag,4.0,3.3))
    depth -= .00057*window(19,27,59,77)*ridge(nose,0,4.6)
    # Fade toward the side plane and exclude the unseen orbital cavity.
    strength = smoothstep(.054,.077,p[:,0])
    result = np.zeros_like(p)
    result[:,0] = depth*strength
    result[:,1] = .24*side*result[:,0]*smoothstep(65,113,u)
    return result


def build(body):
    # The supratarsal fold opens as the upper lid rolls over the eye.
    # Store its open-state displacement on the existing L2 lid lookup, so
    # each side can unfold independently into its previously fitted closure.
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    nodes, link = group.nodes, group.links.new
    by_type = {node.bl_idname: node for node in nodes}
    lookup = by_type["GeometryNodeObjectInfo"]
    table = lookup.inputs["Object"].default_value.data
    p = positions(body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data)
    if len(p) != len(table.vertices):
        raise ValueError("The orbital layer requires the registered L2 sculpt")
    field = table.attributes.new("Open lid folds", "FLOAT_VECTOR", "POINT")
    field.data.foreach_set("vector", np.asarray(displacement(p), dtype="f").ravel())
    attr = nodes.new("GeometryNodeInputNamedAttribute")
    attr.data_type = "FLOAT_VECTOR"
    attr.inputs["Name"].default_value = field.name
    sample = nodes.new("GeometryNodeSampleIndex")
    sample.data_type = "FLOAT_VECTOR"
    sample.domain = "POINT"
    link(lookup.outputs["Geometry"], sample.inputs["Geometry"])
    link(attr.outputs["Attribute"], sample.inputs["Value"])
    link(by_type["GeometryNodeInputIndex"].outputs[0], sample.inputs["Index"])
    phase = nodes.new("ShaderNodeMath")
    phase.operation = "SUBTRACT"
    phase.inputs[0].default_value = 1.0
    link(by_type["GeometryNodeSwitch"].outputs[0], phase.inputs[1])
    release = nodes.new("ShaderNodeMath")
    release.operation = "MULTIPLY"
    link(phase.outputs[0], release.inputs[0])
    link(phase.outputs[0], release.inputs[1])
    scale = nodes.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    link(sample.outputs["Value"], scale.inputs[0])
    link(release.outputs[0], scale.inputs["Scale"])
    sculpt = nodes.new("GeometryNodeSetPosition")
    sculpt.label = "Open lid folds"
    link(by_type["GeometryNodeSetPosition"].outputs["Geometry"], sculpt.inputs["Geometry"])
    link(by_type["FunctionNodeCompare"].outputs[0], sculpt.inputs["Selection"])
    link(scale.outputs[0], sculpt.inputs["Offset"])
    link(sculpt.outputs["Geometry"], by_type["NodeGroupOutput"].inputs["Geometry"])
    bpy.context.view_layer.update()
