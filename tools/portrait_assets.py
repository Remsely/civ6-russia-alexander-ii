"""Compare loaded portrait assets independent of Blender addresses and EXR compression."""
import hashlib
import json
from pathlib import Path
import sys
import uuid


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def socket_value(socket):
    value = getattr(socket, "default_value", None)
    if value is None or isinstance(value, (bool, float, int, str)):
        return value
    if hasattr(value, "name"):
        return value.name
    return list(value)


def tree_data(tree):
    if not tree:
        return None
    nodes = {}
    for node in tree.nodes:
        values = {prop.identifier: getattr(node, prop.identifier) for prop in node.bl_rna.properties
                  if not prop.identifier.startswith("bl_")
                  and prop.type in {"INT", "BOOLEAN", "FLOAT", "ENUM", "STRING"}
                  and not prop.is_readonly and not getattr(prop, "is_array", False)
                  and prop.identifier not in {"select", "show_options", "show_preview", "hide",
                                              "width", "height", "label", "show_texture"}}
        for field in ("image", "node_tree", "object"):
            values[field] = getattr(getattr(node, field, None), "name", None)
        if hasattr(node, "color_ramp"):
            ramp = node.color_ramp
            values["ramp"] = [ramp.interpolation, [(e.position, list(e.color)) for e in ramp.elements]]
        nodes[node.name] = [node.bl_idname, values, [socket_value(s) for s in node.inputs],
                            [socket_value(s) for s in node.outputs]]
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name,
                    l.to_socket.identifier, l.is_muted) for l in tree.links)
    return [nodes, links]


def snapshot():
    import bpy
    import numpy as np
    data = bpy.data
    if "Alexander II | Body" not in data.scenes["WORK"].objects:
        raise ValueError("Missing portrait body")
    rows = {}
    for category in ("objects", "meshes", "curves", "cameras", "lights"):
        rows[category] = {o.name: [o.users, getattr(getattr(o, "data", None), "name", None)]
                          for o in getattr(data, category)}
    for category in ("materials", "worlds", "node_groups"):
        rows[category] = {o.name: digest(tree_data(o if category == "node_groups" else o.node_tree))
                          for o in getattr(data, category)}
    rows["bindings"] = {
        obj.name: [[m.name, m.type, getattr(getattr(m, "node_group", None), "name", None)]
                   for m in obj.modifiers] for obj in data.objects if obj.modifiers}
    rows["shading"] = {m.name: [m.use_nodes, list(m.diffuse_color), m.metallic, m.roughness,
                              m.surface_render_method] for m in data.materials}
    rows["optics"] = {c.name: [c.type, c.lens, c.sensor_width, c.sensor_height, c.shift_x,
                             c.shift_y, c.ortho_scale, c.clip_start, c.clip_end] for c in data.cameras}
    rows["lighting"] = {l.name: [l.type, l.energy, list(l.color), l.use_nodes,
                                digest(tree_data(l.node_tree))] for l in data.lights}
    rows["views"] = {s.name: [getattr(s.camera, "name", None), getattr(s.world, "name", None),
                             s.frame_start, s.frame_end, s.render.fps, s.render.fps_base]
                     for s in data.scenes}
    rows["images"] = {}
    for image in data.images:
        if image.type in {"RENDER_RESULT", "COMPOSITING"}:
            continue
        if not image.packed_file:
            raise ValueError(f"Unpacked image: {image.name}")
        count = len(image.pixels)
        if not 0 < count <= 64 * 1024**2:
            raise ValueError(f"Unexpected image size: {image.name}")
        pixels = np.empty(count, "<f4")
        image.pixels.foreach_get(pixels)
        if not np.isfinite(pixels).all():
            raise ValueError(f"Nonfinite image: {image.name}")
        rows["images"][image.name] = [list(image.size), image.channels, image.alpha_mode,
                                      image.colorspace_settings.name, hashlib.sha256(pixels).hexdigest()]
        del pixels
    rows["actions"] = {}
    for action in data.actions:
        rows["actions"][action.name] = digest([
            [c.data_path, c.array_index, c.mute, c.extrapolation,
             [[list(k.co), k.interpolation, list(k.handle_left), list(k.handle_right)]
              for k in c.keyframe_points]] for c in action.fcurves])
    return rows


def differences(a, b):
    for data in (a, b):
        for key in ("objects", "meshes", "curves", "actions", "images", "materials", "node_groups"):
            if not isinstance(data.get(key), dict) or not data[key]:
                raise ValueError(f"Incomplete portrait inventory: {key}")
        if not {"WORK", "PORTRAIT", "AUDIENCE"} <= data.get("views", {}).keys():
            raise ValueError("Missing required scene")
    for category in sorted(a.keys() | b.keys()):
        if category not in a or category not in b:
            yield [category, "missing category"]
            continue
        left, right = a[category], b[category]
        for name in sorted(left.keys() | right.keys()):
            if left.get(name) != right.get(name):
                yield [category, name]


def run(h, model):
    other = model.resolve(strict=True)
    if not other.is_relative_to(h.ROOT) or other.suffix.lower() != ".blend":
        raise ValueError("Require a trusted portrait .blend in this checkout")
    work = h.ROOT/"art/build/scratch"/("assets-"+uuid.uuid4().hex)
    work.mkdir(parents=True)
    print(work, flush=True)
    sources = (h.MODEL, other)
    before = list(map(h.sha, sources))
    rows = []
    for label, source in zip(("active", "candidate"), sources):
        output = work/(label+".json")
        with h.slot():
            peak = h.run_blender([h.blender_path(), "-b", "--factory-startup", "--disable-autoexec",
                                  source, "-t", "4", "--python-exit-code", "1",
                                  "--python", Path(__file__).resolve(), "--", output], work/(label+".log"))
        print(label, peak, "MiB", flush=True)
        rows.append(h.read(output))
    if before != list(map(h.sha, sources)):
        raise ValueError("Sources changed during comparison")
    changes = list(differences(*rows))
    h.write(work/"comparison.json", {"sources": before, "differences": changes})
    if changes:
        raise ValueError(f"{len(changes)} asset differences. First results {changes[:5]}")
    print("Matched:", ", ".join(f"{len(items)} {key}" for key, items in rows[0].items()))
    print("Inventory, node settings, decoded pixels and action keys. Use surfaces and check for motion.")


if __name__ == "__main__":
    with Path(sys.argv[-1]).open("x", encoding="utf-8") as out:
        json.dump(snapshot(), out, sort_keys=True, allow_nan=False)
