"""Shade the exposed edge of the lower eyelid from its anatomical surface coordinates."""
import bpy
import numpy as np

from facial_pose import skin_surface, smoothstep
from portrait_brow_arch import PROFILE
from portrait_eye_registration import PIXEL
from portrait_lid_surface import lid_coordinates


FIELD = "Portrait | Lower lid margin coordinates"


def margin_coordinates(points, edges, work, lod):
    field = np.zeros_like(points, dtype="f")
    field[:,0] = 9.
    for side, sign in (("L",1),("R",-1)):
        globe = work.objects["Eye."+side].matrix_world.translation
        distance, rim = lid_coordinates(points,edges,np.asarray(globe),sign,subdivision=lod)
        near = np.flatnonzero(abs(distance) < .0045)
        # Parameter 5 is the lateral canthus and 18 the medial canthus
        # on the 24-edge base ring. Fade out at the junctions with the upper lid.
        nearest = np.argmin(((points[near,None,:]-points[rim])**2).sum(axis=2),axis=1)
        station = nearest/(1<<lod)
        field[near,0] = np.clip(distance[near]/PIXEL,-8.,9.)
        # The nearest rim station spans a fan of skin at the inner corner.
        # Feather towards the corner itself so the pigment does not continue
        # across that fan onto the nasal sidewall.
        canthus = points[rim[18*(1<<lod)],1]
        lateral = (points[near,1]-canthus)*sign/PIXEL
        field[near,1] = (smoothstep(4.5,7.3,station)*(1-smoothstep(17.6,19.1,station))
                         * smoothstep(.7,8.,lateral) * (.74+.26*smoothstep(7,15,station)))
    return field


def sample_coordinates(tree, source, values, frame, level):
    table = source.inputs["Object"].default_value.data
    attribute = table.attributes.new(FIELD,"FLOAT_VECTOR","POINT")
    attribute.data.foreach_set("vector",values.ravel())
    table.update()
    nodes, wire = tree.nodes, tree.links.new
    named = nodes.new("GeometryNodeInputNamedAttribute")
    named.parent, named.location = frame, (0,-195*level)
    named.data_type = "FLOAT_VECTOR"
    named.inputs["Name"].default_value = FIELD
    sampler = nodes.new("GeometryNodeSampleIndex")
    sampler.parent, sampler.location = frame, (225,-215*level)
    sampler.domain, sampler.data_type = "POINT","FLOAT_VECTOR"
    wire(source.outputs["Geometry"],sampler.inputs["Geometry"])
    wire(named.outputs["Attribute"],sampler.inputs["Value"])
    index = next(n for n in nodes if n.bl_idname=="GeometryNodeInputIndex")
    wire(index.outputs[0],sampler.inputs["Index"])
    return sampler.outputs["Value"]


def store_coordinates(tree, banks, frame):
    wire = tree.links.new
    result = next(n for n in tree.nodes if n.bl_idname=="NodeGroupOutput" and n.is_active_output)
    dest = next(pin for pin in result.inputs if pin.type=="GEOMETRY")
    original = dest.links[0].from_socket
    choice = None
    for level,(match,field) in enumerate(banks):
        switch = tree.nodes.new("GeometryNodeSwitch")
        switch.input_type = "VECTOR"
        switch.parent, switch.location = frame, (430+level*165,-215*level)
        wire(match,switch.inputs["Switch"])
        if choice is not None:
            wire(choice,switch.inputs["False"])
        wire(field,switch.inputs["True"])
        choice = switch.outputs[0]
    store = tree.nodes.new("GeometryNodeStoreNamedAttribute")
    store.parent, store.location = frame, (980,-75)
    store.label, store.domain, store.data_type = FIELD, "POINT", "FLOAT_VECTOR"
    store.inputs["Name"].default_value = FIELD
    wire(original,store.inputs["Geometry"])
    wire(choice,store.inputs["Value"])
    wire(store.outputs["Geometry"],dest)


