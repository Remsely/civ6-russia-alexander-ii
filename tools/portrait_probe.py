"""Small, reversible Sculta integration test and independent blink sampling analysis."""
from pathlib import Path
import math
import sys
import tempfile
import uuid

PORTRAIT = "603ba6466d74e0efd93183726365bdffab36cb93699af75d821d8d1c68477dd4"


def sampling(rows, frames):
    if (len(rows) != 144 or any(len(row) != 2 or not all(math.isfinite(x) for x in row)
                                for row in rows)):
        raise ValueError("Incomplete eyelid curves")
    for left, right in zip(frames, frames[1:]):
        if not 1 <= left < right <= len(rows):
            raise ValueError("Invalid source frames")
        window = rows[left-1:right]
        for side, label in enumerate("LR"):
            series = [row[side] for row in window]
            peak = max(abs(a-b) for a,b in zip(series, series[1:]))
            if peak > 0.001:
                yield label, left, right, series, peak


def run(h, action):
    import harness_worker
    import portrait_rust
    source = h.sha(h.MODEL)
    if source != PORTRAIT:
        raise ValueError("These calibrated probes require the approved 1860s reference.")
    scripts = h.ROOT/"tools/rust_lab"
    exe = h.blender_path()
    folder = h.ROOT/"art/build/scratch"/(action+"-"+uuid.uuid4().hex)
    folder.mkdir(parents=True)
    print(folder, flush=True)

    def blender(script, label, work, model=None):
        with h.slot():
            peak = h.run_blender([exe, "-b", "--factory-startup", "--disable-autoexec",
                                  *([model] if model else []), "-t", "4", "--python-exit-code", "1",
                                  "--python", script, "--", work, label], folder/(label+".log"))
        print(label, peak, "MiB", flush=True)

    if action == "eyelids":
        _, frames = h.clip_info(source)
        blender(Path(__file__), action, folder)
        rows = h.read(folder/"weights.json")
        for label, left, right, series, peak in sampling(rows, frames):
            if label == "R" and all(row[0] == row[1] for row in rows):
                continue
            print(f"{label} {left}->{right} | " + " ".join(f"{v:.3f}" for v in series)
                  + f" | max source step {peak:.3f} | skipped {right-left-1}")
        print("Left/right curves identical:", all(a == b for a,b in rows))
        print("Weights only. Inspect occlusion with check blink.")
    else:
        import shutil
        from argparse import Namespace
        core = h.OUT/"bin/face_core.exe"
        if (not core.is_file() or h.sha(core) != portrait_rust.CORE or
                h.sha(scripts/"face_core.rs") != portrait_rust.SOURCES["face_core.rs"]):
            raise ValueError("Run harness.ps1 rust to verify the local bundle")
        result = folder/"cheek-probe.blend"
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            work = Path(temp)
            scratch = work/"copy.blend"
            shutil.copyfile(h.MODEL, scratch)
            if h.sha(scratch) != source:
                raise ValueError("Incomplete copy")
            blender(Path(__file__), "extract", work, scratch)
            with harness_worker.job(None, 512 << 20) as handle:
                peak = harness_worker.run(handle, [core, "cheek", work/"base.f32", work/"base-rust-0.f32"],
                                          folder/"rust.log", work, 30, label="Sculta")
            print("Sculta", peak, "MiB", flush=True)
            blender(Path(__file__), "edit", work, scratch)
            candidate = work/result.name
            blender(Path(__file__), "verify", work, candidate)
            if h.sha(scratch) != source or h.sha(h.MODEL) != source:
                raise ValueError("Input changed")
            candidate.rename(result)
        print("Experimental copy:", result, flush=True)
        h.check(Namespace(model=result, test="all", jobs=1, full=True, fresh=False))
        h.groom(Namespace(model=result, fresh=False))
        print("Probe passed. No change to active portrait.")
    if h.sha(h.MODEL) != source:
        raise ValueError("Active model changed during probe")


def inside():
    import bpy
    import numpy as np
    import json
    import hashlib
    work = Path(sys.argv[-2]).resolve()
    mode = sys.argv[-1]
    root = Path(__file__).resolve().parents[1]
    if not work.is_relative_to(root/"art/build/scratch"):
        raise ValueError("Scratch only")
    if mode == "eyelids":
        with bpy.data.libraries.load(str(root/"art/3d/rebuild_1860s/alexander_portrait.blend"),
                                     link=False) as (available, requested):
            requested.actions = [n for n in available.actions if n == "Alexander II | Eyes, expression and vowels"]
        action, = requested.actions
        curves = [action.fcurves.find(f'key_blocks["Blink.{side}"].value') for side in "LR"]
        rows = [[curve.evaluate(f) for curve in curves] for f in range(1,145)]
        (work/"weights.json").write_text(json.dumps(rows), encoding="utf-8")
        return
    if Path(bpy.data.filepath).resolve() != work/("cheek-probe.blend" if mode == "verify" else "copy.blend"):
        raise ValueError("Wrong scene")
    mesh = bpy.data.scenes["WORK"].objects["Alexander II | Body"].data
    keys = mesh.shape_keys.key_blocks
    a = np.empty((len(mesh.vertices), 3), "<f4")
    keys[0].data.foreach_get("co", a.ravel())
    if mode == "extract":
        a.tofile(work/"base.f32")
        return
    if mode == "edit":
        edit = np.fromfile(work/"base-rust-0.f32", "<f4").reshape(a.shape)
        expected = a.copy()
        offset = a.astype("d") - [.092, .030, .895]
        r2 = np.einsum("ij,ij->i", offset, offset) / .014**2
        mask = r2 < 1
        scale = .04 * (a[mask, 2].astype("d") - .881) / .028 * (1 - r2[mask])**2
        xy = a[mask, :2].astype("d")
        expected[mask, :2] = xy + (xy - [.065, .030]) * scale[:, None]
        if not np.array_equal(expected, edit):
            raise ValueError("Sculta differs from the NumPy reference")
        delta = edit - a
        distance = np.linalg.norm(delta,axis=1)
        if not np.isfinite(delta).all() or not 0 < distance.max() <= .001:
            raise ValueError("Invalid cheek probe")
        print("Changed vertices", np.count_nonzero(distance), "max distance", distance.max())
        for key in keys:
            key.data.foreach_get("co", a.ravel())
            key.data.foreach_set("co", (a+delta).ravel())
        mesh.vertices.foreach_set("co", edit.ravel())
        mesh.update()
    digests = {}
    for key in keys:
        key.data.foreach_get("co", a.ravel())
        digests[key.name] = hashlib.sha256(a).hexdigest()
    proof = work/"keys.json"
    if mode == "edit":
        proof.write_text(json.dumps(digests), encoding="utf-8")
        bpy.ops.wm.save_as_mainfile(filepath=str(work/"cheek-probe.blend"), compress=True, copy=True)
    elif mode != "verify" or digests != json.loads(proof.read_bytes()):
        raise ValueError("Shape key round-trip failed")


if __name__ == "__main__":
    inside()
