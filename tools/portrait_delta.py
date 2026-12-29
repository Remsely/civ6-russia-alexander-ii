"""Compare evaluated WORK body coordinates at the same blink poses in two saved scenes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import uuid

POSES = ((0, 0), (.5, 0), (1, 0), (0, .5), (0, 1), (.5, .5), (1, 1), (0, 0))
RUST_SHA = "13fa47849c26f6212aa2092b80c3482666c57d848d9e92a92ef3f452d38af425"
SOURCE_SHA = "9ebd3ac8b5214d4c1f5047ac85424514a9f869170f04e0077bba9dc0d3af0cdc"


def capture(folder, library=None):
    import bpy
    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "art/3d/rebuild_1860s"))
    from review_foundation import use_render_surface
    from face_sculpt import positions
    name = "Alexander II | Body"
    if library is None:
        scene = bpy.data.scenes["WORK"]
        bpy.context.window.scene = scene
        body = scene.objects[name]
    else:
        # Only for replay against a full WORK capture of the exact same inputs.
        with bpy.data.libraries.load(str(library), link=False) as (_, requested):
            requested.objects = [name]
        scene = bpy.context.scene
        body = requested.objects[0]
        scene.collection.objects.link(body)
        for mod in body.modifiers:
            ref = getattr(mod, "object", None)
            if ref is not None and ref.name not in scene.objects:
                scene.collection.objects.link(ref)
    use_render_surface(scene)
    scene.frame_set(1)
    shapes = body.data.shape_keys
    if shapes.animation_data:
        shapes.animation_data.action = None
    graph = bpy.context.evaluated_depsgraph_get()
    rows = []
    for i, (left, right) in enumerate(POSES):
        for side, weight in (("L", left), ("R", right)):
            shapes.key_blocks["Blink." + side].value = weight
        graph.update()
        mesh = body.evaluated_get(graph).data
        points = positions(mesh)
        edges = np.empty(2 * len(mesh.edges), dtype=np.int32)
        mesh.edges.foreach_get("vertices", edges)
        if not np.isfinite(points).all():
            raise ValueError("Nonfinite body coordinates")
        np.save(folder / f"{i}.npy", points)
        rows.append(dict(topology=hashlib.sha256(edges).hexdigest(),
                         coordinates=hashlib.sha256(points).hexdigest()))
    if rows[-1] != rows[0]:
        raise ValueError("Neutral did not return to its starting surface")
    (folder / "geometry.json").write_text(json.dumps(rows), encoding="utf-8")


def export(h, model, exe, fresh):
    def fingerprint():
        return [str(model), h.sha(model), h.sha(exe), h.sha(Path(__file__)),
                {p.name: h.sha(p) for p in sorted(h.SRC.glob("*.py"))}]

    before = fingerprint()
    key = hashlib.sha256(json.dumps(before).encode()).hexdigest()
    index = h.OUT / ("body-" + key + ".json")
    with h.exclusive("body-" + key):
        expected = None
        try:
            entry = h.read(index)
            cached = h.OUT / "runs" / uuid.UUID(entry["run"]).hex / "body"
            if hashes(h, cached) == entry["files"]:
                if not fresh:
                    return cached
                expected = entry["files"]
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            pass
        for reduced in ([True, False] if expected else [False]):
            folder = h.OUT / "runs" / uuid.uuid4().hex / "body"
            folder.mkdir(parents=True)
            cmd = [exe, "-b", "--factory-startup", "--disable-autoexec",
                   *([] if reduced else [model]), "-t", "4", "--python-exit-code", "1",
                   "--python", Path(__file__).resolve(), "--", folder, *([model] if reduced else [])]
            with h.slot():
                mode = "isolated body" if reduced else "full WORK"
                print(f"Reading {model.name} ({mode}): {folder}", flush=True)
                try:
                    peak = h.run_blender(cmd, folder / "blender.log")
                except ValueError:
                    if not reduced:
                        raise
                    print("Isolated capture failed. Retrying full WORK.")
                    continue
            print(f"{mode} peak {peak} MiB", flush=True)
            if not reduced or hashes(h, folder) == expected:
                break
            print("Isolated capture differs. Retrying full WORK.")
        if fingerprint() != before:
            raise ValueError("Inputs changed during body export")
        h.write(index, {"run": folder.parent.name, "files": hashes(h, folder)})
        return folder


def hashes(h, folder):
    return [h.sha(folder / f"{i}.npy") for i in range(len(POSES))] + [h.sha(folder / "geometry.json")]


def compare(binary, paths):
    files = [folder / f"{i}.npy" for i in range(len(POSES)) for folder in paths]
    result = subprocess.run([binary, "--pairs", *files], timeout=30, capture_output=True, text=True)
    lines = result.stdout.splitlines()
    if result.returncode or len(lines) != len(POSES):
        raise ValueError(f"Mesh comparison failed: {result.stderr[:250]}")
    for line in lines:
        count, changed, vertex, peak, mean = line.split()
        yield int(count), int(changed), int(vertex), float(peak), float(mean)


def run(h, args):
    model = args.model.resolve(strict=True)
    if not model.is_relative_to(h.ROOT) or model.suffix.lower() != ".blend":
        raise ValueError("Choose a trusted portrait .blend in this checkout.")
    binary = h.OUT / "bin/mesh_delta.exe"
    source = h.ROOT / "tools/rust_lab/mesh_delta.rs"
    if not binary.is_file() or h.sha(binary) != RUST_SHA or h.sha(source) != SOURCE_SHA:
        raise ValueError("Verified local Rust build unavailable. See docs/harness-rust-lab.md.")
    exe = h.blender_path()
    from concurrent.futures import ThreadPoolExecutor
    models = list(dict.fromkeys((h.MODEL, model)))
    with ThreadPoolExecutor(args.jobs) as pool:
        folders = dict(zip(models, pool.map(lambda p: export(h, p, exe, args.fresh), models)))
    paths = [folders[h.MODEL], folders[model]]
    rows = [h.read(folder / "geometry.json") for folder in paths]
    if any(len(r) != len(POSES) for r in rows):
        raise ValueError("Incomplete pose series")
    if len({r["topology"] for series in rows for r in series}) != 1:
        raise ValueError("Body edge ordering differs. Cannot match indices.")
    print("WORK | body only | local coordinates | pose L/R, changed, max distance, vertex")
    for pose, (count, changed, vertex, peak, mean) in zip(POSES, compare(binary, paths), strict=True):
        print(f"{pose} {changed}/{count} max {peak:.8g} vertex {vertex} mean {mean:.5g}")


if __name__ == "__main__":
    capture(*map(Path, sys.argv[sys.argv.index("--")+1:]))
