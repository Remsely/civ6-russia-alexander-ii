"""Measure visible orbital anatomy in the portrait's four registered cameras.

In Blender: --background portrait.blend --python portrait_orbit_capture.py -- output.json
"""
import argparse
from hashlib import file_digest
import json
from math import cos, radians, sin
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from facial_pose import skin_surface
from portrait_brow_finish import NAMES
from portrait_upper_fold import METHOD as UPPER_FOLD_METHOD, upper_fold
from review_foundation import VIEWS, use_render_surface


def feature_geometry(scene, graph):
    vertices, triangles, labels = [], [], []
    for side, brow in zip(('L', 'R'), NAMES):
        for name in ('Eye.' + side, brow):
            obj = scene.objects[name].evaluated_get(graph)
            mesh = obj.to_mesh()
            try:
                mesh.calc_loop_triangles()
                points = np.empty((len(mesh.vertices), 3), dtype='f')
                mesh.vertices.foreach_get('co', points.ravel())
                matrix = np.asarray(obj.matrix_world)
                points = points @ matrix[:3, :3].T + matrix[:3, 3]
                faces = np.empty((len(mesh.loop_triangles), 3), dtype='i')
                mesh.loop_triangles.foreach_get('vertices', faces.ravel())
                triangles.append(faces + sum(len(v) for v in vertices))
                vertices.append(points)
                if name == brow:
                    labels.extend([('brow', side)] * len(faces))
                else:
                    for tri in mesh.loop_triangles:
                        material = obj.material_slots[tri.material_index].name
                        label = 'sclera' if 'Sclera' in material else 'pupil' if 'Pupil' in material else 'iris'
                        labels.append((label, side))
            finally:
                obj.to_mesh_clear()
    points = np.concatenate(vertices)
    return BVHTree.FromPolygons(points, np.concatenate(triangles), all_triangles=True), labels, points


def skin_traces(skin, scene, features, labels):
    """Find orbital landmarks from anterior skin-depth sections."""
    traces = {'rim': [], 'fold': []}
    for side, sign in (('L', 1), ('R', -1)):
        eye = scene.objects['Eye.' + side].matrix_world.translation
        # Locate the eye from its actual globe; limits bound the local search
        # for curvature and give neither the ridge shape nor pixel ordinates.
        zs = np.arange(eye.z + .0005, eye.z + .016, .00030)
        landmarks = {name: [] for name in traces}
        back = Vector((-1, 0, 0))
        for u in np.arange(.008, abs(eye.y) + .019, .00055):
            y = sign * u
            hits = [skin.ray_cast(Vector((.18, y, z)), back, .14)[0] for z in zs]
            depth = np.array([p.x if p is not None else .04 for p in hits])
            smoothed = np.convolve(depth, np.array([1, 4, 6, 4, 1]) / 16, 'valid')
            z = zs[2:-2]
            # A real crest is a local maximum of forward skin depth.
            peaks = np.flatnonzero((smoothed[1:-1] > smoothed[:-2]) &
                                   (smoothed[1:-1] >= smoothed[2:])) + 1
            peaks = peaks[z[peaks] > eye.z + .004]
            if len(peaks):
                crest = peaks[np.argmax(smoothed[peaks])]
                landmarks['rim'].append(tuple(hits[crest + 2]))
            else:
                landmarks['rim'].append(None)
            landmarks['fold'].append(upper_fold(skin, features, labels, eye, side, y))
        for name in traces:
            traces[name].append(landmarks[name])
    traces.update(lower_traces(skin, scene))
    return traces


