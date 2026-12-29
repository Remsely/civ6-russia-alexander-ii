"""Lay overlapping, tapered shafts across the exposed face of the temple wave."""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facial_pose import smoothstep
from portrait_groom_registration import bump
from portrait_motion import add_strand_lag
from scalp_groom import ORIGIN, Skin, add_fiber, curve_layer


NAME = "Scalp | Temple arch fibers"


def arch_path(bearing):
    # Centre of the raised bank, measured on the support in the profile
    # and three-quarter views. The strand turns down as it enters the temple.
    return (32.7 + 4.1 * bump(bearing, -3, 17) - 2.4 * bump(bearing, -50, 14)
            + 13.8 * bump(bearing, -107, 21))


def trace_lock(tree, skin, bearing, incline, loft):
    theta, phi = np.radians(bearing), np.radians(incline)
    rays = np.column_stack((np.cos(theta)*np.sin(phi), np.sin(theta)*np.sin(phi), np.cos(phi)))
    depths = []
    for ray in rays:
        # Enter from outside. The support folds back against the head at
        # its leading edge; a ray from within could land on its underside.
        direction = Vector(ray)
        p, normal, _, _ = tree.ray_cast(ORIGIN + .14 * direction, -direction, .14)
        if p is None or normal.dot(direction) < .19:
            break
        depth = (p - ORIGIN).length
        skin_depth = skin.ray_cast(ORIGIN, direction, .14)[3]
        if skin_depth is not None:
            if skin_depth - depth > .00155:
                break
            depth = max(depth, skin_depth)
        if depths and abs(depth - depths[-1]) > .0016:
            break
        depths.append(depth)
    if len(depths) < 12:
        return None
    depth = np.array(depths)
    along = np.linspace(0, 1, len(depth))
    # Bridge the small depressions inside a lock. Its first control stays
    # embedded in the actual support, its free end lies back on the bank.
    envelope = np.convolve(np.pad(depth, 4, mode="edge"), (np.array((1,2,3,4,5,4,3,2,1))/25), "valid")
    emergence = smoothstep(0, .18, along)
    relief = np.maximum(0, envelope-depth) + loft * np.sin(np.pi * along)**.85
    radius = depth + emergence * relief - .00007 * (1-emergence)
    return np.asarray(ORIGIN) + radius[:, None] * rays[:len(radius)]


def turned_surface(tree, skin, rng):
    """Trace the tucked-under face of the curl from its exposed side."""
    # This bank folds beneath the spherical scalp chart. Use a second,
    # oblique surface chart whose normal faces the recess. The registered
    # oblique view fixes its axes and the measured longitudinal section.
    lateral = Vector((.373854, .927217, -.022383))
    vertical = Vector((.034022, .010407, .999367))
    toward = Vector((.926863, -.374379, -.027655))
    unit = .249218 / 724
    guide = ((170,137), (181,126), (190,115), (201,106), (213,100),
             (228,96), (239,96.8), (250,99), (265,103), (282,110),
             (296,114), (312,113))
    # Interpolate a rounded section through the observed points; derivatives
    # are continuous where the bank rolls through the high turn.
    gx, gy = np.asarray(guide, float).T
    slopes = np.gradient(gy, gx)
    for band in np.linspace(-7, 8, 34):
        phase = rng.uniform(-np.pi, np.pi)
        for root in np.linspace(219, 288, 10):
            start = root + rng.uniform(-5, 5)
            end = max(174 + rng.uniform(-3, 3), start-rng.uniform(30, 66))
            u = np.linspace(start, end, round((start-end)/1.45)+1)
            j = np.clip(gx.searchsorted(u)-1, 0, len(gx)-2)
            span = gx[j+1]-gx[j]
            t = (u-gx[j])/span
            row = ((1+2*t)*(1-t)**2*gy[j] + t*(1-t)**2*span*slopes[j]
                   + (3-2*t)*t**2*gy[j+1] + t**2*(t-1)*span*slopes[j+1])
            row += band + .68*np.sin(u/16+phase) + rng.uniform(-.45, .45)
            hits, normals = [], []
            for col, v in zip(u, row):
                origin = ORIGIN + unit*(float(col-273.533)*lateral + float(234.210-v)*vertical)
                hit, normal, _, _ = tree.ray_cast(origin + .14*toward, -toward, .24)
                if hit is None or normal.dot(toward) < .20:
                    break
                skin_hit, skin_normal, _, _ = skin.ray_cast(origin + .14*toward, -toward, .24)
                if skin_hit is not None and (skin_hit-hit).dot(toward) > 0:
                    if (skin_hit-hit).dot(toward) > .00155:
                        break
                    hit, normal = skin_hit, skin_normal
                if hit.y > -.009 or (hits and (hit-hits[-1]).length > .0017):
                    break
                hits.append(hit)
                normals.append(normal)
            if len(hits) >= 13:
                along = np.linspace(0, 1, len(hits))
                loft = rng.uniform(.00012, .00042)*np.sin(np.pi*along)**.85
                loft -= .00006*(1-smoothstep(0,.15,along))
                points = np.asarray(hits) + np.asarray(normals)*loft[:,None]
                # The carrier has a lip at the turn. A hair bridges a
                # tight bend there, while its root remains on the surface.
                forward = np.asarray(toward)
                depths = points @ forward
                # Fair only the local bend. A linear depth slope along
                # the wall is already smooth and must retain its clearance.
                steps = np.arange(len(points))
                extended = np.r_[3*depths[0]-2*depths[1], 2*depths[0]-depths[1], depths,
                                 2*depths[-1]-depths[-2], 3*depths[-1]-2*depths[-2]]
                smooth = np.convolve(extended, [.10,.24,.32,.24,.10], "valid")
                deficit = np.maximum(0, depths-smooth)
                correction = np.max(deficit[None,:]*np.exp(-.5*((steps[:,None]-steps[None,:])/2)**2),axis=1)
                offset = np.clip(smooth+correction-depths, 0, .00042)*smoothstep(0,.15,along)
                yield points + offset[:,None]*forward


