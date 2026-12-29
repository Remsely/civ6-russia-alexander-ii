"""Capture nose, lips and chin from neutral geometry in the registered head views."""

import argparse
from hashlib import file_digest
import json
from math import cos, radians, sin
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from facial_pose import skin_surface
from facial_pose import smoothstep
from portrait_orbit_capture import runs
from review_foundation import VIEWS, use_render_surface


ORIGIN = np.array((255.5, 361.5))
FEATURES = ("nose_profile", "nose_sidewall", "ala", "nostril",
            "lip_seam", "upper_lip", "lower_lip", "vermilion_upper_border", "vermilion_lower_border",
            "philtrum", "chin", "chin_fold")
METHODS = {
    "nose_profile": "Forward silhouette of the skin in registered profiles, from the radix to the subnasal break.",
    "nose_sidewall": "Steepest lateral skin tangent in successive transverse sections through the nasal bridge.",
    "ala": "Outermost change in lateral skin tangent where the alar pad turns into the cheek.",
    "nostril": "Upper and lower boundaries of the recessed bowl in frontal depth scans. Only runs with reliable jumps are drawn.",
    "lip_seam": "Anterior skin recess between the convex upper and lower vermilion in the neutral pose. Visible through the whisker opening in the groomed portrait.",
    "upper_lip": "Forward skin crest or the strongest convex bend within upper vermilion where the outer skin slopes continuously toward the wet line.",
    "lower_lip": "Forward skin crest between the lower vermilion perimeter and the wet line. Omit the end before a distinct crest is lost.",
    "vermilion_upper_border": "Upper visible half-strength perimeter of the vermilion pigment stencil, from the unlit UV coordinates on actual ray hits.",
    "vermilion_lower_border": "Lower visible half-strength perimeter of the vermilion pigment stencil, from the unlit UV coordinates on actual ray hits.",
    "philtrum": "Central channel and convex pillars between the columella and upper vermilion, measured on skin under the moustache.",
    "chin": "Forward skin silhouette in registered profiles below the lower lip.",
    "chin_fold": "Anterior depth minimum in the concave transition beneath the lower vermilion.",
}


def lip_pigment(rest):
    """Evaluate the vermilion part of the packed frontal pigment map."""
    _, y, z = rest
    side = abs(y)
    line = .87891 + .00035*np.exp(-((side-.0075)/.0045)**2) - .00145*(side/.018)**2
    span = max(0, 1 - (side/.0188)**2)
    top = line + (.00255 + .00093*np.exp(-((side-.0051)/.0029)**2)) * span**.81
    bottom = line - .0039 * span**.73
    return (smoothstep(bottom-.00059, bottom+.00049, z)
            * (1-smoothstep(top-.0003, top+.00038, z))
            * (1-smoothstep(.0166, .0195, side)))