def lower_traces(skin, scene):
    """Locate the convex lid pad and its concave lower border from surface tangents."""
    result = {'lower_lid': [], 'tear': []}
    back = Vector((-1, 0, 0))
    step = .00024
    for side, sign in (('L', 1), ('R', -1)):
        eye = scene.objects['Eye.' + side].matrix_world.translation
        offsets = np.arange(-.001, .017, step)
        traces = {key: [] for key in result}
        for u in np.arange(.008, abs(eye.y) + .016, .00043):
            hits = [skin.ray_cast(Vector((.18, sign*u, eye.z-d)), back, .14)[0] for d in offsets]
            x = np.array([pt.x if pt is not None else np.nan for pt in hits])
            # Angle changes, unlike extrema of depth alone, measure folds
            # even on the steep medial cheek that slopes toward the nose.
            radius = 4
            tangent = np.arctan((x[radius:] - x[:-radius]) / (radius * step))
            bend = tangent[radius:] - tangent[:-radius]
            middle = offsets[radius:-radius]
            # Reject the jump where a ray enters the empty eye aperture.
            discontinuous = np.abs(np.diff(x)) > .0020
            continuous = np.convolve(discontinuous.astype(int), np.ones(2*radius, int), 'valid') == 0
            bend = np.where(continuous, bend, np.nan)
            lid_range = (middle > .0025) & (middle < .0094)
            lid_candidates = np.flatnonzero(lid_range & (bend < -.20))
            lid = lid_candidates[np.argmin(bend[lid_candidates])] if len(lid_candidates) else None
            traces['lower_lid'].append(tuple(hits[lid+radius]) if lid is not None else None)
            lower_bound = middle[lid]+.0015 if lid is not None else .0051
            trough = (middle > lower_bound) & (middle > .0048) & (middle < .0141) & (bend > .145)
            candidates = np.flatnonzero(trough)
            groove = candidates[np.argmax(bend[candidates])] if len(candidates) else None
            traces['tear'].append(tuple(hits[groove+radius]) if groove is not None else None)
        for key in result:
            result[key].append(traces[key])
    return result


def runs(points, minimum=3):
    line = []
    for point in [*points, None]:
        if point is None or (line and np.linalg.norm(np.subtract(point, line[-1])) > 6):
            if len(line) >= minimum:
                yield line
            line = []
        if point is not None:
            line.append(point)


def banks(columns, groom=False):
    # Use the actual outermost subpixel hits in each projected column.
    # Keep the two banks separate if the view occludes part of either eye.
    results = []
    if not columns:
        return results
    if groom:
        # A few subpixel hairs leave isolated needles or holes in an otherwise
        # continuous brow. Bridge at most two pixels and median-filter over a
        # 2.5-pixel window, independently along its upper and lower border.
        xx = np.arange(min(columns), max(columns) + 1)
        known = np.array(sorted(columns))
        segments = np.split(known, np.flatnonzero(np.diff(known) > 5) + 1)
        for part in segments:
            if len(part) < 4:
                continue
            xs = xx[(xx >= part[0]) & (xx <= part[-1])]
            for boundary in (min, max):
                ys = np.interp(xs, part, [boundary(columns[x]) for x in part])
                padded = np.pad(ys, 2, mode='edge')
                filt = np.median(np.lib.stride_tricks.sliding_window_view(padded, 5), axis=1)
                results.extend(runs(np.column_stack((xs/2, filt/2)).round(2).tolist()))
        return results
    for boundary in (min, max):
        points = []
        for x in range(min(columns), max(columns) + 1):
            samples = columns.get(x)
            points.append([x / 2, boundary(samples) / 2] if samples else None)
        results.extend(runs(points))
    return results


