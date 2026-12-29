"""Model the malar roll, visible nasolabial bank and contraction above the nose."""

import bpy
import numpy as np

from mathutils import Vector
from mathutils.bvhtree import BVHTree

from portrait_brow_finish import NAMES
from portrait_groom_registration import write_offset
from portrait_motion_review import positions as strand_positions
from facial_pose import skin_surface, smoothstep
from portrait_eye_registration import FRONT_Z, PIXEL
from portrait_orbital_planes import LOWER_PAD


MARKER = "1860s | Anterior cheek roll and glabella"


def bell(x, center, width):
    return np.exp(-.5 * ((x - center) / width) ** 2)


def sculpt(p):
    x, y, z = p.T
    u = np.abs(y) / PIXEL
    row = 361.5 - (z - FRONT_Z) / PIXEL
    delta = np.zeros_like(p)
    # Carry the malar roll lower centrally. The upper limit is below the
    # orbital cushion and the temple-side fade ends before the sideburn roots.
    lateral = smoothstep(46, 64, u) * (1 - smoothstep(101, 114, u))
    cheek = lateral * smoothstep(.068, .082, x) * smoothstep(299, 309, row)
    cheek *= 1 - smoothstep(338, 349, row)
    crest = 321.5 - .0033 * (u - 74) ** 2
    roll = bell(row, crest, 11) * cheek
    # Small material-space sweep; most of the correction below comes from
    # the real surface sections, which contain a hollow and a convex lower lip.
    delta[:, 2] -= 1.5 * PIXEL * roll
    # The central frontal pad in the reconstruction plate rolls vertically
    # into the radix. Blend out the transverse ledge between the inner brows.
    glabella = ((1 - smoothstep(10, 18, u)) * smoothstep(204, 217, row)
                * (1 - smoothstep(246, 251, row)) * smoothstep(.082, .090, x))
    delta[:, 0] += glabella * (-.00108 * bell(row, 235.7, 6.8))
    return delta


def filtered_depth(tree, x0, x1, r0, r1, sigma):
    """Low-pass frontal skin sections in physical space, normalized over valid hits."""
    columns = np.arange(x0, x1 + 1)
    rows = np.arange(r0, r1 + 1)
    y = (columns - 255.5) * PIXEL
    z = FRONT_Z + (361.5 - rows) * PIXEL
    rays = np.empty((len(rows), len(columns)))
    back = Vector((-1, 0, 0))
    for j, height in enumerate(z):
        for i, lateral in enumerate(y):
            hit = tree.ray_cast(Vector((.16, lateral, height)), back, .13)[0]
            rays[j, i] = hit.x if hit is not None else np.nan
    valid = np.isfinite(rays)
    coords = np.arange(-int(3*sigma), int(3*sigma)+1)
    kernel = np.exp(-.5*(coords/sigma)**2)
    def blur(a):
        for axis in (0, 1):
            a = np.apply_along_axis(lambda v: np.convolve(v, kernel, "same"), axis, a)
        return a
    mean = blur(np.nan_to_num(rays)) / np.maximum(blur(valid.astype(float)), 1e-8)
    residual = np.where(valid, mean - rays, 0)
    # The face already turns away from the camera. Remove the broad slope
    # bias before fairing local hollows; otherwise a dark rim appears around
    # the edited footprint under transverse light.
    residual -= blur(residual) / np.maximum(blur(valid.astype(float)), 1e-8)
    residual = .0013 * np.tanh(residual / .0013)
    def sample(points):
        u = np.clip(255.5+points[:,1]/PIXEL-x0, 0, len(columns)-1.001)
        r = np.clip(361.5-(points[:,2]-FRONT_Z)/PIXEL-r0, 0, len(rows)-1.001)
        i, j = u.astype(int), r.astype(int)
        a,b = u-i,r-j
        return ((1-b)*((1-a)*residual[j,i]+a*residual[j,i+1])
                + b*((1-a)*residual[j+1,i]+a*residual[j+1,i+1]))
    return sample


def fair_planes(points, cheek, brow):
    x,y,z=points.T
    u=abs(y)/PIXEL
    row=361.5-(z-FRONT_Z)/PIXEL
    # Soften the full underside of the cheek. Stop on the cheek side of
    # the ala, and above both the moustache follicles and the sideburns.
    bank = smoothstep(36, 48, u) * (1-smoothstep(99, 116, u))
    bank *= smoothstep(298, 309, row) * (1-smoothstep(344, 354, row))
    bank *= smoothstep(.064,.082,x)
    # Inner brow pad above the nasal bridge. Preserve the moving wet margins
    # and outer brow crest; distribute the medial overhang along the forehead.
    medial = smoothstep(12,20,u)*(1-smoothstep(38,54,u))
    medial *= smoothstep(219,230,row)*(1-smoothstep(249,255,row))*smoothstep(.075,.089,x)
    bank *= bell(u, 66, 24) * bell(row, 326, 13)
    medial *= bell(u, 27, 12) * bell(row, 241, 9)
    return .82 * bank * cheek(points) + .52 * medial * brow(points)


def apply(work):
    body = work.objects["Alexander II | Body"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    if group.get(MARKER):
        return
    lookup = next(n for n in group.nodes if n.bl_idname == "GeometryNodeObjectInfo")
    table = lookup.inputs["Object"].default_value.data
    surface = body.modifiers["Portrait | Sculpt surface"]
    rig = work.objects["Alexander II | Audience rig"]
    window = bpy.context.window
    scene, frame, level, pose = window.scene, work.frame_current, surface.levels, rig.data.pose_position
    try:
        window.scene = work
        work.frame_set(1)
        rig.data.pose_position = "REST"
        surface.levels = surface.render_levels
        bpy.context.view_layer.update()
        p, faces = skin_surface(body, triangles=True)
        if len(p) != len(table.vertices):
            raise ValueError("Cheek detail requires the registered L2 skin")
        tree = BVHTree.FromPolygons(p, faces, all_triangles=True)
        cheek = filtered_depth(tree, 118, 393, 264, 395, 13)
        brow = filtered_depth(tree, 180, 331, 189, 292, 8)
        delta = sculpt(p)
        delta[:, 0] += fair_planes(p, cheek, brow)
        graph = bpy.context.evaluated_depsgraph_get()
        for name in NAMES:
            obj = work.objects[name]
            strands = strand_positions(obj, graph)[0]
            offset = np.zeros_like(strands)
            offset[:, 0] = fair_planes(strands, cheek, brow)
            write_offset(obj, offset)
        # This stationary offset table is evaluated before either armature.
        field = table.attributes[LOWER_PAD]
        values = np.empty(p.shape, dtype="f")
        field.data.foreach_get("vector", values.ravel())
        field.data.foreach_set("vector", (values + delta).astype("f").ravel())
        table.update()
        group[MARKER] = True
    finally:
        rig.data.pose_position = pose
        surface.levels = level
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()