def measure_front(tree, surface, faces, rest, center, unit):
    """Trace depth extrema and tangent changes in transverse and sagittal sections."""
    xx = np.arange(208, 305, .5)
    yy = np.arange(249, 478, .5)
    depth = np.full((len(yy), len(xx)), np.nan)
    pigment = np.zeros_like(depth)
    for j, py in enumerate(yy):
        z = center[2] + (ORIGIN[1] - py) * unit
        for i, px in enumerate(xx):
            y = center[1] + (px - ORIGIN[0]) * unit
            hit, _, triangle, _ = tree.ray_cast(Vector((.18, y, z)), Vector((-1, 0, 0)), .12)
            if hit is not None:
                depth[j, i] = hit.x
                if 377 <= py <= 420:
                    ids = faces[triangle]
                    yz = surface[ids, 1:]
                    edges = yz[1:] - yz[0]
                    dx, dz = np.array((y, z)) - yz[0]
                    det = edges[0, 0]*edges[1, 1] - edges[1, 0]*edges[0, 1]
                    if abs(det) > 1e-13:
                        weights = np.array((dx*edges[1, 1]-dz*edges[1, 0],
                                            dz*edges[0, 0]-dx*edges[0, 1])) / det
                        uv = rest[ids[0]] + weights @ (rest[ids[1:]] - rest[ids[0]])
                        pigment[j, i] = lip_pigment(uv)

    def point(i, j):
        return [float(depth[j, i]),
                center[1] + (xx[i] - ORIGIN[0])*unit,
                center[2] + (ORIGIN[1] - yy[j])*unit]

    data = {key: [] for key in FEATURES}
    for side in (-1, 1):
        u = (xx - ORIGIN[0]) * side
        bridge, ala = [], []
        for j in range(0, len(yy), 3):
            if not 264 <= yy[j] <= 345:
                continue
            line = depth[j].copy()
            slope = (line[4:] - line[:-4]) / (2 * unit) * side
            curvature = np.diff(np.arctan(slope), n=1)
            if yy[j] < 327:
                candidates = np.flatnonzero((u[2:-2] >= 12) & (u[2:-2] <= 35)
                                            & (slope < -.55))
                bridge.append(point(2+candidates[np.argmin(slope[candidates])], j) if len(candidates) else None)
            else:
                candidates = np.flatnonzero((u[2:-3] >= 32) & (u[2:-3] <= 42) & np.isfinite(curvature))
                ala.append(point(2+candidates[np.argmax(side*curvature[candidates])], j) if len(candidates) else None)
        data["nose_sidewall"].append(bridge)
        data["ala"].append(ala)

        up, down = [], []
        for i in np.flatnonzero((u >= 9) & (u <= 26)):
            values = depth[:, i]
            jumps = values[2:] - values[:-2]
            window = np.flatnonzero((yy[1:-1] >= 332) & (yy[1:-1] <= 347) & (jumps < -.0032))
            if not len(window):
                up.append(None)
                down.append(None)
                continue
            j = window[np.argmin(jumps[window])] + 1
            stop = np.flatnonzero((yy > yy[j]) & (yy < 349) & (values >= .099))
            up.append(point(i, j-1))
            down.append(point(i, stop[0]) if len(stop) else None)
        data["nostril"].extend((up, down))

    for key, low, high, width in (
        ("lip_seam", 396, 404, 46), ("chin_fold", 413, 429, 43),
    ):
        stations = np.flatnonzero((yy >= low) & (yy <= high))
        trace = []
        for i in np.flatnonzero(abs(xx - ORIGIN[0]) <= width)[::2]:
            profile = depth[stations, i]
            valid = np.flatnonzero(np.isfinite(profile) & (profile > .088))
            if not len(valid):
                trace.append(None)
                continue
            at = np.argmin(profile[valid])
            position = valid[at]
            trace.append(point(i, stations[position]) if 0 < position < len(stations)-1 else None)
        data[key].append(trace)

    rim = {key: [] for key in ("vermilion_upper_border", "vermilion_lower_border", "upper_lip", "lower_lip")}
    for i in range(0, len(xx), 2):
        ink = np.flatnonzero(pigment[:, i] >= .50)
        if not len(ink):
            for curve in rim.values():
                curve.append(None)
            continue
        top, bottom = ink[0], ink[-1]
        rim["vermilion_upper_border"].append(point(i, top))
        rim["vermilion_lower_border"].append(point(i, bottom))
        # Split the exposed chromatic area around the measured contact.
        window = np.flatnonzero((yy >= 396) & (yy <= 404) & np.isfinite(depth[:, i])
                                & (depth[:, i] > .088))
        seam = window[np.argmin(depth[window, i])] if len(window) else top
        for key, lo, hi in (("upper_lip", top+1, seam-1),
                            ("lower_lip", seam+1, bottom-1)):
            values = depth[lo:hi+1, i]
            if len(values) < 5 or not np.all(np.isfinite(values)):
                rim[key].append(None)
                continue
            peak = np.argmax(values)
            distinctive = (0 < peak < len(values)-1
                           and values[peak] - max(values[0], values[-1]) > .00010)
            if not distinctive and key == "upper_lip":
                # On the tapering upper lip the skin may recede continuously
                # even though its outward convex turn is distinct. Use two
                # tangents over adjacent 1 px intervals within pigment.
                tangent = np.arctan((values[2:] - values[:-2])/unit)
                bend = tangent[2:] - tangent[:-2]
                index = int(np.argmin(bend))
                peak = index + 2
                distinctive = bend[index] < -.12
            rim[key].append(point(i, lo+peak) if distinctive else None)
    for key, line in rim.items():
        data[key].append(line)

    for target, width, maximum in ((0, 4, False), (-9, 5, True), (9, 5, True)):
        stations = np.flatnonzero(abs(xx - ORIGIN[0] - target) <= width)
        trace = []
        for j in np.flatnonzero((yy >= 353) & (yy <= 379))[::2]:
            profile = depth[j, stations]
            at = (np.argmax if maximum else np.argmin)(profile)
            trace.append(point(stations[at], j))
        data["philtrum"].append(trace)
    return data


