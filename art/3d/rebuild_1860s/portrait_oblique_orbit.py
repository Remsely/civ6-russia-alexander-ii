"""Round the exposed supraorbital support and fair the glabellar sidewalls."""
import bpy
import numpy as np
from mathutils import Vector

from face_sculpt import positions as mesh_positions
from facial_pose import skin_surface, smoothstep
from portrait_brow_arch import DETAIL_BINDING, PROFILE, bind_material_roots
from portrait_brow_finish import NAMES
from portrait_eye_registration import FRONT_Z, PIXEL, brow_surface
from portrait_groom_registration import write_offset
from portrait_lid_surface import lid_coordinates
from portrait_motion_review import positions


MARKER = "1860s | Rounded oblique orbital support"
BACK = Vector((-1, 0, 0))


def chart(points):
    x, y, z = points.T
    return x, y / PIXEL, 361.5 - (z - FRONT_Z) / PIXEL


def read_depth(skin, stations, rows):
    depths = np.empty((len(rows), len(stations)))
    for i, row in enumerate(rows):
        z = FRONT_Z + (361.5 - row) * PIXEL
        for j, station in enumerate(stations):
            point = skin.ray_cast(Vector((.17, station * PIXEL, z)), BACK, .14)[0]
            if point is None:
                raise ValueError(f"Missing orbital skin at {station:g}, {row:g}")
            depths[i, j] = point.x
    return depths


def quintic(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t**3 * (10 + t * (-15 + 6*t))


def right_roll(skin):
    stations = np.arange(-111, -46, 1)
    start, end = 231, 256
    rows = np.arange(start, end + .5, .5)
    depth = read_depth(skin, stations, rows)
    # The visible profile leaves the forehead at row 231 and already
    # approaches the lid by row 256. Join the measured tangents across
    # the sharp roll, retaining the adjoining forehead and lid surface.
    near = read_depth(skin, stations, (227, 233, 254, 258))
    rise = (near[1] - near[0]) / 6
    fall = (near[3] - near[2]) / 4
    t = ((rows - start) / (end - start))[:, None]
    target = ((2*t**3 - 3*t**2 + 1) * depth[0]
              + (t**3 - 2*t**2 + t) * (end-start) * rise
              + (-2*t**3 + 3*t**2) * depth[-1]
              + (t**3 - t**2) * (end-start) * fall)
    u = -stations
    across = quintic(52, 72, u) * (1 - quintic(88, 110, u))
    vertical = quintic(231, 238, rows) * (1 - quintic(251, 256, rows))
    correction = np.clip(target - depth, -.0032, .00035)
    return stations, rows, correction * across[None, :] * vertical[:, None]


def glabella_roll(skin):
    stations = np.arange(-46, 47, 1)
    rows = np.arange(221, 258, .5)
    depth = read_depth(skin, stations, rows)
    window = np.arange(-16, 17)
    weights = np.exp(-.5 * (window / 7.5)**2)
    weights /= weights.sum()
    padded = np.pad(depth, ((0, 0), (16, 16)), mode="edge")
    rounded = np.lib.stride_tricks.sliding_window_view(padded, len(weights), axis=1) @ weights
    u = abs(stations)
    # Keep a shallow saddle in the center and preserve the radix profile.
    across = quintic(3, 10, u) * (1 - quintic(28, 43, u))
    vertical = quintic(221, 232, rows) * (1 - quintic(250, 257, rows))
    correction = np.clip(.92 * (rounded - depth), -.00065, .0010)
    correction *= across[None, :] * vertical[:, None]
    # A shallow midline saddle remains above the nasal root. Ease the
    # short vertical change in tangent that otherwise reads as a straight
    # horizontal crease across the neutral glabella in oblique light.
    adjusted = depth + correction
    vertical_steps = np.arange(-18, 19)
    weights = np.exp(-.5 * (vertical_steps / 7)**2)
    weights /= weights.sum()
    padded = np.pad(adjusted, ((18, 18), (0, 0)), mode="edge")
    rounded = np.lib.stride_tricks.sliding_window_view(padded, len(weights), axis=0) @ weights
    midpoint = 1 - quintic(9, 31, u)
    transition = quintic(225, 237, rows) * (1 - quintic(247, 254, rows))
    correction += np.clip(rounded - adjusted, -.00025, .00042) * midpoint[None, :] * transition[:, None]
    return stations, rows, correction


def sample(field, station, row):
    columns, rows, values = field
    x = (station - columns[0]) / (columns[1] - columns[0])
    y = (row - rows[0]) / (rows[1] - rows[0])
    valid = (x >= 0) & (x < len(columns)-1) & (y >= 0) & (y < len(rows)-1)
    out = np.zeros_like(station)
    x, y = x[valid], y[valid]
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = x - i, y - j
    out[valid] = ((1-v) * ((1-u)*values[j, i] + u*values[j, i+1])
                  + v * ((1-u)*values[j+1, i] + u*values[j+1, i+1]))
    return out


def offset_field(points, right_roll_field, glabella_field):
    x, station, row = chart(points)
    result = np.zeros_like(points)
    result[:, 0] = (sample(right_roll_field, station, row) * smoothstep(.061, .080, x)
                    + sample(glabella_field, station, row) * smoothstep(.078, .087, x))
    # The left crest is already aligned over the iris. The outer third
    # runs high above the temporal root before the tail turns downward.
    crest = np.minimum(234.5 + .010 * (station - 72)**2, 246.5)
    lateral = quintic(65, 98, station) * (1 - quintic(102, 117, station))
    vertical = quintic(crest - 13, crest - 5, row) * (1 - quintic(crest + 2, 255, row))
    result[:, 2] = -2.9*PIXEL * lateral * vertical * smoothstep(.054, .069, x)
    return result


def lid_support(work, body, points, lod):
    mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    edges = np.empty((len(mesh.edges), 2), dtype="i")
    mesh.edges.foreach_get("vertices", edges.ravel())
    weight = np.ones(len(points))
    for side, sign in (("L", 1), ("R", -1)):
        center = np.asarray(work.objects["Eye." + side].matrix_world.translation)
        distance, _ = lid_coordinates(points, edges, center, sign, subdivision=lod)
        weight *= quintic(.0015, .0036, distance)
    return weight


def fair_surface(work, body, sculpt, skin):
    right, glabella = right_roll(skin), glabella_roll(skin)
    group = body.modifiers[PROFILE].node_group
    tables = {len(table.data.vertices): table.data for node in group.nodes
              if node.bl_idname == "GeometryNodeObjectInfo"
              for table in (node.inputs["Object"].default_value,)}
    inverse = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])
    for lod in range(sculpt.render_levels + 1):
        sculpt.levels = lod
        bpy.context.view_layer.update()
        points = skin_surface(body)
        weight = lid_support(work, body, points, lod)
        delta = (offset_field(points, right, glabella) * weight[:, None]) @ inverse.T
        table = tables[len(points)]
        table.vertices.foreach_set("co", (mesh_positions(table) + delta).astype("f").ravel())
        table.update()


