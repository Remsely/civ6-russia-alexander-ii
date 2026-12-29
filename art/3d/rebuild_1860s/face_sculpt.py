"""Secondary skin volumes on the neutral high-resolution portrait surface."""

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


def positions(mesh):
    data = np.empty(3 * len(mesh.vertices), 'f')
    mesh.vertices.foreach_get("co", data)
    return data.reshape(-1, 3)


def normals(mesh):
    data = np.empty(3 * len(mesh.vertices), 'f')
    mesh.vertices.foreach_get("normal", data)
    return data.reshape(-1, 3)


def portrait_volumes(points, normal):
    # Control strokes are drawn in the fitted front-view coordinates. Their
    # depth and facing masks keep the matching points on the sides, inside
    # the lip and at the back of the head unaffected.
    unit = .95 * .26291906834 / 724
    u = abs(points[:, 1]) / unit
    row = 362 - ((points[:, 2] - 1) / .95 + 1 - .88597154617) / (unit / .95)
    profile = (points[:, 0] - .044) / (.95 * .25824496150 / 724) + 256
    forward = np.clip((profile - 300) / 42, 0, 1) * np.clip((normal[:, 0] + .1) / .55, 0, 1)

    def oval(x, y, w, h):
        return np.exp(-.5 * (((u-x)/w)**2 + ((row-y)/h)**2))

    def lid_line(offset, thickness):
        arch = 279 + 7 * np.exp(-((u-58)/22)**2) - .13 * (u-58)
        return np.exp(-.5 * ((row-arch-offset)/thickness)**2) * np.exp(-.5*((u-63)/20)**2)

    def cheek_line(offset, width):
        line = 32 + .68 * (row-348) - .0030*(row-348)**2
        return np.exp(-.5 * ((u-line-offset)/width)**2) * np.exp(-.5 * ((row-376)/23)**2)

    # Orbital margins and infraorbital fat step down onto the cheek.
    depth = .00105*lid_line(-3, 4.8) - .00054*lid_line(3, 2.8)
    depth += .00062*oval(87, 275.5, 7, 3) - .00034*oval(87, 270.5, 6, 2.4)
    depth += .00150*oval(61, 245, 27, 6) + .00080*oval(37, 251, 11, 9)
    depth -= .00054*oval(32, 283, 7, 7)
    # Malar prominence and softer nasolabial folds approaching the commissure.
    depth += .00150*oval(89, 310, 24, 14) + .00155*cheek_line(8, 8.5) - .00072*cheek_line(0, 3)
    depth -= .00045*oval(58, 407, 5, 6)
    # Chin pad and philtral columns remain distinct even without the moustache.
    depth += .00106*oval(24, 451, 29, 12) - .00027*oval(8, 429, 24, 5)
    depth += .0005*oval(10, 375, 2.8, 8) - .00043*oval(0, 375, 3, 7)
    depth += .00075*oval(15, 390, 9, 3.6) + .00045*oval(0, 394, 7, 3)
    depth += .00058*oval(18, 407, 16, 4.6)
    # Two broad forehead furrows turn away and fade at the temples.
    for level, amplitude in ((184, .00023), (207, .00032)):
        line = level + .00110*(u-36)**2 + 1.7*np.sin(u/14 + level*.08)
        fade = np.exp(-.5*((u-41)/37)**2)
        depth += fade*amplitude*(.58*np.exp(-.5*((row-line-4)/3.8)**2)
                                  - np.exp(-.5*((row-line)/2.7)**2))
    return depth * forward


def smooth_outer_canthi(mesh, points):
    # Join the thin terminal eyelid ridge gradually to the lateral orbit.
    unit = .95 * .26291906834 / 724
    u = abs(points[:, 1]) / unit
    row = 362 - ((points[:, 2] - 1) / .95 + 1 - .88597154617) / (unit / .95)
    w = np.exp(-.5 * (((u-87)/6.5)**2 + ((row-272)/5)**2)) * (points[:, 0] > .062)
    edges = np.empty(2 * len(mesh.edges), dtype=np.int32)
    mesh.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    edges = edges[(w[edges] > .003).any(axis=1)]
    origin, neighbor = np.concatenate((edges, edges[:, ::-1])).T
    degree = np.bincount(origin, minlength=len(points))
    idx = np.flatnonzero((degree > 0) & (w > .003))
    for _ in range(6):
        total = np.zeros_like(points)
        np.add.at(total, origin, points[neighbor])
        points[idx] += (.38*w[idx, None]) * (total[idx]/degree[idx, None] - points[idx])

def contact_vertices(points, triangles):
    tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    pairs = [(i, j) for i, j in tree.overlap(tree) if i < j
             and not np.any(triangles[i, :, None] == triangles[j])]
    return triangles[np.array(pairs)].ravel() if pairs else []


def fade_at_contact(gain, edges, indices):
    affected = np.zeros(len(gain), dtype=bool)
    affected[indices] = True
    for weight in (0, 0, 0, .03, .12, .30, .55, .78, .93):
        gain[affected] = np.minimum(gain[affected], weight)
        affected[edges[np.any(affected[edges], axis=1)].ravel()] = True


def preserve_contact_surfaces(mesh, base, proposed):
    """Keep opposed inner eyelid and vermilion surfaces clear at sculpt density."""
    mesh.calc_loop_triangles()
    all_triangles = np.array([tuple(t.vertices) for t in mesh.loop_triangles], dtype=np.int32)
    # Only the head has a sculpt delta. Include its unmodified immediate
    # surroundings so that their triangles participate in the same test.
    triangles = all_triangles[np.max(base[all_triangles, 2], axis=1) > .827]
    edges = np.empty(2 * len(mesh.edges), dtype=np.int32)
    mesh.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    gain = np.ones(len(base))
    delta = proposed - base
    for _ in range(12):
        trial = base + gain[:, None] * delta
        indices = contact_vertices(trial, triangles)
        if not len(indices):
            return trial
        # Restore the underlying collision-free anatomical cage where the
        # sculpt squeezed opposing sheets together. Fade detail across the
        # neighboring edge loops rather than leaving a hard transition.
        fade_at_contact(gain, edges, indices)
    raise RuntimeError("Secondary sculpt could not preserve eyelid/lip clearance")