def profile_edges(surface, faces, center, basis, unit, sign):
    """Intersect the actual triangles with scan rows and keep the silhouette."""
    points = (surface - center) @ basis.T / unit + ORIGIN
    triangles = points[faces]
    low, high = triangles[:, :, 1].min(axis=1), triangles[:, :, 1].max(axis=1)
    data = {}
    for key, start, stop in (("nose_profile", 255, 355), ("chin", 413, 495)):
        line = []
        for row in range(start, stop, 2):
            hits = triangles[(low <= row) & (high >= row)]
            other = hits[:, [1, 2, 0], :]
            dy = other[:, :, 1] - hits[:, :, 1]
            fraction = np.divide(row - hits[:, :, 1], dy,
                                 out=np.full_like(dy, np.nan), where=dy != 0)
            use = (fraction >= 0) & (fraction <= 1)
            xs = hits[:, :, 0] + fraction*(other[:, :, 0]-hits[:, :, 0])
            line.append([round(float(sign*(sign*xs[use]).max()), 2), row])
        data[key] = [line]
    return data


def capture(path):
    work = bpy.data.scenes["WORK"]
    bpy.context.window.scene = work
    work.frame_set(1)
    work.objects["Alexander II | Audience rig"].data.pose_position = "REST"
    use_render_surface(work)
    bpy.context.view_layer.update()
    body = work.objects["Alexander II | Body"]
    surface, faces = skin_surface(body, triangles=True)
    mesh = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    rest = np.empty_like(surface, dtype="f")
    mesh.attributes["PortraitRest"].data.foreach_get("vector", rest.ravel())
    tree = BVHTree.FromPolygons(surface, faces, all_triangles=True)
    with open(bpy.data.filepath, "rb") as source:
        digest = file_digest(source, "sha256").hexdigest()
    metadata = {"pose": "WORK frame 1, rig at rest, sampled at render subdivision.",
                "coordinates": "Unadjusted 512 × 724 plate coordinates, origin at top left.",
                "visibility": "Separate anatomy under facial hair. Oblique traces are clipped by the skin surface.",
                "features": METHODS}
    measurements = {"input_sha256": digest, "metadata": metadata, "views": {}}
    plane = work.objects["HEAD_FRONT"]
    traces = measure_front(tree, surface, faces, rest, np.array(plane.matrix_world.translation),
                           plane.empty_display_size / 724)
    for view, name, azimuth, elevation in VIEWS:
        if view not in {"head-front", "head-left", "head-right", "head-three-quarter", "head-below"}:
            continue
        plane = work.objects[name]
        center = np.array(plane.matrix_world.translation)
        unit = plane.empty_display_size / 724
        az, el = radians(azimuth), radians(elevation)
        forward = np.array((cos(az)*cos(el), sin(az)*cos(el), sin(el)))
        right = np.array((-sin(az), cos(az), 0))
        basis = np.array((right, -np.cross(forward, right)))
        data = {key: [] for key in FEATURES}
        for key, raw in traces.items():
            for line in raw:
                projected = []
                for pt in line:
                    pixel = None
                    if pt is not None:
                        hit, *_ = tree.ray_cast(Vector(pt + .30*forward), Vector(-forward), .60)
                        if hit is not None and (hit-Vector(pt)).length < .0004:
                            pixel = np.round((pt-center) @ basis.T / unit + ORIGIN, 2).tolist()
                    projected.append(pixel)
                for section in runs(projected):
                    if key in {"upper_lip", "lower_lip", "vermilion_upper_border", "vermilion_lower_border"} and len(section) >= 5:
                        values = np.asarray(section)
                        smooth = np.lib.stride_tricks.sliding_window_view(values, 5, axis=0).mean(axis=2)
                        values[2:-2] = smooth
                        section = values.round(2).tolist()
                    data[key].append(section)
        if view in ("head-left", "head-right"):
            data.update(profile_edges(surface, faces, center, basis, unit,
                                      -1 if view == "head-left" else 1))
        measurements["views"][view] = {key: lines for key, lines in data.items() if lines}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(measurements, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    capture(parser.parse_args(sys.argv[sys.argv.index("--")+1:]).output)
