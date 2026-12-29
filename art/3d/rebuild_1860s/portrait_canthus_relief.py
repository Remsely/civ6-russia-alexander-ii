"""Round the dry temporal bank where the eyelid folds meet the temple."""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from face_sculpt import positions
from facial_pose import smoothstep
from portrait_eye_registration import FRONT_Z, PIXEL
from portrait_lid_surface import lid_coordinates
from portrait_motion_review import positions as strand_positions


MARKER = "1860s | Rounded temporal canthus"


def temporal_bank(points, mesh, work):
    """Fair only the outward-facing skin in a chart tangent to each temple."""
    edges = np.empty((len(mesh.edges), 2), dtype=np.int32)
    mesh.edges.foreach_get("vertices", edges.ravel())
    mesh.calc_loop_triangles()
    faces = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", faces.ravel())
    faces = faces[(points[faces, 2].min(1) < .947) & (points[faces, 2].max(1) > .902)]
    u = abs(points[:, 1]) / PIXEL
    row = 361.5 - (points[:, 2] - FRONT_Z) / PIXEL
    delta = np.zeros_like(points)
    for side, sign in (("L", 1), ("R", -1)):
        centre = np.asarray(work.objects["Eye." + side].location)
        distance, ring = lid_coordinates(points, edges, centre, sign)
        corner = points[ring[20]]
        # Orient the depth samples along the turning plane of the outer orbit.
        # This keeps the rounding visible in profile as well as in front.
        outward = np.array((.78, sign * .626, 0.))
        outward /= np.linalg.norm(outward)
        across = np.array((-.626, sign * .78, 0.))
        across /= np.linalg.norm(across)
        near = ((points[faces, 1].mean(1) * sign > .010)
                & (points[faces, 0].max(1) > .044))
        region = faces[near]
        tree = BVHTree.FromPolygons(points, region, all_triangles=True)
        # Hold the triangles carrying the complete brow shafts. The outer
        # fibers approach the temporal hood, especially on the right.
        brow = work.objects[f"Brows | {side} | Arch fibers"]
        shafts = strand_positions(brow, bpy.context.evaluated_depsgraph_get())[0]
        bound_faces = {tree.find_nearest(station)[2] for station in shafts}
        anchors = np.unique(region[list(bound_faces)])
        brow_tree = KDTree(len(anchors))
        for index in anchors:
            brow_tree.insert(points[index], int(index))
        brow_tree.balance()
        size, step = 64, .00036
        grid = np.arange(-size, size + 1) * step
        depths = np.zeros((len(grid), len(grid)))
        weights = np.zeros_like(depths)
        ray = Vector(-outward)
        for i, dz in enumerate(grid):
            origin = corner + outward * .075 + (0, 0, dz)
            for j, du in enumerate(grid):
                hit, normal, face, depth = tree.ray_cast(Vector(origin + across * du), ray, .13)
                if hit is not None and distance[region[face]].min() >= 0 and normal.dot(outward) > .16:
                    depths[i, j] = .075 - depth
                    weights[i, j] = 1.

        # A normalized Gaussian on the sampled dry surface bridges compressed
        # ridges, without averaging the wet margin or globe into the skin.
        kernel = np.exp(-.5 * (np.arange(-16, 17) / 5.4) ** 2)
        def blur(array):
            for axis in (0, 1):
                array = np.apply_along_axis(np.convolve, axis, array, kernel, "same")
            return array
        field = blur(depths * weights) / np.maximum(blur(weights), 1e-12)
        gate = (smoothstep(72, 83, u) * (1 - smoothstep(108, 124, u))
                * smoothstep(251, 262, row) * (1 - smoothstep(281, 294, row))
                * smoothstep(.00036, .0021, distance))
        selected = np.flatnonzero((gate > 0) & (points[:, 1] * sign > 0) & (points[:, 0] > .047))
        rel = points[selected] - corner
        col = rel @ across / step + size
        line = rel[:, 2] / step + size
        inside = (col >= 0) & (col < 2*size) & (line >= 0) & (line < 2*size)
        ids, col, line, rel = selected[inside], col[inside], line[inside], rel[inside]
        x, y = col.astype(int), line.astype(int)
        fx, fy = col-x, line-y
        target = ((field[y, x]*(1-fx) + field[y, x+1]*fx) * (1-fy)
                  + (field[y+1, x]*(1-fx) + field[y+1, x+1]*fx) * fy)
        # Only the visible outer bank belongs to the chart. A second layer
        # under a fold must retain its original relation to the moving lid.
        actual = rel @ outward
        hit_depth = depths[np.rint(line).astype(int), np.rint(col).astype(int)]
        visible = 1 - smoothstep(.00032, .00115, abs(actual - hit_depth))
        brow_distance = np.array([brow_tree.find(points[i])[2] for i in ids])
        brow_free = smoothstep(.00012, .00165, brow_distance)
        amount = .57 * gate[ids] * visible * brow_free * np.clip(target-actual, -.002, .002)
        delta[ids] = outward * amount[:, None]
    return delta


def apply(work):
    body = work.objects["Alexander II | Body"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    if group.get(MARKER):
        return
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    rig = work.objects["Alexander II | Audience rig"]
    window = bpy.context.window
    original, frame, level, pose = window.scene, work.frame_current, sculpt.levels, rig.data.pose_position
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        points = positions(mesh)
        lookup = next(n for n in group.nodes if n.bl_idname == "GeometryNodeObjectInfo")
        table = lookup.inputs["Object"].default_value.data
        if len(table.vertices) != len(points):
            raise ValueError("Temporal lid rounding requires the registered L2 surface")
        delta = temporal_bank(points, mesh, work)
        field = table.attributes["Open lid folds"]
        values = np.empty_like(points)
        field.data.foreach_get("vector", values.ravel())
        field.data.foreach_set("vector", (values + delta).ravel())
        table.update()
        group[MARKER] = True
    finally:
        rig.data.pose_position = pose
        sculpt.levels = level
        work.frame_set(frame)
        window.scene = original
        bpy.context.view_layer.update()

