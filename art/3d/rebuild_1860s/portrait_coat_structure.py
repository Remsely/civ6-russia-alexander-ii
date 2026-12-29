"""Tailor the shared dress tunic after portrait figure registration.

Dimensions use the source scene's unit figure height. X is forward, Y is
Alexander's left. The body turnaround sets the anatomical envelope. The four
uniform views guide the chest-to-waist taper and skirt flare; Tyurin's portrait
and the audience reference guide the folds at the sleeve and belt.
"""

from math import atan2, exp, hypot, pi

from mathutils import Vector


COAT = "Tunic | Broadcloth body"
BODY = "Alexander II | Body"
STATE = "portrait_coat_structure"


def _ease(a, b, value):
    t = min(1., max(0., (value - a) / (b - a)))
    return t * t * (3. - 2. * t)


def _bell(center, width, value):
    return exp(-((value - center) / width) ** 2)


def _torso_falloff(point):
    _, y, z = point
    # Leave the cap and sleeve free of waist shaping, including the diagonal
    # armscye where the bodice and sleeve have a common seam.
    side = _ease(.60, .77, z)
    lock = 1. - _ease(.104 + .012 * side, .133 + .010 * side, abs(y))
    return lock * (1. - _ease(.766, .801, z))


def _body_fit(point):
    x, y, z = point
    torso = _torso_falloff(point)
    # The belly's central profile in the body turnaround rises smoothly to
    # the ribs. Take a shallow amount from the source bulge below the ribs.
    front = _ease(.057, .102, x) * _bell(.625, .066, z)
    waist = Vector((-torso * .0053 * front, 0., 0.))
    # The garment is already close to skin across the pectorals and blades.
    # Move those sections together and keep the established clothing ease.
    chest = _ease(.652, .689, z)
    blade = (1. - _ease(-.005, .035, x)) * _ease(.641, .670, z)
    return waist.lerp(_bodice_fit(point), max(chest, blade))


def _bodice_fit(point):
    x, y, z = point
    torso = _torso_falloff(point)
    front = _ease(.045, .102, x)
    rear = 1. - _ease(-.026, .027, x)
    # Press the center front and taper the lower ribs into the waist. The
    # extra ease over the chest remains broad just under the scarlet facing.
    take_in = .0118 * _bell(.609, .095, z) + .0019 * _bell(.672, .042, z)
    chest = .0016 * _bell(.752, .027, z) * _bell(.063, .033, abs(y))
    # Flatten the upper back through the blade, tapering the correction
    # toward the side panel where the cloth is already close to the body.
    back = .0101 * _bell(.729, .056, z) * (1. - _ease(.032, .111, abs(y)))
    lateral = .039 * _bell(.638, .071, z) + .015 * _bell(.548, .044, z)
    return Vector((torso * (front * (chest - take_in) + rear * back),
                   -torso * lateral * y, 0.))


def _skirt_fit(point):
    x, y, z = point
    if z >= .592:
        return Vector((0., 0., 0.))
    # The back panels hang past the seat with a continuous flare. Reduce the
    # bump at the high hip and let the hem emerge behind the legs.
    high_hip = .0061 * _bell(.543, .041, z)
    flare = .0047 * _bell(.448, .058, z)
    back = (1. - _ease(-.039, .035, x)) * (high_hip - flare)
    angle = atan2(y * .74, x - .034)
    fall = _ease(.578, .452, z)
    # Sparse folds descend from the waist seam and angle over the thighs.
    # Each roll has a broad shoulder and a narrow, shallow return.
    folds = 0.
    for line, drift, width, height in (
        (.45, .25, .12, .0044), (-.47, -.18, .13, .0039),
        (2.25, -.23, .13, .0048), (-2.32, .18, .14, .0040),
    ):
        center = line + drift * fall
        offset = (angle - center + pi) % (2 * pi) - pi
        folds += height * (_bell(0., width, offset) - .35 * _bell(.14, width, offset))
    radius = hypot(x - .034, y)
    radial = Vector((x - .034, y, 0.)) / max(radius, .001)
    # Fade only the panel relief at the opening braids and rear vent.
    folds *= fall * _ease(.012, .034, abs(y))
    return ((radial * folds + Vector((back, 0., 0.))) * _torso_falloff(point)
            * (1. - _ease(.567, .592, z)))