def shade(material):
    mat = material.node_tree
    bsdf = next(n for n in mat.nodes if n.type=="BSDF_PRINCIPLED")
    tree = bpy.data.node_groups.new("Portrait | Lower lid waterline","ShaderNodeTree")
    nodes, wire = tree.nodes, tree.links.new
    group = mat.nodes.new("ShaderNodeGroup")
    group.node_tree, group.label = tree, "Lower lid waterline"
    group.location = (bsdf.location.x-240,bsdf.location.y+350)
    names = ("Base Color","Roughness","Specular IOR Level")
    for name in names:
        kind = "NodeSocketColor" if name=="Base Color" else "NodeSocketFloat"
        for direction in ("INPUT","OUTPUT"):
            tree.interface.new_socket(name=name,in_out=direction,socket_type=kind)
        socket = bsdf.inputs[name]
        if socket.is_linked:
            mat.links.new(socket.links[0].from_socket,group.inputs[name])
        else:
            group.inputs[name].default_value = socket.default_value
        mat.links.new(group.outputs[name],socket)
    source = nodes.new("NodeGroupInput")
    result = nodes.new("NodeGroupOutput")
    source.location,result.location = (-180,260),(430,140)
    attr = nodes.new("ShaderNodeAttribute")
    attr.location = (-930,0)
    attr.attribute_name = FIELD
    separate = nodes.new("ShaderNodeSeparateXYZ")
    separate.location = (-725,0)
    wire(attr.outputs["Vector"],separate.inputs[0])

    def weight(label, dry_start, dry_end, y):
        fade = nodes.new("ShaderNodeMapRange")
        fade.label = label
        fade.location = (-520,y)
        fade.interpolation_type = "SMOOTHERSTEP"
        for socket, v in zip(("From Min","From Max","To Min","To Max"),(dry_start,dry_end,1.,0.)):
            fade.inputs[socket].default_value = v
        wire(separate.outputs["X"],fade.inputs["Value"])
        bound = nodes.new("ShaderNodeMath")
        bound.location = (-300,y)
        bound.operation = "MULTIPLY"
        wire(fade.outputs[0],bound.inputs[0])
        wire(separate.outputs["Y"],bound.inputs[1])
        return bound.outputs[0]

    pigment = weight("Mucocutaneous junction",1.65,6.2,0)
    moisture = weight("Moist edge along the sclera",.50,3.7,-260)
    def blend(socket_name, fac, goal, y):
        mix = nodes.new("ShaderNodeMix")
        mix.location = (65,y)
        mix.data_type = "RGBA" if socket_name=="Base Color" else "FLOAT"
        mix.label = "Lid margin • "+socket_name
        a,b = [next(p for p in mix.inputs if p.name==name and p.enabled) for name in ("A","B")]
        wire(source.outputs[socket_name],a)
        b.default_value = goal
        wire(fac,mix.inputs[0])
        wire(next(p for p in mix.outputs if p.enabled),result.inputs[socket_name])
    blend("Base Color",pigment,(.56,.199,.157,1),240)
    blend("Roughness",moisture,.255,0)
    blend("Specular IOR Level",moisture,.46,-220)


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(FIELD):
        return
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    tree = body.modifiers[PROFILE].node_group
    tables = {len(n.inputs["Object"].default_value.data.vertices):n for n in tree.nodes
              if n.bl_idname=="GeometryNodeObjectInfo"}
    moves = {}
    for n in tree.nodes:
        if n.bl_idname=="GeometryNodeSetPosition":
            condition = n.inputs["Selection"].links[0].from_node
            count = next(pin.default_value for pin in condition.inputs if pin.enabled and pin.name=="B")
            moves[count] = n
    rig = work.objects["Alexander II | Audience rig"]
    window = bpy.context.window
    previous, frame, level, pose = window.scene, work.frame_current, sculpt.levels, rig.data.pose_position
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        frame_node = tree.nodes.new("NodeFrame")
        frame_node.label = "Registered lower lid margins"
        frame_node.location = (375,-1450)
        banks = []
        for lod in range(sculpt.render_levels+1):
            sculpt.levels = lod
            bpy.context.view_layer.update()
            points = skin_surface(body)
            mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            edges = np.empty((len(mesh.edges),2),dtype="i")
            mesh.edges.foreach_get("vertices",edges.ravel())
            values = margin_coordinates(points,edges,work,lod)
            field = sample_coordinates(tree,tables[len(points)],values,frame_node,lod)
            banks.append((moves[len(points)].inputs["Selection"].links[0].from_socket,field))
        store_coordinates(tree,banks,frame_node)
        shade(body.material_slots[0].material)
        body[FIELD] = True
    finally:
        sculpt.levels = level
        rig.data.pose_position = pose
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