def relax_lip_seal(points):
    # Contract space continuously about the neutral lip line. Both sides
    # move together and retain a small clearance along the wet inner edge.
    y = abs(points[:, 1])
    centre = .87891 + .00035*np.exp(-((y-.0075)/.0045)**2) - .00145*(y/.018)**2
    d = points[:, 2] - centre
    w = np.clip((.021-y)/.004, 0, 1) * np.clip((points[:, 0]-.074)/.010, 0, 1)
    points[:, 2] -= .88*w*d*np.exp(-.5*(d/.00145)**2)


def build_multires(body, bundle):
    deps = bpy.context.evaluated_depsgraph_get()
    body.modifiers[0].levels = 2
    deps.update()
    high_mesh = bpy.data.meshes.new_from_object(body.evaluated_get(deps))
    points = positions(high_mesh)
    final_normals = normals(high_mesh)

    # Recover the CC0 artist's high-frequency eyelid, lip and ear detail
    # discarded by an ordinary Catmull-Clark preview of the 10k cage.
    with bpy.data.libraries.load(str(bundle)) as (_, selected):
        selected.objects = ["GEO-body_male_realistic"]
    source = selected.objects[0]
    bpy.context.scene.collection.objects.link(source)
    source.modifiers[0].levels = 2
    deps.update()
    sculpted = positions(source.evaluated_get(deps).data)
    source.modifiers.clear()
    source.modifiers.new("Unsculpted donor", "SUBSURF").levels = 2
    deps.update()
    smooth_mesh = source.evaluated_get(deps).data
    smooth = positions(smooth_mesh)
    if smooth.shape != points.shape:
        raise ValueError("Source and output subdivision topology differ")
    normal_detail = np.sum((sculpted-smooth) * normals(smooth_mesh), axis=1)
    bpy.data.objects.remove(source, do_unlink=True)
    blend = np.clip((points[:, 2] - .837) / .026, 0, 1)
    x, y, z = points.T
    # A fold has two closely spaced, oppositely oriented surfaces. Pushing
    # each along its own normal pinches the fold. Move these areas in the
    # same anterior direction and leave the inner walls of the donor intact.
    orbital_margin = np.exp(-.5*(((abs(y)-.020)/.012)**4 + ((z-.9255)/.0050)**4))
    lip_margin = np.exp(-.5*((y/.019)**4 + ((z-.879)/.0028)**4))
    fold = np.maximum(orbital_margin, lip_margin) * np.clip((x-.064)/.010, 0, 1)
    native_offset = normal_detail * .59 * blend * (1 - .98*fold)
    target_points = points + final_normals * native_offset[:, None]
    sculpt_direction = final_normals * (1 - fold[:, None])
    sculpt_direction[:, 0] += fold
    target_points += sculpt_direction * portrait_volumes(points, final_normals)[:, None]
    smooth_outer_canthi(high_mesh, target_points)
    target_points = preserve_contact_surfaces(high_mesh, points, target_points)
    relax_lip_seal(target_points)
    high_mesh.vertices.foreach_set("co", target_points.astype('f').ravel())
    target = bpy.data.objects.new("Portrait sculpt transfer", high_mesh)
    bpy.context.scene.collection.objects.link(target)
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    body.modifiers.clear()
    multires = body.modifiers.new("Portrait | Sculpt surface", "MULTIRES")
    for _ in range(2):
        bpy.ops.object.multires_subdivide(modifier=multires.name, mode="CATMULL_CLARK")
    target.select_set(True)
    deps.update()
    # Multires stores tangent-space offsets. On a different shape-key base
    # these offsets rotate with the surface and may reach across a fold at
    # an intermediate position even when the portrait itself is clear.
    key = body.data.shape_keys.key_blocks["Alexander II | Portrait"]
    high_mesh.calc_loop_triangles()
    tri = np.array([t.vertices[:] for t in high_mesh.loop_triangles], 'i')
    tri = tri[np.max(points[tri, 2], axis=1) > .827]
    edges = np.array([e.vertices[:] for e in high_mesh.edges], 'i')
    strength = np.ones(len(points))
    for _ in range(8):
        key.value = 1
        deps.update()
        desired = points + (target_points-points) * strength[:, None]
        high_mesh.vertices.foreach_set("co", desired.astype('f').ravel())
        high_mesh.update()
        deps.update()
        result = bpy.ops.object.multires_reshape(modifier=multires.name)
        if "FINISHED" not in result:
            raise RuntimeError(f"Failed to transfer portrait sculpt: {result}")
        offending = []
        for value in (0, .25, .5, .75, 1):
            key.value = value
            deps.update()
            actual = positions(body.evaluated_get(deps).data)
            offending.extend(contact_vertices(actual, tri))
        if not offending:
            break
        fade_at_contact(strength, edges, offending)
    else:
        raise RuntimeError("Secondary sculpt crosses a fold while blending the portrait key")
    bpy.data.objects.remove(target, do_unlink=True)
    bpy.data.meshes.remove(high_mesh)
    multires.levels = multires.sculpt_levels = multires.render_levels = 2
    body["portrait_sculpt"] = "Two multires levels; secondary orbital, cheek, chin and lip forms"
