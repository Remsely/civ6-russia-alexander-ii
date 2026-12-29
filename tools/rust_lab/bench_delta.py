"""Run from the repo root. Windows-only peak working set and subprocess timing."""
import argparse
from contextlib import redirect_stdout
import io
import ctypes
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = ROOT / "art/build/scratch"
LAB = SCRATCH / "rust-lab"
SOURCE = SCRATCH / "scan-proof-1228"
REPORT = ROOT / "art/build/harness/runs/41102a07e0ec4260a74d9145fa4e6710/blink/report.json"


def numpy_worker(mode, files):
    import numpy as np
    # Reload both files per pair, as Rust does. The reference tests np.linalg.norm.
    for target in files[1:]:
        a, b = [np.load(p, allow_pickle=False) for p in (files[0], target)]
        if mode == "norm":
            d = np.linalg.norm(a - b, axis=1)
        elif mode == "einsum":
            np.subtract(a, b, out=a)
            d = np.einsum("ij,ij->i", a, a)
            np.sqrt(d, out=d)
        else:
            raise ValueError(mode)
        print(len(d), np.count_nonzero(d), d.argmax(), float(d.max()), float(d.mean()))


def measure(cmd):
    # PROCESS_MEMORY_COUNTERS_EX starts with two DWORDs followed by PeakWorkingSetSize.
    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                    ("peak", ctypes.c_size_t), ("rest", ctypes.c_size_t * 9)]
    start = time.perf_counter()
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            stdout, stderr = proc.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise
        elapsed = (time.perf_counter() - start) * 1000
        if proc.returncode:
            raise RuntimeError(stderr[-1000:])
        c = Counters()
        c.size = ctypes.sizeof(c)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(int(proc._handle)), ctypes.byref(c), c.size):
            raise ctypes.WinError()
        return elapsed, c.peak / 2**20, [list(map(float, s.split())) for s in stdout.splitlines()]


def check(rows, expected, tolerance):
    if len(rows) != len(expected):
        raise ValueError("wrong number of result rows")
    for row, ref in zip(rows, expected):
        if (len(row) != 5 or row[:3] != ref[:3]
                or not all(math.isclose(x, y, rel_tol=tolerance) for x, y in zip(row[3:], ref[3:]))):
            raise ValueError(f"{row} != {ref}")


