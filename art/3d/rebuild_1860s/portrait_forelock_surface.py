"""Soften the frontal sweep's fiber contrast using its actual support surface."""

import bpy
import numpy as np
from mathutils.kdtree import KDTree


MARKER = "1860s | Forelock surface"
LAYERS = ("Root bed", "Forelock", "Swept crown", "Hairline feathering", "Fine frontal roots")
UV_MIN = np.array((.005, -.080))
UV_SPAN = np.array((.090, .135))
NORMAL_BLEND = .40
CHESTNUT = np.array((.140, .077, .042))


def support_normals(carrier):
    # A top projection is single-valued over the frontal crest. Average
    # several support vertices so the highlights follow the lock surface.
    mesh = carrier.data
    vertices = [v for v in mesh.vertices if v.co.z > .963]
    tree = KDTree(len(vertices))
    for i, vertex in enumerate(vertices):
        x, y, _ = vertex.co
        tree.insert((x, y, 0), i)
    tree.balance()
    normals = np.array([v.normal[:] for v in vertices])
    width, height = 80, 120
    pixels = np.ones((height, width, 4), dtype=np.float32)
    for row in range(height):
        for col in range(width):
            x, y = UV_MIN + UV_SPAN * ((np.array((col, row)) + .5) / (width, height))
            samples = tree.find_n((x, y, 0), 16)
            indices, distances = zip(*[(i, d) for _, i, d in samples])
            # Subtract the nearest distance before exponentiation to
            # extend the map smoothly past the edge of the carrier.
            distances = np.asarray(distances) ** 2
            weights = np.exp(-(distances - distances.min()) / (2 * .0024**2))
            normal = weights @ normals[list(indices)]
            normal /= np.linalg.norm(normal)
            pixels[row, col, :3] = .5 * normal + .5
    image = bpy.data.images.new("Forelock | Support normals", width, height, alpha=False)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(pixels.ravel())
    image.pack()
    return image


def surface_group(carrier):
    group = bpy.data.node_groups.new("Forelock | Fiber shading", "ShaderNodeTree")
    group.interface.new_socket(name="Influence", in_out="OUTPUT", socket_type="NodeSocketFloat")
    group.interface.new_socket(name="Normal", in_out="OUTPUT", socket_type="NodeSocketVector")

    def node(kind, label, x, y):
        n = group.nodes.new(kind)
        n.label = label
        n.location = (x, y)
        return n

    link = group.links.new
    coords = node("ShaderNodeTexCoord", "Groom attachment space", 0, 0)
    coords.object = carrier
    # All bounds are in the rest coordinates of the bone-parented
    # support. The mask and normal directions turn with the groom.
    ellipse = node("ShaderNodeMapping", "Frontal crest bounds", 210, 230)
    radii = np.array((.052, .059, .027))
    center = np.array((.064, -.010, .986))
    ellipse.inputs["Scale"].default_value = 1 / radii
    ellipse.inputs["Location"].default_value = -center / radii
    link(coords.outputs["Object"], ellipse.inputs["Vector"])
    radius = node("ShaderNodeVectorMath", "Distance from crest", 410, 230)
    radius.operation = "LENGTH"
    link(ellipse.outputs[0], radius.inputs[0])
    mask = node("ShaderNodeMapRange", "Feather into surrounding groom", 620, 230)
    mask.interpolation_type = "SMOOTHSTEP"
    for name, value in (("From Min", .52), ("From Max", 1.), ("To Min", 1.), ("To Max", 0.)):
        mask.inputs[name].default_value = value
    link(radius.outputs["Value"], mask.inputs["Value"])

    uv = node("ShaderNodeMapping", "Support top projection", 210, -160)
    uv.inputs["Scale"].default_value = (*tuple(1 / UV_SPAN), 1)
    uv.inputs["Location"].default_value = (*tuple(-UV_MIN / UV_SPAN), 0)
    link(coords.outputs["Object"], uv.inputs["Vector"])
    texture = node("ShaderNodeTexImage", "Filtered support normals", 410, -160)
    texture.image = support_normals(carrier)
    texture.extension = "EXTEND"
    link(uv.outputs[0], texture.inputs[0])
    decode = node("ShaderNodeVectorMath", "Decode support normal", 640, -160)
    decode.operation = "MULTIPLY_ADD"
    decode.inputs[1].default_value = (2, 2, 2)
    decode.inputs[2].default_value = (-1, -1, -1)
    link(texture.outputs[0], decode.inputs[0])
    transform = node("ShaderNodeVectorTransform", "Follow head pose", 850, -160)
    transform.vector_type = "NORMAL"
    transform.convert_from, transform.convert_to = "OBJECT", "WORLD"
    link(decode.outputs[0], transform.inputs[0])
    strength = node("ShaderNodeMath", "Retain individual fiber relief", 850, 150)
    strength.operation = "MULTIPLY"
    strength.inputs[1].default_value = NORMAL_BLEND
    link(mask.outputs[0], strength.inputs[0])
    normal = node("ShaderNodeNewGeometry", "Individual fiber", 850, -370)
    mix = node("ShaderNodeMixRGB", "Blend fiber and lock directions", 1070, -70)
    link(strength.outputs[0], mix.inputs[0])
    link(normal.outputs["Normal"], mix.inputs[1])
    link(transform.outputs[0], mix.inputs[2])
    unit = node("ShaderNodeVectorMath", "Unit shading normal", 1270, -70)
    unit.operation = "NORMALIZE"
    link(mix.outputs[0], unit.inputs[0])
    out = node("NodeGroupOutput", "", 1480, 200)
    link(mask.outputs[0], out.inputs["Influence"])
    link(unit.outputs[0], out.inputs["Normal"])
    return group


