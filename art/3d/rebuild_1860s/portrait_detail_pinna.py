"""Reshape ear cartilage in the two registered profile projections."""
import bpy
import numpy as np
from mathutils.kdtree import KDTree

from portrait_motion_review import positions

from facial_pose import skin_surface, smoothstep
from portrait_orbital_planes import LOWER_PAD


MARKER = "1860s | Profile pinna landmarks"
CONTACT_MARKER = "1860s | Profile pinna at sideburn boundary"

# Independently read from the registered 512 x 724 renders and photographs.
# The last row of each entry holds the perimeter against neighbouring skin.
PROFILES = (
    ("HEAD_RIGHT", -1,
     ((198,278,200,277), (210,289,208,287), (210,302,208,294),
      (197,301,201,305), (189,307,194,312), (199,314,194,321),
      (214,313,218,310), (217,325,218,321), (220,336,220,331),
      (222,346,225,339), (227,340,231,334), (206,344,206,340),
      (190,265,190,265), (168,294,168,294), (176,329,176,329),
      (191,358,191,358), (218,374,218,374), (233,285,233,285),
      (241,322,241,322), (243,353,243,353))),
    ("HEAD_LEFT", 1,
     ((296,278,293,277), (284,289,283,287), (282,302,285,294),
      (298,301,293,305), (305,307,301,312), (296,313,301,321),
      (280,313,276,312), (279,325,276,321), (275,336,273,332),
      (271,347,270,339), (267,340,264,334), (289,344,289,340),
      (305,266,305,266), (329,295,329,295), (323,329,323,329),
      (308,358,308,358), (279,374,279,374), (266,285,266,285),
      (256,322,256,322), (254,353,254,353))),
)


def displace(points, work):
    """Blend projected landmark motions smoothly into the attachment."""
    offsets = np.zeros_like(points)
    for name, side, landmarks in PROFILES:
        plate = work.objects[name]
        width, height = plate.data.size
        scale = plate.empty_display_size / max(width, height)
        origin = np.asarray(plate.matrix_world.translation)
        px = (width - 1) / 2 - side * (points[:, 0] - origin[0]) / scale
        py = (height - 1) / 2 - (points[:, 2] - origin[2]) / scale
        start, target = np.split(np.asarray(landmarks, dtype=float), 2, axis=1)
        uv = np.column_stack((px, py))
        minimum, maximum = start.min(axis=0), start.max(axis=0)
        region = np.flatnonzero(
            np.all((uv > minimum - 15) & (uv < maximum + 15), axis=1)
            & (side * points[:, 1] > .032)
        )
        # The regularized radial basis moves existing folds with their texture
        # and gives a single continuous deformation on both sides of the pinna.
        def kernel(a, b):
            distance_squared = np.sum((a[:, None] - b[None, :]) ** 2, axis=2)
            return np.exp(-distance_squared / (2 * 12 ** 2))

        weights = np.linalg.solve(kernel(start, start) + .30 * np.eye(len(start)),
                                  target - start)
        shift = kernel(uv[region], start) @ weights
        taper = smoothstep(.032, .041, side * points[region, 1])
        offsets[region, 0] = -side * shift[:, 0] * scale * taper
        offsets[region, 2] = -shift[:, 1] * scale * taper
    return offsets


def preserve_whisker_contact(points, delta, work):
    """Blend the pinna warp out across the skin where sideburns touch it."""
    graph = bpy.context.evaluated_depsgraph_get()
    for side, sign in (("L", 1), ("R", -1)):
        obj = work.objects[f"Side whiskers.{side}"]
        shafts = positions(obj, graph)[0]
        region = np.flatnonzero((sign * points[:, 1] > 0) & np.any(delta, axis=1))
        lower = points[region].min(axis=0) - .005
        upper = points[region].max(axis=0) + .005
        samples = shafts[np.all((shafts >= lower) & (shafts <= upper), axis=1)]
        if len(samples) == 0:
            continue
        tree = KDTree(len(samples))
        for i, point in enumerate(samples):
            tree.insert(point, i)
        tree.balance()
        distance = np.array([tree.find(point)[2] for point in points[region]])
        delta[region] *= smoothstep(.0018, .0045, distance)[:, None]
    return delta

def apply(work):
    """Store rest-space pinna offsets in the portrait's L2 static field."""
    body = work.objects["Alexander II | Body"]
    group = body.modifiers["Blink | Inner margin contact (L2)"].node_group
    if group.get(CONTACT_MARKER):
        return
    lookup = next(node for node in group.nodes if node.bl_idname == "GeometryNodeObjectInfo")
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
        points = skin_surface(body)
        if len(points) != len(table.vertices):
            raise ValueError("Pinna deformation requires the registered L2 portrait skin")
        if group.get(MARKER):
            # Remove the earlier unguarded deformation by recovering its
            # input coordinates, then evaluate the protected rest field.
            original = points.copy()
            for _ in range(12):
                original = points - displace(original, work)
            applied = points - original
        else:
            original = points
            applied = np.zeros_like(points)
        guarded = preserve_whisker_contact(original, displace(original, work), work)
        delta = (guarded - applied) @ np.linalg.inv(np.asarray(body.matrix_world)[:3, :3]).T
        field = table.attributes[LOWER_PAD]
        values = np.empty(points.shape, dtype="f")
        field.data.foreach_get("vector", values.ravel())
        field.data.foreach_set("vector", (values + delta).astype("f").ravel())
        table.update()
        group[MARKER] = True
        group[CONTACT_MARKER] = True
    finally:
        rig.data.pose_position = pose
        surface.levels = level
        work.frame_set(frame)
        window.scene = scene
        bpy.context.view_layer.update()

