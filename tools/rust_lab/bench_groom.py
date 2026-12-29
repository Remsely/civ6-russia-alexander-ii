"""Reproduce the curve evaluation comparison on a private copy of the active portrait."""
import math
from pathlib import Path
import shutil
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import harness as h


def compare(controls, normal, lines, steps, other_steps):
    frames = {str(i) for i in range(1, 145)}
    if not controls or set(normal) != frames or set(lines) != frames:
        raise ValueError("Incomplete frames")
    if set(steps) != set(controls) or steps != other_steps:
        raise ValueError("Different or incomplete step reports")
    for frame, rows in normal.items():
        if set(rows) != set(controls) or set(lines[frame]) != set(controls):
            raise ValueError(f"Incomplete layers at {frame}")
        for name, (count, digest) in rows.items():
            if (count != controls[name]["points"] or len(bytes.fromhex(digest)) != 32
                    or lines[frame][name] != [count, digest]):
                raise ValueError(f"Different or invalid geometry at {frame} on {name}")
    if normal["1"] != normal["144"]:
        raise ValueError("Loop endpoints differ")
    largest = {}
    for name, samples in steps.items():
        if ([s[0] for s in samples] != list(range(2, 145))
                or any(not math.isfinite(s[1]) or s[1] < 0 for s in samples)):
            raise ValueError(f"Invalid steps on {name}")
        largest[name] = max(samples, key=lambda s: s[1])
        if "Strand lag" in controls[name]["keys"] and largest[name][1] == 0:
            raise ValueError(f"Frozen strand lag on {name}")
    return largest


def main():
    work = h.ROOT/"art/build/scratch"/("groom-"+uuid.uuid4().hex)
    work.mkdir(parents=True)
    (work/".keep").touch()
    print(work, flush=True)
    model = work/"copy.blend"
    source = h.sha(h.MODEL)
    shutil.copyfile(h.MODEL, model)
    if source != h.sha(model):
        raise ValueError("Source changed during copy")
    exe = h.blender_path()
    result = {"source": source, "blender": h.sha(exe)}

    def run(label, script, *args):
        with h.slot():
            start = time.perf_counter()
            peak = h.run_blender([exe, "-b", "--factory-startup", "--disable-autoexec",
                                  "-t", "4", "--python-exit-code", "1", "--python", script,
                                  "--", *args], work/(label+".log"))
            result[label] = dict(seconds=time.perf_counter()-start, peak_mib=peak)
            print(label, result[label], flush=True)

    run("controls", h.SRC/"portrait_strand_audit.py", model, work/"controls.json")
    run("faults", HERE/"groom_faults.py", work)
    for mode in ("normal", "lines"):
        run(mode, HERE/"groom_frames.py", work, mode)
    result["largest_local_steps"] = compare(*(h.read(work/(file+".json")) for file in
        ("controls", "normal-144", "lines-144", "normal-steps", "lines-steps")))
    if source != h.sha(model) or source != h.sha(h.MODEL):
        raise ValueError("Source or copy changed")
    h.write(work/"metrics.json", result)
    print("Matching curve controls on 144 frames. Surface visibility requires check.")


if __name__ == "__main__":
    main()
