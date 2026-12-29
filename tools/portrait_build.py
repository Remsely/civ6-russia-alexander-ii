"""Incremental, isolated replay of the documented 1860s Blender recipe."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import hashlib
import json
import re
from pathlib import Path
import time
import uuid

import portrait_graph as graph

OPTIONS = {"portrait_skin": "--out", "portrait_blink": "--out", "whiskers_groom": "--library"}
LIBRARIES = {"--scalp": "scalp-waves.blend", "--whiskers": "whiskers-groom.blend",
             "--lower": "lower-dress.blend", "--tunic": "tunic.blend"}
FOUNDATION = "alexander_foundation.blend"


def snapshot(h, exe):
    refs = h.ROOT / "art/source/alexander-ii-1860s/modeling"
    shared = [Path(__file__), Path(graph.__file__), exe, h.SRC / FOUNDATION,
              *h.SRC.glob("*.json"), *(p for p in refs.rglob("*") if p.is_file())]
    return ({str(p): h.sha(p) for p in shared},
            {p.stem: h.sha(p) for p in h.SRC.glob("*.py")})


def dynamic_inputs(src):
    # Unknown loaders bypass the affected stage cache.
    uncertain = rb"\b(?:__import__|importlib|runpy|exec|eval|glob|rglob)\b"
    return {p.stem for p in src.glob("*.py") if re.search(uncertain, p.read_bytes())}


def signature(stage, dependencies, snapshot, inputs, uncertain):
    shared, modules = snapshot
    seen = set()
    todo = [stage]
    while todo:
        key = todo.pop()
        if key in seen:
            continue
        seen.add(key)
        todo.extend(dependencies[key] & modules.keys())
    if seen & uncertain:
        return None
    data = [stage, shared, {k: modules[k] for k in seen}, inputs]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def run(h, args):
    start = time.monotonic()
    exe = h.blender_path()
    with nullcontext() if args.plan else h.exclusive("build"):
        before = snapshot(h, exe)
        deps = graph.dependencies(h.SRC)
        uncertain = dynamic_inputs(h.SRC)
        cache = h.OUT / "build"
        run_dir = h.OUT / "runs" / uuid.uuid4().hex / "build"
        layer = h.SRC / "portrait_finish.npz"
        finish_hash = None if args.procedural else h.sha(layer)
        paths = {FOUNDATION: h.SRC / FOUNDATION}
        hashes = {FOUNDATION: before[0][str(paths[FOUNDATION])]}
        pending = dict(graph.STAGES)
        final = "alexander_portrait.blend"
        if args.procedural:
            final = pending.pop("portrait_finish")[0]
        built = 0

        def execute(stage):
            source, name = pending[stage]
            libs = LIBRARIES if stage == "assemble_portrait" else {}
            inputs = {k: hashes[k] for k in (source, *libs.values())}
            if stage == "portrait_finish":
                inputs[layer.name] = finish_hash
            key = signature(stage, deps, before, inputs, uncertain)
            index = cache / (key + ".json") if key else None
            if not index:
                print(f"{stage} has dynamic dependencies, bypassing cache")
            if index and not args.fresh and all(inputs.values()):
                try:
                    record = h.read(index)
                    existing = h.OUT / "runs" / uuid.UUID(record["run"]).hex / "build" / name
                    if h.sha(existing) == record["sha256"]:
                        print(f"{stage} cached")
                        return existing, record["sha256"], None
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    pass
            output = run_dir / name
            if args.plan:
                print(f"{stage} pending")
                return output, None, None
            run_dir.mkdir(parents=True, exist_ok=True)
            log = run_dir / (stage + ".log")
            cmd = [str(exe), "-b", "--factory-startup", "--disable-autoexec", str(paths[source]),
                   "-t", "4", "--python-exit-code", "1", "--python", str(h.SRC / (stage + ".py")),
                   "--", OPTIONS.get(stage, "--output"), str(output)]
            for option, lib in libs.items():
                cmd.extend((option, str(paths[lib])))
            with h.slot():
                begin = time.monotonic()
                print(f"{stage} running: {log}", flush=True)
                peak = h.run_blender(cmd, log)
            if output.stat().st_size == 0:
                raise ValueError(f"Empty Blender output: {log}")
            print(f"{stage} built ({time.monotonic()-begin:.2f}s, peak {peak} MiB)")
            return output, h.sha(output), index

        # Each wave reads only finished outputs. No worker waits for another worker.
        with ThreadPoolExecutor(args.jobs) as pool:
            while pending:
                ready = [k for k, (src, _) in pending.items() if src in paths and
                         (k != "assemble_portrait" or all(n in paths for n in LIBRARIES.values()))]
                if not ready:
                    raise ValueError("Missing or cyclic build input")
                count = 1 if args.plan else min(args.jobs, 2 if (h.free_gib() or 0) >= 28 else 1)
                # Queue the two long groom stages together ahead of the short blink step.
                ready.sort(key=lambda k: k not in ("scalp_waves", "whiskers_groom"))
                publish = []
                built_before = built
                for i in range(0, len(ready), count):
                    batch = ready[i:i+count]
                    for stage, result in zip(batch, list(pool.map(execute, batch))):
                        _, name = pending.pop(stage)
                        paths[name], hashes[name], index = result
                        if paths[name].parent == run_dir and not args.plan:
                            built += 1
                            if index:
                                publish.append((index, name))
                # Completed waves remain reusable if a later stage fails.
                if built > built_before:
                    if (snapshot(h, exe) != before or (finish_hash and h.sha(layer) != finish_hash)
                            or any(h.sha(p) != hashes[n] for n, p in paths.items())):
                        raise ValueError("Inputs or outputs changed during build. Retry.")
                    cache.mkdir(parents=True, exist_ok=True)
                    for index, name in publish:
                        h.write(index, {"run": run_dir.parent.name, "sha256": hashes[name]})
        if finish_hash and h.sha(layer) != finish_hash:
            raise ValueError("Portrait finish changed during build")
        if args.plan:
            if hashes[final]:
                print(f"Separate copy: {paths[final]}")
            return
        print(f"{built} stages built in {time.monotonic()-start:.2f}s. Separate copy: "
              f"{paths[final]}")
