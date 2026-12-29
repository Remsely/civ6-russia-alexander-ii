"""Comb the frontal shafts along the broad wave in the registered drawings."""
import bpy
import numpy as np

from facial_pose import smoothstep
from portrait_forelock import contact_edge
from portrait_groom_registration import write_offset
from portrait_hair_volume import pixel_projection
from portrait_motion_review import positions
from scalp_groom import ORIGIN
from whisker_contact import strand_layout


MARKER = "1860s | Front wave comb"


def blur(values, radius):
    taps = np.arange(-3 * radius, 3 * radius + 1)
    weights = np.exp(-.5 * (taps / radius)**2)
    weights /= weights.sum()
    for axis in (0, 1):
        values = np.apply_along_axis(np.convolve, axis, values, weights, "same")
    return values


def read_flow(plane):
    """Unsigned tangent and confidence from the hair in a reference plane."""
    image = plane.data
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    rgb = pixels.reshape(height, width, 4)[::-1, :, :3]
    light = rgb @ np.array((.213, .715, .072))
    gy, gx = np.gradient(blur(np.log(.02 + light), 1))
    # Double-angle coordinates treat a strand and its reverse identically.
    c = blur(gy**2 - gx**2, 5)
    s = blur(-2 * gx * gy, 5)
    confidence = np.hypot(c, s) / np.maximum(blur(gx**2 + gy**2, 5), 1e-8)
    confidence *= (1 - smoothstep(.22, .43, light)) * smoothstep(.008, .035, rgb[:,:,0] - rgb[:,:,2])
    return .5 * np.arctan2(s, c), confidence


def shaft_offset(work, obj, graph, flows):
    pts, _, _ = positions(obj, graph)
    starts, counts, _, arc = strand_layout(obj, pts)
    offsets = np.zeros_like(pts)
    row = pixel_projection(work, "HEAD_FRONT", pts)[:,1]
    forward = smoothstep(.038, .064, pts[:,0])
    zone = forward * smoothstep(44, 64, row) * (1 - smoothstep(117, 153, row))
    if not np.any(zone > .005):
        return offsets
    rel = pts - np.array(ORIGIN)
    normals = rel / np.array((.069, .058, .061))**2
    normals /= np.linalg.norm(normals, axis=1)[:,None]
    segment = pts - np.roll(pts, 1, axis=0)
    lengths = np.linalg.norm(segment, axis=1)
    accum = np.zeros_like(pts)
    weight = np.zeros(len(pts))
    for name, axis in (("HEAD_FRONT",(0,1,0)), ("HEAD_RIGHT",(1,0,0)), ("HEAD_LEFT",(-1,0,0))):
        axis = np.array(axis)
        toward_camera = np.cross((0,0,-1), axis)
        projected = pixel_projection(work, name, pts)
        angle_image, strength_image = flows[name]
        h, w = angle_image.shape
        x, y = np.clip(np.rint(projected).astype(int), (0,0), (w-1,h-1)).T
        angle = angle_image[y,x]
        # Intersect the reference direction's viewing plane with the scalp tangent.
        image_normal = np.sin(angle)[:,None] * axis
        image_normal[:,2] = np.cos(angle)
        desired = np.cross(normals, image_normal)
        desired /= np.maximum(1e-9, np.linalg.norm(desired,axis=1))[:,None]
        alignment = np.sum(desired * segment, axis=1) / np.maximum(lengths, 1e-9)
        desired *= np.where(alignment < 0, -1, 1)[:,None]
        facing = smoothstep(.08, .68, normals @ toward_camera)
        importance = facing * smoothstep(.18, .70, strength_image[y,x]) * smoothstep(.19, .62, abs(alignment))
        delta = desired * lengths[:,None] - segment
        accum += importance[:,None] * delta
        weight += importance
    accum *= (zone / np.maximum(weight,1))[:,None]
    # Integrate over each strand, with fixed roots and a finite bend radius.
    for step in range(1, counts.max()):
        ids = starts[counts > step] + step
        offsets[ids] = .83*offsets[ids-1] + .86*accum[ids]
    extent = np.linalg.norm(offsets,axis=1)
    offsets *= (np.minimum(1, .0052 / np.maximum(extent,1e-9))
                * smoothstep(.0012,.0045,arc) * zone)[:,None]
    # Keep the accepted leading edge. Turn obliquely across the curved
    # shaft envelope, using its continuous tangent rather than tracing
    # between different folds of the support mesh.
    px, py = pixel_projection(work, "HEAD_LEFT", pts).T
    contact = smoothstep(85,95,py) * (1-smoothstep(121,132,py))
    offsets *= (1-contact*(1-smoothstep(2,13,px-contact_edge(py))))[:,None]
    offsets -= np.sum(offsets * normals, axis=1)[:,None] * normals
    for start, count in zip(starts, counts):
        strand = offsets[start:start+count]
        if not strand.any():
            continue
        # Scale the entire offset field on a shaft together so short
        # segments keep their length and a bend cannot turn into a hook.
        padded = np.pad(strand, ((2, 2), (0, 0)), mode="edge")
        weights = (1/16, 4/16, 6/16, 4/16, 1/16)
        strand[:] = sum(w * padded[i:i+count] for i, w in enumerate(weights))
        strand *= smoothstep(.0008, .0032, arc[start:start+count])[:,None]
        relative_change = np.linalg.norm(np.diff(strand, axis=0), axis=1)
        bound = np.max(relative_change / np.maximum(lengths[start+1:start+count], 1e-9))
        strand /= max(1, bound / .19)
    return offsets


def apply(work):
    if work.get(MARKER):
        return
    previous, frame = bpy.context.window.scene, work.frame_current
    try:
        bpy.context.window.scene = work
        work.frame_set(1)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        flows = {n: read_flow(work.objects[n]) for n in ("HEAD_FRONT","HEAD_LEFT","HEAD_RIGHT")}
        for obj in work.collection.children["Scalp"].all_objects:
            if obj.type == "CURVE":
                offset = shaft_offset(work, obj, graph, flows)
                if np.any(offset):
                    write_offset(obj,offset)
        work[MARKER] = True
    finally:
        work.frame_set(frame)
        bpy.context.window.scene = previous
        bpy.context.view_layer.update()