def _sleeve_fit(point):
    x, y, z = point
    # Elbow-section centers measured on the rest cage, between sleeve cap
    # and cuff. Folds stay above the scarlet cuff and away from the armscye.
    if not .568 < z < .691:
        return Vector((0., 0., 0.))
    center_y = .169 + .49 * (.622 - z)
    front, outside = x - .014, abs(y) - center_y
    radius = hypot(front, outside)
    if radius < .008:
        return Vector((0., 0., 0.))
    radial = Vector((front, outside if y > 0 else -outside, 0.)) / radius
    fore, outer = front / radius, outside / radius
    bend = .54 + .46 * _ease(-.32, .75, -outer + .42 * fore)
    cuff = _ease(.568, .601, z)
    # Two oblique compression rolls from the elbow toward the outer sleeve.
    # The shallow troughs keep the valleys clear of the moving forearm.
    upper = z - (.649 + .013 * fore - .004 * outer)
    lower = z - (.611 + .008 * fore + .004 * outer)
    relief = .0044 * _bell(0., .011, upper) - .0010 * _bell(.015, .008, upper)
    relief += .0034 * _bell(0., .011, lower) - .0008 * _bell(-.014, .008, lower)
    return radial * (cuff * bend * relief)


def _sleeve_crease(point):
    x, y, z = point
    if not .579 < z < .683:
        return 0.
    forward = x - .014
    across = abs(y) - (.169 + .49 * (.622 - z))
    radius = hypot(forward, across)
    if radius < .008:
        return 0.
    toward_front, u = forward / radius, across / radius
    front = _ease(-.17, .58, toward_front)
    # The long upper fold follows the diagonal line of tension. The two
    # shorter ones close in on the inside of the elbow and fade over the arm.
    height = 0.
    for center, slope, origin, width, crest in (
        (.646, .020, .04, .97, .0049),
        (.623, .017, -.15, .78, .0040),
        (.602, .015, -.25, .59, .0029),
    ):
        t = (u - origin) / width
        fade = 1. - _ease(.52, 1., abs(t))
        distance = z - center - slope * u - .003 * t * t
        height += crest * fade * (_bell(0., .0047, distance)
                                 - .32 * _bell(-.0056, .0040, distance))
    return front * height


def _add_sleeve_pleats(coat):
    import bpy
    import numpy as np

    # Sample narrow folds on a locally flat subdivision of the fitted wool.
    # Keep the tailored cage, weights and smoothing editable underneath it.
    following = [item for item in coat.modifiers if item.type in {"ARMATURE", "SOLIDIFY"}]
    insert = min(list(coat.modifiers).index(item) for item in following)
    resolution = coat.modifiers.new("Tunic | Fold sampling", "SUBSURF")
    resolution.subdivision_type = "SIMPLE"
    resolution.levels = resolution.render_levels = 1
    coat.modifiers.move(len(coat.modifiers) - 1, insert)
    enabled = [item.show_viewport for item in following]
    try:
        for item in following:
            item.show_viewport = False
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        evaluated = coat.evaluated_get(graph).data
        sleeves = {coat.vertex_groups[name].index for name in ("Sleeve.L", "Sleeve.R")}
        delta = np.zeros((len(evaluated.vertices), 3), dtype="f")
        for vertex in evaluated.vertices:
            if any(g.group in sleeves and g.weight > .5 for g in vertex.groups):
                delta[vertex.index] = vertex.normal * _sleeve_crease(vertex.co)
    finally:
        for item, on in zip(following, enabled):
            item.show_viewport = on

    # Same point lookup as the portrait sculpt. A topology change disables
    # the sampled relief instead of assigning an unrelated point offset.
    table = bpy.data.meshes.new("Tunic | Sleeve folds")
    table.vertices.add(len(delta))
    table.vertices.foreach_set("co", delta.ravel())
    table.update()
    offsets = bpy.data.objects.new(table.name, table)
    group = bpy.data.node_groups.new("Tunic | Sleeve folds", "GeometryNodeTree")
    group.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, link = group.nodes, group.links.new
    source = nodes.new("NodeGroupInput")
    output = nodes.new("NodeGroupOutput")
    obj = nodes.new("GeometryNodeObjectInfo")
    obj.inputs["Object"].default_value = offsets
    sample = nodes.new("GeometryNodeSampleIndex")
    sample.data_type, sample.domain = "FLOAT_VECTOR", "POINT"
    link(obj.outputs["Geometry"], sample.inputs["Geometry"])
    link(nodes.new("GeometryNodeInputPosition").outputs[0], sample.inputs["Value"])
    link(nodes.new("GeometryNodeInputIndex").outputs[0], sample.inputs["Index"])
    size = nodes.new("GeometryNodeAttributeDomainSize")
    size.component = "MESH"
    link(source.outputs["Geometry"], size.inputs["Geometry"])
    gate = nodes.new("FunctionNodeCompare")
    gate.data_type, gate.operation = "INT", "EQUAL"
    link(size.outputs["Point Count"], next(port for port in gate.inputs if port.name == "A" and port.enabled))
    next(port for port in gate.inputs if port.name == "B" and port.enabled).default_value = len(delta)
    position = nodes.new("GeometryNodeSetPosition")
    link(source.outputs["Geometry"], position.inputs["Geometry"])
    link(gate.outputs[0], position.inputs["Selection"])
    link(sample.outputs["Value"], position.inputs["Offset"])
    link(position.outputs["Geometry"], output.inputs["Geometry"])
    modifier = coat.modifiers.new(group.name, "NODES")
    modifier.node_group = group
    coat.modifiers.move(len(coat.modifiers) - 1, insert + 1)