def carry_brows(work, before, after):
    graph = bpy.context.evaluated_depsgraph_get()
    for name in NAMES:
        obj = work.objects[name]
        points, starts, ends = positions(obj, graph)
        offset = np.zeros_like(points)
        for i, point in enumerate(points):
            start = Vector((.17, *point[1:]))
            old = before.ray_cast(start, BACK, .14)[0]
            new = after.ray_cast(start, BACK, .14)[0]
            if old is None or new is None:
                raise ValueError(f"Missing orbital support under {name}")
            offset[i, 0] = new.x - old.x
        for start, end in zip(starts, ends):
            if abs(offset[start, 0]) < 1e-7:
                continue
            old_root = Vector(points[start])
            new_root = Vector(points[start] + offset[start])
            old_hit, old_normal, _, _ = before.find_nearest(old_root)
            new_hit, new_normal, _, _ = after.find_nearest(new_root)
            gap = (old_root - old_hit).dot(old_normal)
            change = gap - (new_root - new_hit).dot(new_normal)
            # Keep each follicle's original signed clearance. Ease from
            # the root into the swept shaft in the first few samples.
            weight = 1 - smoothstep(0, .35, np.linspace(0, 1, end-start+1))
            offset[start:end+1] += weight[:, None] * change * np.asarray(new_normal)
        write_offset(obj, offset)


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    window = bpy.context.window
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    scene, frame, lod = window.scene, work.frame_current, sculpt.levels
    try:
        window.scene = work
        work.frame_set(1)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        before = brow_surface(*skin_surface(body, triangles=True))
        fair_surface(work, body, sculpt, before)
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        after = brow_surface(*skin_surface(body, triangles=True))
        carry_brows(work, before, after)
        if DETAIL_BINDING in body:
            del body[DETAIL_BINDING]
        bind_material_roots(work, final_detail=True)
        body[MARKER] = True
    finally:
        sculpt.levels = lod
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()