def capture(path, all_head_views=False):
    scene = bpy.data.scenes['WORK']
    bpy.context.window.scene = scene
    scene.frame_set(1)
    rig = scene.objects.get('Alexander II | Audience rig')
    if rig is not None:
        rig.data.pose_position = 'REST'
    use_render_surface(scene)
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    features, labels, feature_points = feature_geometry(scene, graph)
    body_points, body_faces = skin_surface(scene.objects['Alexander II | Body'], triangles=True)
    skin = BVHTree.FromPolygons(body_points, body_faces, all_triangles=True)
    traces = skin_traces(skin, scene, features, labels)
    with open(bpy.data.filepath, 'rb') as f:
        digest = file_digest(f, 'sha256').hexdigest()
    report = {'input_sha256': digest, 'views': {}, 'metadata': {
        'coordinates': 'Top-left pixel centres, registered WORK head cameras, 512 x 724; render subdivision, neutral frame 1.',
        'brow': 'Upper and lower visible hair envelopes from half-pixel rays. Median-filtered over 2.5 px; gaps up to 2 px bridged within each side.',
        'pupil': 'Visible outline of pupil material faces only, independently depth-tested.',
        'lower_lid': 'Convex bend in the lower lid pad: strongest negative change in tangent angle over 0.00192 model heights of anterior skin section, above local cheek junction; require 0.20 radians.',
        'tear': 'Concave bend below the lower pad: strongest positive change in section tangent angle over 0.00192 model heights, above 0.145 radians; medial tear trough continues into the lid–cheek junction.',
        'aperture': 'Upper/lower exposed globe boundaries, including sclera, iris and pupil; all scene geometry depth-tested.',
        'iris': 'Upper/lower visible boundary of the combined limbal rim, iris and pupil material faces, clipped by the aperture.',
        'rim': 'Frontmost local maximum of smoothed forward skin depth per transverse station above each globe; hidden and discontinuous sections omitted. Independently projected, not a photo trace.',
        'fold': UPPER_FOLD_METHOD,
        'rim_visibility': 'Tested against unadorned skin so that a brow shaft cannot erase its underlying bone measurement.'}}
    for view, plane_name, azimuth, elevation in VIEWS:
        if not (view in ('head-front', 'head-left', 'head-right', 'head-three-quarter')
                or all_head_views and view.startswith('head-')):
            continue
        plane = scene.objects[plane_name]
        center = np.array(plane.matrix_world.translation)
        width, height = tuple(plane.data.size)
        origin = np.array([(width-1)/2, (height-1)/2])
        unit = plane.empty_display_size / max(width, height)
        az, el = radians(azimuth), radians(elevation)
        forward = np.array([cos(az)*cos(el), sin(az)*cos(el), sin(el)])
        right = np.array([-sin(az), cos(az), 0])
        up = np.cross(forward, right)
        basis = np.array([right, -up])
        ray = Vector(-forward)
        projected = (feature_points - center) @ basis.T / unit + origin
        low, high = np.floor(2 * projected.min(0)).astype(int), np.ceil(2 * projected.max(0)).astype(int)
        masks = {k: {side: {} for side in ('L', 'R')} for k in ('brow', 'iris', 'aperture', 'pupil')}
        step = Vector(-up * unit / 2)
        for xx in range(low[0], high[0] + 1):
            start = Vector(center + .30*forward + (xx / 2 - origin[0])*unit*right -
                           (low[1] / 2 - origin[1])*unit*up)
            for yy in range(low[1], high[1] + 1):
                hit, _, index, distance = features.ray_cast(start, ray, .6)
                if hit is not None:
                    scene_hit, pos, _, _, _, _ = scene.ray_cast(graph, start, ray, distance=distance+.0001)
                    if not scene_hit or (start-pos).length >= distance-.000015:
                        label, side = labels[index]
                        for key in (('brow',) if label == 'brow' else
                                    ('aperture', 'iris', 'pupil') if label == 'pupil' else
                                    ('aperture', 'iris') if label == 'iris' else ('aperture',)):
                            masks[key][side].setdefault(xx, []).append(yy)
                start += step
        data = {k: [line for columns in sides.values() for line in banks(columns, groom=k == 'brow')] for k, sides in masks.items()}
        for key, sides in traces.items():
            data[key] = []
            for trace in sides:
                points = []
                for p in trace:
                    projected_point = None
                    if p is not None:
                        hit = skin.ray_cast(Vector(np.array(p) + .3*forward), ray, .6)[0]
                        if hit is not None and (hit - Vector(p)).length < .00035:
                            projected_point = np.round((np.array(p)-center) @ basis.T / unit + origin, 2).tolist()
                    points.append(projected_point)
                data[key].extend(runs(points))
        report['views'][view] = data
        print(view, {key: len(lines) for key, lines in data.items()}, flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, separators=(',', ':')), encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--all-head-views', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    capture(args.output, args.all_head_views)