def _coat_fit(point):
    return _bodice_fit(point) + _skirt_fit(point)


def _move_points(obj, delta):
    matrix = obj.matrix_world.copy()
    local = matrix.to_3x3().inverted()

    def move(co):
        offset = local @ delta(matrix @ Vector(co[:3]))
        co.x += offset.x
        co.y += offset.y
        co.z += offset.z

    if obj.type == "MESH":
        keys = obj.data.shape_keys
        for points in ([key.data for key in keys.key_blocks] if keys else [obj.data.vertices]):
            for vertex in points:
                move(vertex.co)
        obj.data.update()
    elif obj.type == "CURVE":
        for spline in obj.data.splines:
            for point in spline.points:
                move(point.co)
            for point in spline.bezier_points:
                move(point.co)
                move(point.handle_left)
                move(point.handle_right)
    obj.data.update_tag()


def _fit_coat_mesh(obj):
    panels = {obj.vertex_groups[name].index for name in ("Sleeve.L", "Sleeve.R")}
    armscye = {index for edge in obj.data.edges if edge.use_seam for index in edge.vertices}
    # The fit is in world space and is applied to the pre-skinning cage.
    matrix = obj.matrix_world.copy()
    local = matrix.to_3x3().inverted()
    normals = {index: (local.transposed() @ obj.data.vertices[index].normal).normalized()
               for index in armscye}
    for vertex in obj.data.vertices:
        point = matrix @ vertex.co
        delta = _coat_fit(point)
        if any(group.group in panels for group in vertex.groups):
            delta += _sleeve_fit(point)
        if vertex.index in armscye:
            # The existing sewn edge carries the small roll of folded wool.
            # Keep the relief shallow beneath the epaulette and fade it into
            # the concave underarm, where the two panels meet closely.
            relief = (_ease(.696, .745, point.z) * (1. - _ease(.773, .797, point.z))
                      * _ease(.006, .052, point.x))
            delta += normals[vertex.index] * (.0016 * relief)
        vertex.co += local @ delta
    obj.data.update()


def _rigid_offset(obj):
    center = sum((Vector(p) for p in obj.bound_box), Vector((0., 0., 0.))) / 8
    return _bodice_fit(obj.matrix_world @ center)


def _fit_orders(work):
    objects = work.objects
    for number, label in enumerate(("St George", "Medal I", "Medal II", "Medal III", "Medal IV"), 1):
        ribbon = objects[f"Orders | {label} ribbon"]
        offset = _rigid_offset(ribbon)
        pieces = ("cross", "cross medallion") if number % 2 else ("pendant", "pendant relief")
        for obj in (ribbon, *(objects[f"Orders | {piece} {number}"] for piece in pieces)):
            _move_points(obj, lambda point: offset)
    for number in range(1, 4):
        star = objects[f"Orders | breast star {number}"]
        offset = _rigid_offset(star)
        center = f"Orders | star centre {number}"
        for obj in (star, objects[center], objects[center + ".001"], objects[center + ".002"]):
            _move_points(obj, lambda point: offset)


