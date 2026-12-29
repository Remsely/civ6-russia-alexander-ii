"""Short upper lashes rooted on the moving, dry side of the palpebral margin."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

from facial_pose import skin_surface, connect
from portrait_lid_surface import lid_coordinates
from portrait_motion import follow_head, RIG
from scalp_groom import surface_mat


MARKER = "1860s | Upper lash follicles"


def attachments(work, side, placements):
    """Bind on the anterior lip of the lid. Its wet contact seam sits farther back."""
    body = work.objects["Alexander II | Body"]
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    sign = 1 if side == "L" else -1
    eye_obj = work.objects["Eye." + side]
    center = np.array(eye_obj.matrix_world.translation)
    eye = BVHTree.FromPolygons(*skin_surface(eye_obj, triangles=True), all_triangles=True)
    original = sculpt.levels
    anchors = []
    try:
        for level in range(sculpt.render_levels + 1):
            sculpt.levels = level
            bpy.context.view_layer.update()
            points, faces = skin_surface(body, triangles=True)
            mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            edges = np.empty((len(mesh.edges), 2), dtype="i")
            mesh.edges.foreach_get("vertices", edges.ravel())
            _, ring = lid_coordinates(points, edges, center, sign, subdivision=level)
            div = 1 << level
            upper = np.concatenate((ring[18 * div:], ring[:5 * div + 1]))
            lateral = sign * points[upper, 1]
            ymin, ymax = lateral.min(), lateral.max()
            skin = BVHTree.FromPolygons(points, faces, all_triangles=True)

            def sight(y, z):
                origin = (.17, y, z)
                direction = (-1., 0., 0.)
                hit = skin.ray_cast(origin, direction, .14)
                globe = eye.ray_cast(origin, direction, .14)
                return hit, globe[0] is not None and (hit[0] is None or globe[3] < hit[3])

            indices, weights = [], []
            for along, inset in placements:
                y = sign*(ymin + (ymax-ymin)*along)
                tops = [z for z in np.arange(center[2]-.004, center[2]+.007, .00016) if sight(y,z)[1]]
                if not tops:
                    raise ValueError(f"No exposed globe at eyelash station {along:.3f}, {side}, L{level}")
                low, high = tops[-1], tops[-1]+.00016
                for _ in range(7):
                    middle = (low+high)*.5
                    if sight(y,middle)[1]:
                        low = middle
                    else:
                        high = middle
                hit, exposed = sight(y,high+inset)
                if exposed or hit[0] is None:
                    raise ValueError("Missing anterior tarsal skin")
                ids = faces[hit[2]]
                tri = points[ids]
                b,c = np.linalg.lstsq((tri[1:]-tri[0]).T,np.asarray(hit[0])-tri[0],rcond=None)[0]
                indices.append(ids)
                weights.append((1-b-c,b,c))
            indices, weights = np.array(indices), np.array(weights)
            roots = np.einsum("ni,nij->nj", weights, points[indices])
            anchors.append((len(points), indices, weights, roots))
    finally:
        sculpt.levels = original
        bpy.context.view_layer.update()
    return anchors


def shafts(side, roots, fraction, rng):
    """Build tapering four-sided shafts, with a lowered arc on the closed lid."""
    base, closed, faces, pigments, owners = [], [], [], [], []
    sign = 1 if side == "L" else -1
    for i, (root, u) in enumerate(zip(roots, fraction)):
        length = (.00075 + .00165 * np.sin(.80*np.pi*u)) * rng.uniform(.73, 1.21)
        width = rng.uniform(.000044, .000065)
        fan = sign * (.50*(u-.36) + rng.uniform(-.13, .13))
        pigment = int(rng.choice(3, p=(.48, .38, .14)))
        start = len(base)
        stages = (0., .26, .57, .81, 1.)
        for j, t in enumerate(stages):
            # The root emerges towards the viewer before the tip turns upward.
            x = length * (1.1*t-.27*t*t) - .000025
            y = length * fan * (t+.30*t*t)
            z = length * (-.22*t+.53*t*t)
            r = width * (1.-.98*t**1.25)
            for k in range(4):
                angle = k*np.pi/2
                ry, rz = r*np.cos(angle), r*np.sin(angle)
                base.append(root+(x, y+ry, z+rz))
                closed.append(root+(.91*x+.37*z, y+ry, -.48*x+.88*z-.23*length*t+rz))
                owners.append(i)
                if j:
                    a = start+4*(j-1)+k
                    b = start+4*(j-1)+(k+1)%4
                    faces.append((a, b, b+4, a+4))
                    pigments.append(pigment)
        faces.extend(((start+3,start+2,start+1,start), tuple(start+16+k for k in range(4))))
        pigments.extend((pigment,pigment))
    return base, closed, faces, pigments, owners


def surface_attachment(obj, body, banks):
    group = bpy.data.node_groups.new(obj.name+" | Follicles", "GeometryNodeTree")
    for direction in ("INPUT", "OUTPUT"):
        group.interface.new_socket(name="Geometry", in_out=direction, socket_type="NodeSocketGeometry")
    node, link = group.nodes.new, group.links.new
    source = node("NodeGroupInput").outputs[0]
    target = node("GeometryNodeObjectInfo")
    target.transform_space = "RELATIVE"
    target.inputs["Object"].default_value = body
    skin = target.outputs["Geometry"]
    size = node("GeometryNodeAttributeDomainSize")
    link(skin, size.inputs["Geometry"])
    def attribute(name):
        attr = node("GeometryNodeInputNamedAttribute")
        attr.data_type = "FLOAT_VECTOR"
        attr.inputs["Name"].default_value = name
        return attr.outputs["Attribute"]
    def vector(operation, a, b):
        calc = node("ShaderNodeVectorMath")
        calc.operation = operation
        link(a, calc.inputs[0])
        link(b, calc.inputs["Scale"] if operation == "SCALE" else calc.inputs[1])
        return calc.outputs["Vector"]
    def components(label):
        value = attribute(label+"0")
        for level in range(1,len(banks)):
            test = node("FunctionNodeCompare")
            test.data_type, test.operation = "INT", "GREATER_EQUAL"
            aa, bb = [s for s in test.inputs if s.enabled and s.name in ("A","B")]
            link(size.outputs["Point Count"], aa)
            bb.default_value = banks[level][0]
            select = node("GeometryNodeSwitch")
            select.input_type = "VECTOR"
            link(test.outputs["Result"], select.inputs["Switch"])
            link(value, select.inputs["False"])
            link(attribute(label+str(level)), select.inputs["True"])
            value = select.outputs["Output"]
        xyz = node("ShaderNodeSeparateXYZ")
        link(value, xyz.inputs[0])
        return xyz.outputs

    indices = components("triangle")
    weights = components("weights")
    position = node("GeometryNodeInputPosition").outputs[0]
    root = None
    for idx, weight in zip(indices, weights):
        sample = node("GeometryNodeSampleIndex")
        sample.data_type, sample.domain = "FLOAT_VECTOR", "POINT"
        link(skin, sample.inputs["Geometry"])
        link(position, sample.inputs["Value"])
        link(idx, sample.inputs["Index"])
        contribution = vector("SCALE",sample.outputs["Value"],weight)
        root = contribution if root is None else vector("ADD",root,contribution)
    move = node("GeometryNodeSetPosition")
    link(source, move.inputs["Geometry"])
    link(vector("SUBTRACT",root,attribute("Rest follicle")),move.inputs["Offset"])
    output = node("NodeGroupOutput")
    link(move.outputs[0], output.inputs[0])
    # Keep the lookup and skin-following branches readable in the node editor.
    depths = {}
    def place_upstream(current, depth):
        if depths.get(current, -1) >= depth:
            return
        depths[current] = depth
        for socket in current.inputs:
            for edge in socket.links:
                place_upstream(edge.from_node, depth + 1)
    place_upstream(output, 0)
    rows = {}
    for current, depth in depths.items():
        row = rows.get(depth, 0)
        current.location = (-215 * depth, -240 * row)
        rows[depth] = row + 1
    obj.modifiers.new("Follow upper eyelid", "NODES").node_group = group


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    mats = [surface_mat("Lashes | "+name, color, .57) for name,color in (
        ("Chestnut",(.040,.024,.017)), ("Warm brown",(.076,.044,.026)), ("Fair tips",(.123,.077,.050)))]
    for side in "LR":
        name = "Lashes | " + side
        existing = work.objects.get(name)
        if existing and existing.get(MARKER):
            continue
        if existing:
            raise ValueError(f"{name} already exists without the follicle binding")
        rng = np.random.default_rng(1160 if side == "R" else 1611)
        count = 62 if side == "R" else 65
        fraction = .17 + .73*(np.arange(count)+rng.uniform(.1,.9,count))/count
        banks = attachments(work, side, list(zip(fraction, rng.uniform(.00007,.00022,count))))
        roots = banks[-1][3]
        base, closed, faces, pigments, owners = shafts(side, roots, fraction, rng)
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(base, [], faces)
        mesh.update()
        for mat in mats:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", np.asarray(pigments,"i"))
        mesh.polygons.foreach_set("use_smooth",np.ones(len(faces),bool))
        def table(name, values):
            attr = mesh.attributes.new(name,"FLOAT_VECTOR","POINT")
            attr.data.foreach_set("vector", np.asarray(values[owners],"f").ravel())
        table("Rest follicle",roots)
        for level, (_, ids, weights, _) in enumerate(banks):
            table("triangle"+str(level),ids)
            table("weights"+str(level),weights)
        obj = bpy.data.objects.new(name, mesh)
        eye = work.objects["Eye."+side]
        eye.users_collection[0].objects.link(obj)
        follow_head(obj, work.objects[RIG], eye.matrix_parent_inverse.copy())
        obj.shape_key_add(name="Basis")
        key = obj.shape_key_add(name="Blink."+side)
        key.data.foreach_set("co", np.asarray(closed,"f").ravel())
        connect(key, body.data.shape_keys, key.name)
        surface_attachment(obj,body,banks)
        obj[MARKER] = True
    body[MARKER] = True