def fixtures(exe):
    import numpy as np
    with tempfile.TemporaryDirectory(dir=LAB) as tmp:
        a, b = Path(tmp) / "a.npy", Path(tmp) / "b.npy"
        base = np.zeros((32769, 3), dtype="<f4")
        np.save(a, base)
        shifted = base.copy()
        shifted[16384] = shifted[-1] = (3, 4, 0)
        np.save(b, shifted)
        check(measure([exe, a, a, b])[2],
              [[32769, 0, 0, 0, 0], [32769, 2, 16384, 5, 10 / 32769]], 1e-14)
        check(measure([exe, "--pairs", a, b, b, b])[2],
              [[32769, 2, 16384, 5, 10 / 32769], [32769, 0, 0, 0, 0]], 1e-14)
        for args in ([], [a], [a, b, a]):
            proc = subprocess.run([exe, "--pairs", *args], capture_output=True, timeout=5)
            if proc.returncode == 0 or proc.stdout:
                raise ValueError("invalid pair count processed")
        invalid = [base[:-1], base[:, :2], base.astype(float), np.asfortranarray(base),
                   np.full_like(base, np.nan), np.full_like(base, np.inf)]
        for bad in [*invalid, b"wrong", a.read_bytes()[:-1], a.read_bytes() + b"x"]:
            if isinstance(bad, bytes):
                b.write_bytes(bad)
            else:
                np.save(b, bad)
            if not subprocess.run([exe, a, b], capture_output=True, timeout=5).returncode:
                raise ValueError("invalid input accepted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=LAB / "mesh_delta.exe")
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--runs", type=int, default=9)
    parser.add_argument("--fixtures-only", action="store_true")
    args = parser.parse_args()
    LAB.mkdir(parents=True, exist_ok=True)
    fixtures(args.exe)
    print("A/A, shifts crossing block boundaries, first maximum, --pairs and 12 invalid cases OK")
    if args.fixtures_only:
        return
    import numpy as np
    states = json.loads(args.report.read_bytes())["states"]
    arrays = [args.source / f"body{i}.npy" for i in range(len(states))]
    if len(arrays) != 8 or args.runs < 3:
        raise ValueError("expected 8 pose arrays and at least 3 runs")
    expected = []
    anchor = np.load(arrays[0], allow_pickle=False).astype(float)
    for path, state in zip(arrays, states):
        data = np.load(path, allow_pickle=False)
        if hashlib.sha256(data.tobytes()).hexdigest() != state["body_coordinates_sha256"]:
            raise ValueError(f"{path} does not match the recorded Blender capture")
        d = np.linalg.norm(anchor - data, axis=1)
        expected.append([len(d), int(np.count_nonzero(d)), int(d.argmax()), float(d.max()), float(d.mean())])
    print("Reference rows (vertices changed argmax max mean)", expected)
    # One process per pair vs one process for independent pairs, in alternating order.
    pairs = list(zip(arrays, arrays[1:] + arrays[:1]))
    targets = []
    for a, b in pairs:
        d = np.linalg.norm(np.load(a).astype(float) - np.load(b).astype(float), axis=1)
        targets.append([len(d), int(np.count_nonzero(d)), int(d.argmax()), float(d.max()), float(d.mean())])
    timings = {"single": [], "batch": []}
    for i in range(args.runs + 1):
        for mode in (("single", "batch") if i % 2 else ("batch", "single")):
            start = time.perf_counter()
            if mode == "batch":
                _, peak, rows = measure([args.exe, "--pairs", *(p for pair in pairs for p in pair)])
            else:
                outputs = [measure([args.exe, *pair]) for pair in pairs]
                rows = [r for _, _, result in outputs for r in result]
                peak = max(m for _, m, _ in outputs)
            ms = (time.perf_counter() - start) * 1000
            check(rows, targets, 1e-12)
            if i:
                timings[mode].append((ms, peak))
    for mode, samples in timings.items():
        durations, peaks = zip(*samples)
        print(f"8 independent pairs Rust {mode}: {statistics.median(durations):.2f} ms "
              f"[{min(durations):.2f}, {max(durations):.2f}] peak WS median {statistics.median(peaks):.2f} MiB")
    commands = {mode: [sys.executable, "-I", "-B", __file__, "--worker", mode]
                for mode in ("norm", "einsum")}
    commands["rust"] = [args.exe]
    print(sys.version.split()[0], "NumPy", np.__version__)
    for batches in (1, 8):
        files = [arrays[0], *(arrays * batches)]
        samples = {mode: [] for mode in commands}
        warm = {"norm": [], "einsum": []}
        modes = list(commands)
        for i in range(args.runs + 1):
            modes = modes[1:] + modes[:1]
            for mode in modes:
                if mode in warm:
                    with redirect_stdout(io.StringIO()) as stream:
                        start = time.perf_counter()
                        numpy_worker(mode, files)
                        duration = (time.perf_counter() - start) * 1000
                    check([list(map(float, s.split())) for s in stream.getvalue().splitlines()],
                          expected * batches, 2e-6)
                    if i:
                        warm[mode].append(duration)
                elapsed, peak, rows = measure([*commands[mode], *files])
                check(rows, expected * batches, 1e-12 if mode == "rust" else 2e-6)
                if i:  # discard one warm-up per mode
                    samples[mode].append((elapsed, peak))
        for mode, durations in warm.items():
            print(f"{batches * 8} pairs resident Python {mode}: {statistics.median(durations):.2f} ms")
        for mode, pairs in samples.items():
            ms, mib = zip(*pairs)
            print(f"{batches * 8} pairs {mode}: median {statistics.median(ms):.2f} ms "
                  f"[{min(ms):.2f}, {max(ms):.2f}] peak WS median {statistics.median(mib):.2f} MiB "
                  f"max {max(mib):.2f} MiB")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        numpy_worker(sys.argv[2], sys.argv[3:])
    else:
        main()
