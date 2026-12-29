"""Attach image selections to evaluated mesh triangles and reproject them."""
from array import array
from functools import cached_property
from hashlib import sha256
from math import isclose, isfinite
from struct import pack
from sys import byteorder

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc


# Blender-unit tolerance for a ray arriving back at its own surface.
SURFACE_EPSILON = .00003


class TopologyMismatch(ValueError):
    """An attached triangle cannot be replayed on the evaluated mesh."""


def topology_fingerprint(mesh):
    """Hash polygon loops and indexed edges, independently of positions and triangulation."""
    fingerprint = sha256(pack("<4Q", len(mesh.vertices), len(mesh.edges), len(mesh.loops), len(mesh.polygons)))
    for collection, field, width in (
        (mesh.edges, "vertices", 2),
        (mesh.loops, "vertex_index", 1),
        (mesh.polygons, "loop_total", 1),
    ):
        values = array("i", [0]) * (len(collection) * width)
        collection.foreach_get(field, values)
        if byteorder != "little":
            values.byteswap()
        fingerprint.update(values.tobytes())
    return fingerprint.hexdigest()


def render_meshes(layer_collection, names):
    if layer_collection.exclude or layer_collection.collection.hide_render:
        return
    for obj in layer_collection.collection.objects:
        if obj.type == "MESH" and not obj.hide_render and (names is None or obj.name in names):
            yield obj
    for child in layer_collection.children:
        yield from render_meshes(child, names)


def camera_ray(scene, camera, point):
    """Return the world ray segment between the camera clipping planes."""
    x, y = point
    data = camera.data
    frame = data.view_frame(scene=scene)
    min_x, max_x = min(corner.x for corner in frame), max(corner.x for corner in frame)
    min_y, max_y = min(corner.y for corner in frame), max(corner.y for corner in frame)
    local = Vector((min_x + x * (max_x - min_x), max_y - y * (max_y - min_y), frame[0].z))
    if data.type == "ORTHO":
        near = Vector((local.x, local.y, -data.clip_start))
        far = Vector((local.x, local.y, -data.clip_end))
    elif data.type == "PERSP":
        near = local * (-data.clip_start / local.z)
        far = local * (-data.clip_end / local.z)
    else:
        raise ValueError(f"Surface pins do not support {data.type} cameras")
    transform = camera.matrix_world.normalized()
    origin = transform @ near
    direction = transform @ far - origin
    return origin, direction.normalized(), direction.length


class SurfaceMesh:
    def __init__(self, obj, depsgraph):
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            self.base_topology = topology_fingerprint(obj.data)
            self.evaluated_topology = topology_fingerprint(mesh)
            self.vertices = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
            mesh.calc_loop_triangles()
            self.triangles = [tuple(triangle.vertices) for triangle in mesh.loop_triangles]
            self.polygons = [triangle.polygon_index for triangle in mesh.loop_triangles]
        finally:
            evaluated.to_mesh_clear()
        self.bvh = BVHTree.FromPolygons(self.vertices, self.triangles, all_triangles=True)

    @cached_property
    def triangles_by_polygon(self):
        result = {}
        for polygon, indices in zip(self.polygons, self.triangles, strict=True):
            result.setdefault(polygon, set()).add(tuple(sorted(indices)))
        return result


