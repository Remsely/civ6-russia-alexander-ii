"""Fit the St Andrew sash and silver officers' waist sash to the tailored coat."""
import math

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def surface(collection, name, vertices, faces, material):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    mesh.materials.append(material)
    for face in mesh.polygons:
        face.use_smooth = True
    return obj


def material(name, color, metallic, rough, sheen=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    for k,v in (("Base Color",(*color,1)),("Metallic",metallic),("Roughness",rough),("Sheen Weight",sheen)):
        bsdf.inputs[k].default_value = v
    return m


def silk():
    m = material("Orders | Blue watered silk", (.048,.228,.414), .08,.38,.32)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    uv = nodes.new("ShaderNodeTexCoord")
    wave = nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    for k,v in (("Scale",6),("Distortion",14),("Detail Scale",1.1),("Detail",1.5)):
        wave.inputs[k].default_value = v
    links.new(uv.outputs["Generated"],wave.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (.035,.173,.347,1)
    ramp.color_ramp.elements[1].color = (.054,.238,.433,1)
    links.new(wave.outputs["Fac"],ramp.inputs["Fac"])
    shader = nodes.get("Principled BSDF")
    links.new(ramp.outputs["Color"],shader.inputs["Base Color"])
    shader.inputs["Anisotropic IOR Level" if "Anisotropic IOR Level" in shader.inputs else "Anisotropic"].default_value = .36
    uv.location,wave.location,ramp.location,shader.location = (-680,60),(-465,60),(-180,60),(90,80)
    nodes.get("Material Output").location = (425,80)
    return m


def garment_tree(objects):
    graph = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for obj in objects:
        ev = obj.evaluated_get(graph)
        mesh = ev.to_mesh()
        try:
            mesh.calc_loop_triangles()
            start = len(verts)
            verts.extend(ev.matrix_world @ v.co for v in mesh.vertices)
            polys.extend(tuple(start+i for i in t.vertices) for t in mesh.loop_triangles)
        finally:
            ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts,polys, all_triangles=True)


def piping(col, name, paths, radius, material, cyclic=False):
    curve = bpy.data.curves.new(name,"CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth = radius
    curve.bevel_resolution = 1
    curve.use_fill_caps = True
    curve.materials.append(material)
    for path in paths:
        s = curve.splines.new("POLY")
        s.points.add(len(path)-1)
        s.points.foreach_set("co", [f for p in path for f in (*p,1)])
        s.use_cyclic_u = cyclic
    obj = bpy.data.objects.new(name,curve)
    col.objects.link(obj)
    return obj


def outer_surface(tree, origin, direction, reach=.35):
    # Both the coat and its overlapping scarlet facing have thickness.
    # Walk through the underlayers to the last surface in the fitting range.
    cursor = origin.copy()
    final = None
    for _ in range(40):
        distance = reach - (cursor-origin).length
        if distance <= 0:
            break
        pos, normal, _, _ = tree.ray_cast(cursor,direction,distance)
        if pos is None:
            break
        if final is None:
            # Allow the facing, piping and belt directly over the coat. The
            # next fabric far beyond this stack can be the arm in the A-pose.
            reach = min(reach,(pos-origin).length+.012)
        final = (pos,normal)
        cursor = pos + direction*.00002
    return final


def ribbon(col, tree, name, center, cross, along, width, material, rim, lift, samples=144):
    # The band follows closed intersections of the real coat and parallel planes.
    # Rays start inside the trunk, so a lifted sleeve cannot pull the sash off the chest.
    xaxis = Vector((1,0,0))
    across = Vector(cross).normalized()
    lengthwise = Vector(along).normalized()
    center = Vector(center)
    grid = []
    steps = 8
    for i in range(samples):
        t = 2*math.pi*i/samples
        outward = xaxis*math.cos(t) + lengthwise*math.sin(t)
        row = []
        for j in range(steps+1):
            u = j/steps
            origin = center + across*((u-.5)*width)
            hit = outer_surface(tree,origin,outward)
            if hit is None:
                raise ValueError(f"{name}: band missed coat at {i}, {j}")
            pos, normal = hit
            # Some inner lining may face the incoming ray. Choose the outward normal.
            if normal.dot(outward) < 0:
                normal.negate()
            row.append(pos + normal*(lift + .00046*math.sin(math.pi*u)))
        grid.append(row)
    stride = steps+1
    faces = []
    for i in range(samples):
        n = (i+1)%samples
        for j in range(steps):
            faces.append((i*stride+j,n*stride+j,n*stride+j+1,i*stride+j+1))
    if lengthwise.cross(across).dot(xaxis) < 0:
        faces = [face[::-1] for face in faces]
    obj = surface(col,name,[p for row in grid for p in row],faces,material)
    solid = obj.modifiers.new("Woven edge thickness","SOLIDIFY")
    solid.thickness = .00065
    solid.offset = 0
    piping(col,name+" | selvedge",[[row[j] for row in grid] for j in (0,steps)],.00040,rim,True)
    return grid


def build(scene, objects):
    col = bpy.data.collections.new("Orders and waist sash")
    for s in (scene,bpy.data.scenes["PORTRAIT"]):
        s.collection.children.link(col)
    tree = garment_tree(objects)
    webbing = material("Belt | Silver-thread webbing",(.33,.315,.283),.48,.53)
    silver = material("Belt | Silver braid",(.62,.585,.506),.68,.34)
    blue = silk()
    edge = material("Orders | Silk selvedge", (.053,.224,.407),.1,.43,.26)
    belt = ribbon(col,tree,"Imperial waist sash",(.020,0,.610),(0,0,1),(0,1,0),.026,webbing,silver,.00175)
    piping(col,"Waist sash | corded rows",[[row[j] for row in belt] for j in (1,3,5,7)],.00046,silver,True)
    # A ribbed rectangular silver slide. Fit its back face to the centre of the sash.
    pos = belt[0][4]
    hw,hh,depth = .0152,.014,.0023
    verts = [tuple(pos+Vector((x,y,z))) for x in (0,depth) for y in (-hw,hw) for z in (-hh,hh)]
    faces = [(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(1,5,7,3),(0,2,6,4)]
    slide = surface(col,"Waist sash | silver slide",verts,faces,silver)
    bevel = slide.modifiers.new("Rolled corners","BEVEL")
    bevel.width,bevel.segments = .0012,3
    piping(col,"Waist sash | slide bars",[[pos+Vector((depth,y,-hh+.0016)),pos+Vector((depth,y,hh-.0016))]
        for y in (-.009,-.003,.003,.009)],.00095,webbing)
    # Diagonal silk crosses over the belt only at his left hip. Sample against
    # the already fitted belt as well as the coat so their visible order is stable.
    combined = garment_tree([*objects,*(o for o in col.objects if o.type in {"CURVE","MESH"})])
    ribbon(col,combined,"Order of St Andrew | shoulder sash",(.017,-.001,.709),(0,.80,.60),
           (0,-.60,.80),.033,blue,edge,.0025)
    from uniform_insignia import build as insignia
    sleeves = [o for o in bpy.data.collections["Tunic"].all_objects if "Set-in sleeve" in o.name]
    insignia(col,objects,[*objects,*sleeves])
    from dress_sabre import build as dress_sabre
    dress_sabre(col,tree,belt)
    return col
