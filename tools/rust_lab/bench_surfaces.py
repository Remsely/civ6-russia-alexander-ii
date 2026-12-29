"""Compare WORK meshes and swept curves on private copies, one Blender at a time."""
from pathlib import Path
import shutil
import sys
import time
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import harness as h


def capture(source, work, reports=None):
    work.mkdir(parents=True)
    reports = reports or work
    reports.mkdir(parents=True, exist_ok=True)
    print(reports, flush=True)
    digest = h.sha(source)
    model = work/"copy.blend"
    shutil.copyfile(source, model)
    if digest != h.sha(model):
        raise ValueError("Incomplete source copy")
    with h.slot():
        start = time.perf_counter()
        peak = h.run_blender([h.blender_path(), "-b", "--factory-startup", "--disable-autoexec",
                              "-t", "4", "--python-exit-code", "1",
                              "--python", HERE/"portrait_surfaces.py", "--", work], reports/"surfaces.log")
        print(round(time.perf_counter()-start, 2), "s", peak, "MiB", flush=True)
    if digest != h.sha(model) or digest != h.sha(source):
        raise ValueError("Source or copy changed")
    data = h.read(work/"surfaces.json")
    if reports != work:
        h.write(reports/"surfaces.json", data)
    return data


def changes(a, b):
    frames = {"1", "11", "69", "109", "144"}
    if set(a) != frames or set(b) != frames or not a["1"]:
        raise ValueError("Incomplete surface capture")
    for frame in sorted(frames, key=int):
        if set(a[frame]) != set(a["1"]) or set(a[frame]) != set(b[frame]):
            raise ValueError(f"Object list changed at frame {frame}")
        for name, row in a[frame].items():
            other = b[frame][name]
            for field in sorted(row.keys() | other.keys()):
                if row.get(field) != other.get(field):
                    yield [int(frame), name, field]


def run(model, detail=False):
    other = model.resolve(strict=True)
    if not other.is_relative_to(h.ROOT) or other.suffix.lower() != ".blend":
        raise ValueError("Require a trusted portrait in this checkout")
    work = h.ROOT/"art/build/scratch"/("surfaces-"+uuid.uuid4().hex)
    work.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        compare(other, detail, work, Path(tmp))


def compare(other, detail, work, tmp):
    before = h.sha(h.MODEL), h.sha(other)
    baseline = capture(h.MODEL, tmp/"active", work/"active")
    candidate = capture(other, tmp/"candidate", work/"candidate")
    if before != (h.sha(h.MODEL), h.sha(other)):
        raise ValueError("Inputs changed during comparison")
    diff = list(changes(baseline, candidate))
    h.write(work/"differences.json", diff)
    if diff and detail:
        h.write(tmp/"differences.json", diff)
        with h.slot():
            peak = h.run_blender([h.blender_path(), "-b", "--factory-startup", "--disable-autoexec",
                                  "-t", "4", "--python-exit-code", "1",
                                  "--python", HERE/"surface_drift.py", "--", tmp], work/"drift.log")
        shutil.copyfile(tmp/"drift.json", work/"drift.json")
        print("Mismatch diagnostics:", work/"drift.json", "peak", peak, "MiB")
        measurements = h.read(work/"drift.json")
        for key in ("co", "uv/", "normals"):
            values = [(v, name, frame, field) for frame, rows in measurements.items()
                      for name, row in rows.items() for field,v in row.items()
                      if field == key or key == "uv/" and field.startswith(key)]
            if values:
                peak_value, name, frame, field = max(values)
                print(f"Max {field} distance on matched data: {peak_value:.8g} | {name} | frame {frame}")
    if diff:
        raise ValueError(f"{len(diff)} differences. First results {diff[:5]}")
    print(len(baseline["1"]), "objects matched on five frames. Shaders and other frames untested.")