def apply(work):
    if work.objects.get(NAME):
        return
    window = bpy.context.window
    previous, frame = window.scene, work.frame_current
    try:
        window.scene = work
        work.frame_set(1)
        bpy.context.view_layer.update()
        skin = Skin(work).tree
        cap = work.objects["Scalp | Root bed"].evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = cap.data
        mesh.calc_loop_triangles()
        tree = BVHTree.FromPolygons([cap.matrix_world @ v.co for v in mesh.vertices],
                                   [tuple(t.vertices) for t in mesh.loop_triangles], all_triangles=True)
        donor = work.objects["Scalp | Forelock"]
        layer = curve_layer(work.collection.children["Scalp"], NAME, donor.data.materials, .000125)
        layer.parent, layer.parent_type, layer.parent_bone = donor.parent, donor.parent_type, donor.parent_bone
        layer.matrix_parent_inverse, layer.matrix_basis = donor.matrix_parent_inverse.copy(), donor.matrix_basis.copy()
        inverse = np.array(donor.matrix_world.inverted())
        rng = np.random.default_rng(1867)
        def place(points):
            t = np.linspace(0, 1, len(points))
            radii = (.72 + .28*smoothstep(0, .12, t)) * (1-.97*smoothstep(.57, 1, t))
            local = points @ inverse[:3,:3].T + inverse[:3,3]
            color = rng.choice(5, p=(.11,.26,.38,.20,.05))
            add_fiber(layer, local, radii*rng.uniform(.68, 1.14), int(color))
        # Overlap families along the bank. Adjacent fibers share the same
        # large turn while their roots, tips, widths and relief vary.
        for lane in np.linspace(-7, 7, 15):
            phase = rng.uniform(-np.pi, np.pi)
            for root in np.linspace(-60, -14, 30):
                start = root + rng.uniform(-3.2, 3.2)
                end = max(-94 + rng.uniform(-3, 3), start - rng.uniform(27, 45))
                bearing = np.linspace(start, end, round(start-end)+1)
                spread = lane + rng.normal(0, .66)
                incline = (arch_path(bearing) + spread + 1.25*np.sin(bearing/17+phase)
                           + .35*np.sin(bearing/9+phase) + rng.uniform(-.45, .45))
                points = trace_lock(tree, skin, bearing, incline, rng.uniform(.00022, .00070))
                if points is None:
                    continue
                place(points)
        for points in turned_surface(tree, skin, rng):
            place(points)
        if not len(layer.data.splines):
            raise ValueError("The temple wave has no attached fibers")
        bpy.context.view_layer.update()
        add_strand_lag(layer, donor.parent)
    finally:
        work.frame_set(frame)
        window.scene = previous
        bpy.context.view_layer.update()