class SurfacePins:
    """Reuse evaluated mesh snapshots across views of one configured render frame.

    Occlusion models opaque evaluated meshes in the configured view layer. Curves,
    instances, transparency and renderer-specific subdivision are outside the check.
    """

    def __init__(self, scene, mesh_names=None):
        self.scene = scene
        layer = bpy.context.view_layer
        self.depsgraph = bpy.context.evaluated_depsgraph_get()
        names = set(mesh_names) if mesh_names is not None else None
        self.objects = {obj.name: obj for obj in render_meshes(layer.layer_collection, names)}
        self.meshes = {}

    def _mesh(self, name):
        if name not in self.objects:
            raise ValueError(f"Mesh {name!r} is absent or hidden in the review")
        if name not in self.meshes:
            self.meshes[name] = SurfaceMesh(self.objects[name], self.depsgraph)
        return self.meshes[name]

    def _blocker(self, origin, direction, distance):
        nearest = distance - SURFACE_EPSILON
        blocker = None
        if nearest > 0:
            for name in sorted(self.objects):
                hit, _, _, depth = self._mesh(name).bvh.ray_cast(origin, direction, nearest)
                if hit is not None:
                    nearest, blocker = depth, name
        return blocker

    def capture(self, camera, mesh_name, point):
        if not isinstance(point, (list, tuple)) or len(point) != 2 or any(
            type(coord) not in (int, float) or not isfinite(coord) or not 0 <= coord <= 1 for coord in point
        ):
            raise ValueError("Surface pin needs an [x, y] point in normalized top-left coordinates")
        origin, direction, length = camera_ray(self.scene, camera, point)
        mesh = self._mesh(mesh_name)
        hit, _, triangle, distance = mesh.bvh.ray_cast(origin, direction, length)
        if hit is None:
            raise ValueError(f"Point {list(point)} misses mesh {mesh_name!r}")
        blocker = self._blocker(origin, direction, distance)
        if blocker is not None:
            raise ValueError(f"Point {list(point)} on mesh {mesh_name!r} is occluded by {blocker!r}")
        indices = mesh.triangles[triangle]
        weights = poly_3d_calc([mesh.vertices[index] for index in indices], hit)
        if not all(map(isfinite, weights)):
            raise ValueError(f"Point {list(point)} intersects a degenerate triangle on {mesh_name!r}")
        weights = [max(0., weight) for weight in weights]
        total = sum(weights)
        if total <= 0:
            raise ValueError(f"Point {list(point)} intersects a degenerate triangle on {mesh_name!r}")
        return {
            "schema_version": 1,
            "object": mesh_name,
            "base_topology_sha256": mesh.base_topology,
            "evaluated_topology_sha256": mesh.evaluated_topology,
            "polygon_index": mesh.polygons[triangle],
            "vertex_indices": list(indices),
            "barycentric": [weight / total for weight in weights],
            "selected_point": list(point),
        }

    def project(self, camera, anchor):
        if anchor.get("schema_version") != 1:
            raise ValueError("Unsupported surface pin schema")
        mesh = self._mesh(anchor["object"])
        if (mesh.base_topology != anchor["base_topology_sha256"]
                or mesh.evaluated_topology != anchor["evaluated_topology_sha256"]):
            raise TopologyMismatch(f"Mesh {anchor['object']!r} has different polygon topology")
        indices = anchor["vertex_indices"]
        triangles = mesh.triangles_by_polygon.get(anchor["polygon_index"], ())
        if len(indices) != 3 or any(type(index) is not int for index in indices) or tuple(sorted(indices)) not in triangles:
            raise TopologyMismatch(f"Attached triangle is absent from mesh {anchor['object']!r}")
        weights = anchor["barycentric"]
        if (len(weights) != 3 or any(type(weight) not in (int, float) or not 0 <= weight <= 1 for weight in weights)
                or not isclose(sum(weights), 1)):
            raise ValueError("Surface pin has invalid barycentric weights")
        world = sum((mesh.vertices[index] * weight for index, weight in zip(indices, weights, strict=True)),
                    Vector((0., 0., 0.)))
        projected = world_to_camera_view(self.scene, camera, world)
        point = [projected.x, 1 - projected.y]
        blocker = None
        if not all(0 <= coord <= 1 for coord in point) or not camera.data.clip_start <= projected.z <= camera.data.clip_end:
            status = "outside"
        else:
            origin, direction, _ = camera_ray(self.scene, camera, point)
            blocker = self._blocker(origin, direction, (world - origin).dot(direction))
            status = "occluded" if blocker is not None else "visible"
        return {"point": point, "status": status, "blocking_object": blocker, "world": list(world)}
