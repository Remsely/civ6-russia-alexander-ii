"""Fit the portrait on the continuous CC0 body. Run inside background Blender."""

import argparse
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from face_landmarks import LANDMARKS
from face_sculpt import build_multires

BUILD = HERE.parents[2] / "art/build/rebuild-1860s"
BODY = "Alexander II | Body"
PORTRAIT = "Alexander II | Portrait"
# The head planes are 512 x 724. Register their size and profile origin to
# the independently drawn full-body front and profile, nose to ear to nape.
PLANE_SCALE = 0.95
PROFILE_OFFSET = 0.044
DONOR_UNIT = 1 / (1900 * 1.68996102)


def source_world(f, p, v):
    return np.array((.09065681 + (p - 367.46344) * DONOR_UNIT,
                     f * DONOR_UNIT, .93449163 + (267 - v) * DONOR_UNIT))


def target_world(f, p, v):
    front_pixel = .26291906834 / 724
    profile_pixel = .25824496150 / 724
    return np.array((PROFILE_OFFSET + PLANE_SCALE * (p - 256) * profile_pixel,
                     PLANE_SCALE * f * front_pixel,
                     1 + PLANE_SCALE * (.88597154617 + (362 - v) * front_pixel - 1)))


class PortraitFit:
    """3D polyharmonic interpolation accompanied by an affine term."""
    def __init__(self):
        src, dst = [], []
        for _, a, b in LANDMARKS:
            for side in ((1, -1) if a[0] else (1,)):
                src.append(source_world(side * a[0], *a[1:]))
                dst.append(target_world(side * b[0], *b[1:]))
        self.origin = np.array((.05, 0, .92))
        self.centres = (np.array(src) - self.origin) * 100
        delta = np.array(dst) - np.array(src)
        n = len(src)
        mat = self.features(self.centres)
        # The independent profile and front are estimates; avoid ripples
        # between closely spaced annotations and retain the donor's fine folds.
        mat[:, :n] -= .07 * np.eye(n)
        saddle = np.vstack([mat, np.hstack([mat[:, n:].T, np.zeros((4, 4))])])
        self.coefficients = np.linalg.solve(saddle, np.vstack((delta, np.zeros((4, 3)))))

    def features(self, p):
        radius = np.linalg.norm(p[:, None] - self.centres, axis=2)
        return np.column_stack((radius, np.ones(len(p)), p))

    def displace(self, p):
        return self.features((p - self.origin) * 100) @ self.coefficients


