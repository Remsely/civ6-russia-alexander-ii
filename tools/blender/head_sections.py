"""Intersect the evaluated Head mesh with fixed anatomical planes."""
from collections import Counter

import bpy
from mathutils import Vector


# All offsets and chart bounds are millimeters from the baseline eye midpoint.
SECTIONS = {
    "midline": {
        "title": "Midline · lips and chin",
        "normal": "left", "offset_mm": 0,
        "axes": ["forward", "up"], "window_mm": [[-100, 65], [-145, -35]],
    },
    "left_cheek": {
        "title": "Alexander's left cheek and jaw",
        "normal": "left", "offset_mm": 55,
        "axes": ["forward", "up"], "window_mm": [[-100, 65], [-145, -35]],
    },
    "right_cheek": {
        "title": "Alexander's right cheek and jaw",
        "normal": "left", "offset_mm": -55,
        "axes": ["forward", "up"], "window_mm": [[-100, 65], [-145, -35]],
    },
    "horizontal_jaw": {
        "title": "Horizontal cut · jaw",
        "normal": "up", "offset_mm": -106,
        "axes": ["left", "forward"], "window_mm": [[-120, 125], [-120, 65]],
    },
}
AXIS = {"left": 0, "forward": 1, "up": 2}
PLANE_EPSILON_MM = .0001


def cut_triangles(vertices, triangles, definition):
    """Return the intersection segments in the two coordinates of this plane."""
    normal = AXIS[definition["normal"]]
    axes = [AXIS[name] for name in definition["axes"]]
    distances = [vertex[normal] - definition["offset_mm"] for vertex in vertices]
    sides = [1 if d > PLANE_EPSILON_MM else -1 if d < -PLANE_EPSILON_MM else 0 for d in distances]
    coplanar_edges = Counter()
    segments = set()

    def planar(vertex):
        return tuple(round(vertices[vertex][axis], 6) for axis in axes)

    def add_segment(point_a, point_b):
        if point_a != point_b:
            segments.add(tuple(sorted((point_a, point_b))))

    for a, b, c in triangles:
        sa, sb, sc = sides[a], sides[b], sides[c]
        if sa == sb == sc:
            if sa == 0:
                # A face in the plane has area. Draw its boundary, omitting shared edges.
                coplanar_edges.update(tuple(sorted(edge)) for edge in ((a, b), (b, c), (c, a)))
            continue
        intersections = [planar(i) for i in (a, b, c) if sides[i] == 0]
        for i, j in ((a, b), (b, c), (c, a)):
            if sides[i] * sides[j] < 0:
                weight = distances[i] / (distances[i] - distances[j])
                intersections.append(tuple(
                    round(vertices[i][axis] + weight * (vertices[j][axis] - vertices[i][axis]), 6)
                    for axis in axes
                ))
        if len(intersections) == 2:
            add_segment(*intersections)

    for (a, b), count in coplanar_edges.items():
        if count == 1:
            add_segment(planar(a), planar(b))
    return sorted(segments)


def capture_sections(scene, transform, basis):
    """Measure a scene frame in the same baseline basis as the other comparison side."""
    head = scene.objects.get("Head")
    if head is None or head.type != "MESH":
        raise ValueError("Sections require the Head mesh.")
    if scene.unit_settings.scale_length != basis["world_scale"]:
        raise ValueError("Sections require the baseline and candidate to share the scene unit scale.")

    origin = Vector(basis["origin"])
    axes = [Vector(basis[name]) for name in AXIS]
    millimeters = 1000 * basis["world_scale"]
    evaluated = head.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        matrix = transform.inverted() @ evaluated.matrix_world
        points = [matrix @ vertex.co - origin for vertex in mesh.vertices]
        vertices = [tuple(point.dot(axis) * millimeters for axis in axes) for point in points]
        mesh.calc_loop_triangles()
        triangles = [tuple(triangle.vertices) for triangle in mesh.loop_triangles]
    finally:
        evaluated.to_mesh_clear()

    sections = {}
    for name, definition in SECTIONS.items():
        segments = cut_triangles(vertices, triangles, definition)
        if not segments:
            raise ValueError(f"Section {name!r} does not intersect the evaluated Head mesh.")
        sections[name] = {**definition, "segments_mm": segments}
    return {
        "schema_version": 1,
        "mesh": head.name,
        "frame": scene.frame_current,
        "world_scale": basis["world_scale"],
        "basis": {name: basis[name] for name in ("origin", *AXIS)},
        "triangles": len(triangles),
        "sections": sections,
    }