def _finish_plastron(work, coat):
    import bmesh
    import bpy

    from tunic_build import ray_patch, surface_tree

    facing = work.objects["Tunic | Scarlet breast facing"]
    braid = work.objects["Tunic | Breast facing piping"]
    buttons = work.objects["Tunic | Turned gilt buttons"]
    relief = work.objects["Tunic | Button relief"]
    columns = 32
    if len(facing.data.vertices) != (columns + 1) ** 2:
        raise ValueError("Unexpected breast facing cage")
    bpy.context.view_layer.update()
    cloth = surface_tree(coat)

    # The facing continues beneath the sash. Join its existing bottom row
    # to a short, faced lower edge, as in the uniform front and Tyurin study.
    mesh = bmesh.new()
    try:
        mesh.from_mesh(facing.data)
        mesh.verts.ensure_lookup_table()
        grain = mesh.loops.layers.uv.active
        row = [mesh.verts[i] for i in range(columns + 1)]
        start = [v.co.copy() for v in row]
        ends = [[start[0]], [start[-1]]]
        for step in range(1, 5):
            t = step / 4
            positions = []
            for i, anchor in enumerate(start):
                u = 2 * i / columns - 1
                end_y, end_z = .0345 * u, .5862 + .001 * u ** 2
                y = anchor.y + t * (end_y - anchor.y)
                z = anchor.z + t * (end_z - anchor.z)
                positions.append(ray_patch(cloth, y, z, .00135))
            below = [mesh.verts.new(p) for p in positions]
            for i in range(columns):
                face = mesh.faces.new((below[i], below[i+1], row[i+1], row[i]))
                face.smooth = True
                for loop, uv in zip(face.loops, ((i/columns, -.014*step),
                                                ((i+1)/columns, -.014*step),
                                                ((i+1)/columns, -.014*(step-1)),
                                                (i/columns, -.014*(step-1)))):
                    loop[grain].uv = uv
            ends[0].append(positions[0])
            ends[1].append(positions[-1])
            row = below
        mesh.to_mesh(facing.data)
    finally:
        mesh.free()
    edge = ends[0] + positions[1:-1] + list(reversed(ends[1]))
    lower_braid = braid.data.splines.new("POLY")
    lower_braid.points.add(len(edge) - 1)
    for point, position in zip(lower_braid.points, edge):
        point.co = (position.x + .00035, position.y, position.z, 1.)
    braid.data.update_tag()

    # The bottom pair already exists under the belt. Re-seat those two
    # buttons and their relief on the new narrow facing below it.
    stride = 256
    rings = buttons.data.vertices
    splines = list(relief.data.splines)[-16:]
    for i, side in enumerate((-1, 1)):
        start = len(rings) - (2 - i) * stride
        vertices = list(rings)[start:start+stride]
        center = sum((v.co for v in vertices[:32]), Vector()) / 32
        anchor = ray_patch(cloth, side * .027, .5920, .00135)
        for vertex in vertices:
            vertex.co = anchor + .78 * (vertex.co - center)
        for spline in splines[8*i:8*(i+1)]:
            for point in spline.points:
                point.co = (*(anchor + .78 * (Vector(point.co[:3]) - center)), point.co.w)
    facing.data.update()
    buttons.data.update()
    relief.data.update_tag()


def apply(work):
    """Tailor shared WORK geometry in frame 1 while preserving the rig bind."""
    if work.get(STATE):
        return
    coat, body = (work.objects[name] for name in (COAT, BODY))
    if not coat.get("figure_registration_complete"):
        raise ValueError("Apply portrait figure registration before tailoring the coat")

    _move_points(body, _body_fit)
    _fit_coat_mesh(coat)
    _add_sleeve_pleats(coat)
    garment = ("Tunic | Scarlet breast facing", "Tunic | Breast facing piping",
               "Tunic | Upper breast piping", "Tunic | Turned gilt buttons",
               "Tunic | Button relief", "Tunic | Centre opening braid", "Tunic | Back panel seams")
    textile = ("Imperial waist sash", "Waist sash | corded rows", "Order of St Andrew |", "Aiguillette.R |")
    for obj in work.objects:
        if obj.name.startswith(garment + textile):
            _move_points(obj, _coat_fit)
        elif obj.name.startswith("Trousers |"):
            # The high waist of the trousers is covered by the tunic. Bring
            # its upper edge in with the skirt and leave the exposed legs.
            _move_points(obj, lambda point: _coat_fit(point) * _ease(.441, .518, point.z))

    slide = _rigid_offset(work.objects["Waist sash | silver slide"])
    for name in ("Waist sash | silver slide", "Waist sash | slide bars"):
        _move_points(work.objects[name], lambda point: slide)
    for number in (1, 2):
        ring = work.objects[f"Dress sabre.L | belt ring {number}"]
        offset = _rigid_offset(ring)
        _move_points(ring, lambda point: offset)
        hanger = work.objects[f"Dress sabre.L | hanger {number}"]
        _move_points(hanger, lambda point: offset * _ease((.532, .463)[number - 1], .598, point.z))
    _fit_orders(work)
    _finish_plastron(work, coat)
    work[STATE] = 1
