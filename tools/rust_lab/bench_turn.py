"""Windows benchmark. Feed a trusted tunic.blend from a separate Harness build."""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import harness as h
import harness_worker
import portrait_part as part


def compare(reference, parts):
    """Align via the first ring, measure all 16 instances and the original side quads."""
    verts, faces = reference["vertices"], reference["faces"]
    if len(verts) != 4096 or len(faces) != 3600:
        raise ValueError("Unexpected tunic revision")

    def unit(v):
        return [x/math.hypot(*v) for x in v]

    errors = []
    for index in range(16):
        coords, polys = parts[index >= 10]
        rows = verts[index*256:(index+1)*256]
        center = [statistics.mean(axis) for axis in zip(*rows[:32])]
        u, v = [unit([a-b for a, b in zip(rows[j], center)]) for j in (0, 8)]
        w = unit([u[i-2]*v[i-1]-v[i-2]*u[i-1] for i in range(3)])
        for point, (x, y, z) in zip(rows, coords[1:-1], strict=True):
            world = [c+(x*a+y*b+(z-coords[0][2])*n)/1000 for c, a, b, n in zip(center,u,v,w)]
            errors.append(math.dist(point,world)*1e6)
        quads = [[i-1+256*index for i in face] for face in polys if len(face)==4]
        if quads != faces[225*index:225*index+224]:
            raise ValueError("Side topology or winding changed")
    print("Side quads 3584 matched. Aligned ring vertices:", len(errors),
          "max um", max(errors), "RMS um", math.sqrt(statistics.mean(x*x for x in errors)))
    if max(errors) > 0.5:
        raise ValueError("More than 0.5 micrometre deviation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("--runs", type=int, default=7)
    args = parser.parse_args()
    library = args.library.resolve(strict=True)
    if not library.is_relative_to(h.OUT / "runs") or library.name != "tunic.blend" or args.runs < 1:
        raise ValueError("Use a trusted tunic.blend under Harness runs and a positive run count")
    engine = h.OUT / "bin/sculta.exe"
    if h.sha(engine) != part.BINARY_SHA:
        raise ValueError("Unexpected Sculta")
    folder = h.ROOT / "art/build/scratch" / ("turn-" + uuid.uuid4().hex)
    folder.mkdir()
    print(folder, flush=True)
    base = [h.blender_path(), "-b", "--factory-startup", "--disable-autoexec", "-t", "4",
            "--python-exit-code", "1", "--python"]
    with h.slot():
        h.run_blender([*base, HERE/"button_reference.py", "--", library, folder/"reference.json"],
                      folder/"reference.log")
    results = {"Sculta": [], "Blender": []}
    parts = []
    for radius in ("5.35", "5.05"):
        source = HERE / f"button-{radius}.json"
        profile = h.read(source)
        script = folder / f"{radius}.sculta"
        script.write_text(part.recipe(profile,32), encoding="ascii")
        for i in range(args.runs+1 if not parts else 1):
            for name in (list(results) if i%2 else reversed(results)):
                obj = folder / f"{name}-{radius}-{i}.obj"
                log = obj.with_suffix(".log")
                if name == "Blender":
                    cmd = [*base, HERE/"turn_blender.py", "--", source, obj]
                    with h.slot():
                        start = time.perf_counter()
                        peak = h.run_blender(cmd, log)
                else:
                    cmd = [engine, "eval", "--strict", "--out", obj, script]
                    with harness_worker.job(None,512 << 20) as handle:
                        start = time.perf_counter()
                        peak = harness_worker.run(handle, cmd, log, folder, 20, label="Sculta")
                geom = part.verify(obj,profile,32)
                elapsed = (time.perf_counter()-start)*1000
                if name == "Sculta":
                    rust = geom
                if i:
                    results[name].append((round(elapsed,2),peak))
        parts.append(rust)
    compare(h.read(folder/"reference.json"),parts)
    h.write(folder/"metrics.json",results)
    for name, rows in results.items():
        print(name, "median ms, peak MiB", *map(statistics.median,zip(*rows)), rows)


if __name__ == "__main__":
    main()
