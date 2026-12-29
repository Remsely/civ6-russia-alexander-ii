"""Fit the inner ends of the supraorbital crests to the drawn frontal relief."""
import json
from pathlib import Path

import bpy
import numpy as np

from face_sculpt import positions
from facial_pose import STERN, skin_surface
from portrait_brow_arch import PROFILE
from portrait_eye_registration import PIXEL, brow_surface
from portrait_lid_likeness import add_field
from portrait_oblique_orbit import chart, quintic, read_depth


MARKER = "1860s | Medial crest registration"


def crease_map(body):
    """Measure the same local forward maximum used by the orbital inspection."""
    stations = np.arange(-66, 67, 1)
    rows = np.arange(215, 257, .5)
    depth = read_depth(brow_surface(*skin_surface(body, triangles=True)), stations, rows)
    kernel = np.array([1., 4., 6., 4., 1.]) / 16
    depth = np.apply_along_axis(lambda line: np.convolve(line, kernel, "valid"), 0, depth)
    rows = rows[2:-2]
    target = json.loads(Path(__file__).with_name("portrait_orbit_traces.json").read_bytes())["head-front"]["rim"]
    measured = np.zeros(len(stations))
    correction = np.zeros_like(measured)
    for sign, curve in ((-1, target[0]), (1, target[1])):
        for i in np.flatnonzero(stations * sign > 0):
            column = depth[:, i]
            maxima = np.flatnonzero((column[1:-1] >= column[:-2]) & (column[1:-1] > column[2:])) + 1
            maxima = maxima[(rows[maxima] > 223) & (rows[maxima] < 249)]
            if not len(maxima):
                measured[i] = np.nan
                continue
            measured[i] = rows[maxima[np.argmax(column[maxima])]]
        side = np.flatnonzero(stations * sign > 0)
        defined = side[np.isfinite(measured[side])]
        if len(defined) < 10:
            raise ValueError("Too few measurable medial crest sections")
        measured[side] = np.interp(stations[side], stations[defined], measured[defined])
        target_x, target_y = np.array(curve).T
        correction[side] = np.interp(255.5 + stations[side], target_x, target_y) - measured[side]
    measured[stations == 0] = np.mean(measured[np.abs(stations) == 1])
    # A single connected cushion spans several tracing stations. Preserve its
    # breadth where an individual depth section switches between shallow peaks.
    kernel = np.exp(-.5 * (np.arange(-6, 7) / 2.4) ** 2)
    kernel /= kernel.sum()
    def smooth(samples):
        return np.convolve(np.pad(samples, 6, mode="edge"), kernel, "valid")
    return stations, smooth(measured), np.clip(smooth(correction), -3, 13)


def apply(work):
    body = work.objects["Alexander II | Body"]
    if body.get(MARKER):
        return
    sculpt = body.modifiers["Portrait | Sculpt surface"]
    original = sculpt.levels
    try:
        sculpt.levels = sculpt.render_levels
        bpy.context.view_layer.update()
        stations, measured, correction = crease_map(body)
        group = body.modifiers[PROFILE].node_group
        sources = {len(node.inputs["Object"].default_value.data.vertices): node for node in group.nodes
                   if node.bl_idname == "GeometryNodeObjectInfo"}
        moves = {}
        for node in group.nodes:
            if node.bl_idname == "GeometryNodeSetPosition":
                test = node.inputs["Selection"].links[0].from_node
                count = next(pin.default_value for pin in test.inputs if pin.enabled and pin.name == "B")
                moves[count] = node
        local_up = np.linalg.inv(np.asarray(body.matrix_world)[:3, :3])[:, 2]
        for level in range(sculpt.render_levels + 1):
            sculpt.levels = level
            bpy.context.view_layer.update()
            points = skin_surface(body)
            x, station, row = chart(points)
            crest = np.interp(station, stations, measured)
            shift = np.interp(station, stations, correction)
            width = quintic(9, 21, abs(station)) * (1 - quintic(47, 64, abs(station)))
            height = quintic(202, crest, row) * (1 - quintic(crest, 262, row))
            dz = -.90 * PIXEL * shift * width * height * quintic(.060, .078, x)
            source = sources[len(points)]
            table = source.inputs["Object"].default_value.data
            table.vertices.foreach_set("co", (positions(table) + dz[:, None] * local_up).astype("f").ravel())
            table.update()
            # In a strong scowl the corrugator rolls the medial skin down and
            # inward. Its static neutral correction then puts the two banks of
            # the crease through one another on either side of the nasal root.
            # Release just the inner part of the crest through this contraction.
            medial = 1-quintic(32,45,abs(station))
            relief = (-dz*medial)[:,None]*local_up
            key = body.data.shape_keys.key_blocks[STERN]
            add_field(group, source, moves[len(points)], relief, "Contracted medial crest",
                      key, "stern*stern*(3-2*stern)", driver_name="stern")
        body[MARKER] = True
    finally:
        sculpt.levels = original
        bpy.context.view_layer.update()