def smoothstep(start, end, val):
    t = np.clip((val - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def portrait_key(body, fit, baseline):
    if body.data.shape_keys and PORTRAIT in body.data.shape_keys.key_blocks:
        raise ValueError("Input already contains the portrait fit")
    if not body.data.shape_keys:
        body.shape_key_add(name="Basis")
    face = body.shape_key_add(name=PORTRAIT, from_mix=False)
    p = np.array([v.co[:] for v in baseline.vertices])
    # Move the jaw at its actual anterior position. The posterior-lateral
    # attachment of the neck stays on the trapezius, where a shared vertical
    # ramp would otherwise pull a ditch into each shoulder at |Y| ~= .06H.
    anterior = smoothstep(.043, .085, p[:, 0])
    lateral = smoothstep(.032, .055, abs(p[:, 1]))
    start = .843 - .039 * anterior + .008 * lateral
    end = .905 - .042 * anterior
    weight = smoothstep(start, end, p[:, 2])
    weight *= 1 - lateral * (1 - smoothstep(.858, .895, p[:, 2]))
    active = weight > 0
    updated = np.array([v.co[:] for v in body.data.shape_keys.key_blocks[0].data])
    updated[active] += weight[active, None] * fit.displace(p[active])
    face.data.foreach_set("co", updated.astype('f').ravel())
    face.value = 1
    body["portrait_reference"] = "heads/front.png + profile-nose-right.png; three-quarter.png held out"


def eye_material(name, rgb, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    return mat


def iris_surface(eye, mats):
    """Conform the visible iris to the original globe; retain the globe UV."""
    for mat in mats:
        eye.data.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(eye.data)
    surface = BVHTree.FromBMesh(bm)
    segments = 64
    rings = []
    for radius, material_index in ((.00344, 1), (.00324, 2), (.0029, 2), (.0025, 2),
                                   (.0021, 2), (.0017, 2), (.00140, 3), (.00105, 3),
                                   (.00070, 3), (.00035, 3)):
        ring = []
        for theta in np.arange(segments) * (2 * np.pi / segments):
            y, z = radius * np.cos(theta), radius * np.sin(theta)
            hit, normal, _, _ = surface.ray_cast(Vector((.015, y, z)), Vector((-1, 0, 0)))
            ring.append(bm.verts.new(hit + Vector((.000095, 0, 0))))
        if rings:
            outer, outer_material = rings[-1]
            for i in range(segments):
                j = (i + 1) % segments
                face = bm.faces.new((outer[i], outer[j], ring[j], ring[i]))
                face.material_index = outer_material
                face.smooth = True
        rings.append((ring, material_index))
    centre_hit, _, _, _ = surface.ray_cast(Vector((.015, 0, 0)), Vector((-1, 0, 0)))
    centre = bm.verts.new(centre_hit + Vector((.000095, 0, 0)))
    ring, material_index = rings[-1]
    for i in range(segments):
        face = bm.faces.new((ring[i], ring[(i + 1) % segments], centre))
        face.material_index = material_index
        face.smooth = True
    bm.to_mesh(eye.data)
    bm.free()
    for polygon in eye.data.polygons:
        polygon.use_smooth = True


def fit_eyes(body, fit):
    mats = [eye_material("Eyes | Sclera", (.62, .57, .49), .36),
            eye_material("Eyes | Limbal rim", (.035, .045, .041), .3),
            eye_material("Eyes | Grey hazel iris", (.116, .146, .125), .29),
            eye_material("Eyes | Pupil", (.008, .009, .007), .22)]
    for side in "LR":
        eye = bpy.data.objects[f"Eye.{side}"]
        iris_surface(eye, mats)
        c0 = np.array(eye.location)
        c1 = c0 + fit.displace(c0[None])[0]
        c1[0] -= .00025
        local = np.array([v.co[:] for v in eye.data.vertices])
        base = eye.shape_key_add(name="Basis")
        fitted = eye.shape_key_add(name=PORTRAIT, from_mix=False)
        eye.location = c1
        base.data.foreach_set("co", (local + c0 - c1).astype('f').ravel())
        fitted.data.foreach_set("co", (local * 1.18).astype('f').ravel())
        drv = fitted.driver_add("value").driver
        drv.type = "AVERAGE"
        var = drv.variables.new()
        var.name = "portrait"
        var.targets[0].id_type = "KEY"
        var.targets[0].id = body.data.shape_keys
        var.targets[0].data_path = f'key_blocks["{PORTRAIT}"].value'


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=BUILD / "face.blend")
    cli.add_argument("--baseline", type=Path, default=BUILD / "body-source/body-normalized.blend")
    cli.add_argument("--bundle", type=Path, default=BUILD / "body-source/human-base-meshes-bundle-v1.4.1/human_base_meshes_bundle.blend")
    args = cli.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    body = bpy.data.objects[BODY]
    if len(body.data.vertices) != 10582:
        raise ValueError("Expected the original Blender Studio realistic male vertex layout")
    baseline = body.data
    if Path(bpy.data.filepath).resolve() != args.baseline.resolve():
        with bpy.data.libraries.load(str(args.baseline.resolve())) as (_, selected):
            selected.meshes = ["Alexander II | Continuous Body Cage"]
        baseline = selected.meshes[0]
    fit = PortraitFit()
    portrait_key(body, fit, baseline)
    if baseline != body.data:
        bpy.data.meshes.remove(baseline)
    fit_eyes(body, fit)
    build_multires(body, args.bundle.resolve())
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()), compress=True)


if __name__ == "__main__":
    main()