def set_lock_color(mix, is_bed):
    base = np.array(mix.inputs[1].default_value[:3])
    amount = .30 if is_bed else .51
    mix.inputs[2].default_value = (*((1 - amount) * base + amount * CHESTNUT), 1)


def soften(material, group, is_bed):
    mat = material.copy()
    mat.name = "Forelock | " + material.name.split(" | ")[-1]
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    shading = nodes.new("ShaderNodeGroup")
    shading.node_tree = group
    shading.location = (-500, 140)
    base = np.array(shader.inputs["Base Color"].default_value[:3])
    mix = nodes.new("ShaderNodeMixRGB")
    mix.label = "Bring neighboring fibers into the same chestnut lock"
    mix.location = (-240, 280)
    mix.inputs[1].default_value = (*base, 1)
    set_lock_color(mix, is_bed)
    links.new(shading.outputs["Influence"], mix.inputs[0])
    links.new(mix.outputs[0], shader.inputs["Base Color"])
    if not is_bed:
        links.new(shading.outputs["Normal"], shader.inputs["Normal"])
    return mat


def apply(work):
    carrier = work.objects["Scalp | Root bed"]
    objects = [work.objects["Scalp | " + name] for name in LAYERS]
    arch = work.objects.get("Scalp | Temple arch fibers")
    if arch is not None:
        objects.append(arch)
    if work.get(MARKER):
        group = bpy.data.node_groups["Forelock | Fiber shading"]
        if work[MARKER] != 2:
            strength = next(n for n in group.nodes if n.label == "Retain individual fiber relief")
            strength.inputs[1].default_value = NORMAL_BLEND
            texture = next(n for n in group.nodes if n.type == "TEX_IMAGE")
            texture.image = support_normals(carrier)
    else:
        group = surface_group(carrier)
    replacements = {m.name: m for m in bpy.data.materials if m.use_nodes
                    and any(n.type == "GROUP" and n.node_tree == group for n in m.node_tree.nodes)}
    for obj in objects:
        for slot in obj.material_slots:
            original = slot.material
            name = "Forelock | " + original.name.split(" | ")[-1]
            if name not in replacements:
                replacements[name] = soften(original, group, obj == carrier)
            mat = replacements[name]
            if original != mat:
                slot.material = mat
            if work.get(MARKER) == 1:
                mix = next(n for n in mat.node_tree.nodes if n.type == "MIX_RGB")
                set_lock_color(mix, obj == carrier)
    work[MARKER] = 2
