"""Local checks for the 1860s portrait. Python 3.11+, no third-party imports."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
import ctypes
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
if sys.platform == "win32":
    import harness_worker

JOB = ContextVar("portrait_job")
JOB_PREFIX = r"Local\RemselyAlexanderPortraitWorker"
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "art/3d/rebuild_1860s"
MODEL = SRC / "alexander_portrait.blend"
PREVIEW = ROOT / "art/build/rebuild-1860s/brow-character/motion/published"
OUT = ROOT / "art/build/harness"
CHECKS = {"motion": "portrait_motion_review", "blink": "portrait_blink_review"}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def blender_path():
    installed = Path(r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe")
    name = os.environ.get("BLENDER_BIN") or (installed if installed.is_file() else shutil.which("blender"))
    if not name or not Path(name).is_file():
        raise ValueError("Blender not found. Set BLENDER_BIN to the Blender 4.5 executable.")
    return Path(name).resolve()


def clip_info(source):
    data = read(PREVIEW / "clip.json")
    video = PREVIEW / "portrait-12fps.mp4"
    if data["source_sha256"] != source or data["mp4_sha256"] != sha(video):
        raise ValueError("Stale preview: scene or MP4 hash mismatch. Do not use its frame map.")
    frames = data["frames"]
    if (data["scene"] != "PORTRAIT" or data["mp4"] != video.name or data["fps"] != 12
            or data["duration_seconds"] != 6 or len(frames) != 72
            or any(type(f) is not int or not 1 <= f <= 144 for f in frames)
            or frames != sorted(set(frames))):
        raise ValueError("Invalid PORTRAIT preview map")
    return video, frames


def frame_at(frames, seconds):
    try:
        seconds = Decimal(seconds.replace(",", ".") if isinstance(seconds, str) else seconds)
    except InvalidOperation as exc:
        raise ValueError("Expected preview seconds, e.g. frame 3.25") from exc
    if not seconds.is_finite() or not 0 <= seconds < 6:
        raise ValueError("Use preview seconds in [0, 6).")
    with localcontext() as ctx:
        ctx.prec = max(28, len(seconds.as_tuple().digits) + 2)
        return frames[int(seconds * 12)]


def impact(module):
    import portrait_graph
    portrait_graph.impact(SRC, module)


def workers(available, requested):
    # Allow for ~5 GiB observed during pose sampling plus headroom per process.
    if available is None:
        return 1
    slots = int((available - 12) // 8)
    if slots < 1:
        raise ValueError("Less than 20 GiB available. Close heavy jobs and retry.")
    return min(requested, slots)


def free_gib():
    if sys.platform == "win32":
        stats = (ctypes.c_ulonglong * 8)()
        stats[0] = ctypes.sizeof(stats)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stats)):
            return stats[2] / 2**30
    return None


def run_blender(cmd, log):
    if sys.platform == "win32":
        profile = os.environ.get("HARNESS_VRAM") == "1"
        if profile:
            import portrait_vram
            cmd = portrait_vram.instrument(cmd)
        try:
            peak = harness_worker.run(JOB.get(), cmd, log, ROOT)
            if profile:
                with log.open("rb") as stream:
                    reports = [line.decode("utf-8", "replace").strip()
                               for line in stream if line.startswith(b"DXGI ")]
                print("\n".join(reports) or "DXGI unavailable: no completed samples", flush=True)
            return peak
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"Blender timed out. See {log}") from exc
    with log.open("wb") as stream, subprocess.Popen(
            cmd, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT) as proc:
        try:
            code = proc.wait(timeout=900)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            raise ValueError(f"Blender timed out. See {log}") from exc
        if code:
            raise ValueError(f"Blender failed ({code}). See {log}")
    return None


@contextmanager
def exclusive(name="checks"):
    """OS releases the lock even after a crash. Scope locks to independent types of work."""
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / (name + ".lock")).open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError(f"{name} already running. Wait and retry.") from exc
        yield


@contextmanager
def slot(timeout=900):
    """Bound Blender concurrency across agents, queuing when another job owns a slot."""
    deadline = time.monotonic() + timeout
    announced = False
    with ExitStack() as stack:
        while True:
            for i in range(workers(free_gib(), 2)):
                try:
                    if sys.platform == "win32":
                        handle = stack.enter_context(harness_worker.job(JOB_PREFIX + str(i)))
                        stack.callback(JOB.reset, JOB.set(handle))
                    else:
                        stack.enter_context(exclusive(f"worker-{i}"))
                except ValueError:
                    continue
                yield
                return
            if time.monotonic() >= deadline:
                raise ValueError("Blender workers busy. Wait and retry.")
            if not announced:
                print("Waiting for a free Blender worker...", flush=True)
                announced = True
            time.sleep(.25)


def fingerprint(exe, model):
    # Both checks use local helper modules. Conservatively invalidate on any change.
    return {"model": str(model), "scene": sha(model), "blender": str(exe),
            "binary": sha(exe), "harness": sha(Path(__file__)),
            "scripts": {p.name: sha(p) for p in sorted(SRC.glob("*.py"))}}


def validate(name, report, inputs):
    if Path(report["source"]).resolve() != Path(inputs["model"]):
        raise ValueError("Wrong report source")
    if name == "motion":
        cases = {str(n) for n in (1, 11, 35, 52, 69, 109, 127, 144)} | {"Wink.L", "Wink.R"}
        if (report["failures"] != [] or not report.get("groom") or not cases <= report["cases"].keys()
                or any("head_angle_degrees" not in report["cases"][k] for k in cases)):
            raise ValueError("Motion failed or incomplete")
    else:
        poses = [(0,0), (.5,0), (1,0), (0,.5), (0,1), (.5,.5), (1,1), (0,0)]
        sweep = sorted({n/32 for n in range(33)} | {.95,.975,.985,.99,.995,.999})
        states = report["states"]
        if (report["errors"] != [] or report["source_sha256"] != inputs["scene"]
                or report["full_body_bvh"] is not True or len(states) != len(poses)
                or [(v["left"],v["right"]) for v in states] != poses
                or [v["both"] for v in report["orbital_sweep"]] != sweep
                or any(v["self_intersections"] != 0 for v in states + report["orbital_sweep"])
                or report["sample_step_H"] != .0002 or report["fine_sample_step_H"] != .00013
                or states[0] != states[-1]):
            raise ValueError("Blink failed or incomplete")
        for state in states:
            views = state["oblique_apertures"]
            if (set(views) != {"front","left","right","below"}
                    or any(set(row) != {"L","R"} for row in views.values())
                    or views["front"] != state["visible_globe_samples"]
                    or len(state["body_coordinates_sha256"]) != 64):
                raise ValueError("Incomplete blink views")
        for side, sign in (("L",1),("R",-1)):
            angles = {"0,0", f"{35*sign},0", "-20,-18", f"{25*sign},-26", f"{65*sign},0"}
            if report["closed_fine_apertures"][side] != dict.fromkeys(angles, 0):
                raise ValueError("Incomplete or open eyelid in fine sweep")


def cached(folder, name, inputs):
    try:
        index = read(folder / "result.json")
        report = folder / "report.json"
        if index["inputs"] != inputs or index["sha256"] != sha(report):
            return False
        validate(name, read(report), inputs)
        return True
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def groom(args):
    """Compare authored controls. Full motion and occlusion still require check."""
    exe = blender_path()
    paths = [MODEL]
    if args.model:
        other = args.model.resolve(strict=True)
        if not other.is_relative_to(ROOT) or other.suffix.lower() != ".blend":
            raise ValueError("Choose a trusted portrait .blend in this checkout")
        paths.append(other)
    results = []
    for model in paths:
        inputs = fingerprint(exe, model)
        key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        folder = OUT / key / "motion"
        if not args.fresh and cached(folder, "motion", inputs):
            report = folder/"report.json"
            rows = read(report)["groom"]
            print("Verified motion report:", report)
        else:
            folder = OUT / "runs" / uuid.uuid4().hex / "groom"
            folder.mkdir(parents=True)
            report = folder/"controls.json"
            cmd = [exe, "-b", "--factory-startup", "--disable-autoexec", "-t", "4",
                   "--python-exit-code", "1", "--python", SRC/"portrait_strand_audit.py",
                   "--", model, report]
            with slot():
                peak = run_blender(cmd, folder/"blender.log")
            if fingerprint(exe, model) != inputs:
                raise ValueError("Input changed while reading groom")
            rows = read(report)
            print(f"Controls ({peak} MiB): {report}")
        print(model.name, len(rows), "curves,", sum(r["strands"] for r in rows.values()),
              "strands,", sum(r["points"] for r in rows.values()), "points,",
              sum(len(r["keys"]) for r in rows.values()), "shape keys")
        results.append(rows)
    if len(results) == 2:
        changes = groom_changes(*results)
        if changes:
            raise ValueError(f"{len(changes)} groom differences: " + "; ".join(changes[:6]))
        print("Groom controls match the active portrait.")
    print("Authored controls only. Use check for evaluated motion and visibility.")


def groom_changes(a, b):
    changes = []
    for name in sorted(a.keys() | b.keys()):
        if name not in a or name not in b:
            changes.append(f"{name} added or removed")
            continue
        left, right = a[name], b[name]
        for field in sorted((left.keys() | right.keys()) - {"keys"}):
            if left.get(field) != right.get(field):
                changes.append(f"{name} / {field}")
        for key in sorted(left["keys"].keys() | right["keys"].keys()):
            if left["keys"].get(key) != right["keys"].get(key):
                changes.append(f"{name} / {key}")
    return changes


def check(args):
    exe = blender_path()
    model = args.model.resolve()
    if model.suffix.lower() != ".blend" or not model.is_relative_to(ROOT):
        raise ValueError("Use a .blend inside this checkout.")
    with ExitStack() as locks:
        inputs = fingerprint(exe, model)
        key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        base = OUT / key
        pending = []
        proofs = {}
        for name in CHECKS if args.test == "all" else [args.test]:
            locks.enter_context(exclusive(f"{name}-{key}"))
            folder = base / name
            if not args.full and cached(folder, name, inputs):
                if not args.fresh:
                    print(f"{name} PASS (cached) {folder / 'report.json'}")
                    continue
                proofs[name] = sha(folder / "report.json")
            pending.append(name)
        if not pending:
            return
        free = free_gib()
        count = workers(free, min(args.jobs, len(pending)))
        print(f"Blender: {count} worker(s), free GiB: {round(free, 1) if free else 'unknown'}",
              flush=True)
        run = OUT / "runs" / uuid.uuid4().hex

        def execute(name):
            dest = base / name
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "result.json").unlink(missing_ok=True)
            work = run / name
            work.mkdir(parents=True)
            report = work / "report.json"
            # A replay may replace a full result only if every report byte matches.
            for replay in ([True, False] if name in proofs else [False]):
                if replay:
                    log = work / "library.log"
                else:
                    log = work / "blender.log"
                cmd = [str(exe), "-b", "--factory-startup", "--disable-autoexec",
                       *([] if replay else [str(model)]), "-t", "4", "--python-exit-code", "1",
                       "--python", str(SRC / (CHECKS[name]+".py")), "--",
                       *(["--library", str(model)] if replay else []),
                       *(["--out"] if name == "blink" else []), str(report)]
                with slot():
                    start = time.monotonic()
                    print(f"{name} running: {log}", flush=True)
                    try:
                        peak = run_blender(cmd, log)
                        validate(name, read(report), inputs)
                        if not replay or sha(report) == proofs[name]:
                            break
                    except (ValueError, KeyError, TypeError, OSError, AttributeError):
                        if not replay:
                            raise
                if report.exists():
                    report.replace(work / "library-report.json")
                print(f"{name}: unverified replay, running full scene", flush=True)
            elapsed = round(time.monotonic()-start, 2)
            return name, report, elapsed, peak

        with ThreadPoolExecutor(count) as pool:
            results = list(pool.map(execute, pending))
        if fingerprint(exe, model) != inputs:
            raise ValueError("Inputs changed during checks. Results discarded. Retry.")
        for name, report, elapsed, peak in results:
            dest = base / name
            shutil.copyfile(report, dest / "report.json")
            write(dest / "result.json", {"inputs": inputs, "sha256": sha(report),
                                         "seconds": elapsed, "peak_mib": peak, "run": str(report.parent)})
            memory = f", peak {peak} MiB" if peak else ""
            print(f"{name} PASS ({elapsed}s{memory}) {report}")


def main(argv=None):
    cli = argparse.ArgumentParser(
        description="1860s portrait | No Blender: status, frame, impact, context, usage, video, scan --show, build --plan.",
        epilog="Blender: check, scan, build, delta, groom, surfaces, assets, probe, eyelids. part writes a prototype. video --sheet writes a filmstrip. See docs/harness.md.")
    cli.add_argument("--vram", action="store_true",
                     help="sample local GPU memory in new Blender processes on Windows, e.g. --vram check --full")
    sub = cli.add_subparsers(dest="action")
    sub.add_parser("status", help="active scene, tools and verified preview (default)")
    sub.add_parser("usage", help="read recorded request counts and tokens").add_argument("trial")
    rust = sub.add_parser("rust", help="check the verified local Windows Rust tools")
    choice = rust.add_mutually_exclusive_group()
    choice.add_argument("--install", type=Path, help="restore only pinned files from a local ZIP")
    choice.add_argument("--pack", action="store_true", help="export a local offline bundle to dist")
    disk = sub.add_parser("disk", help="preview storage and cleanup candidates without deletion")
    disk.add_argument("--duplicates", action="store_true", help="hash files of equal size, at least 1 MiB")
    disk.add_argument("--retired", action="store_true", help="also review the historical selection")
    sub.add_parser("probe", help="test a small Sculta cheek adjustment on a scratch copy and verify it")
    sub.add_parser("eyelids", help="compare source blink keys with preview sampling")
    part = sub.add_parser("part", help="prototype a turned part in Sculta, without Blender (writes scratch files)")
    part.add_argument("profile", type=Path, help="JSON array of [radius, height] pairs in mm")
    part.add_argument("--sides", type=int, default=32, help="3 to 128")
    part.add_argument("--preview", action="store_true", help="also render a PNG")
    g = sub.add_parser("groom", help="audit hair, brow and whisker controls, optionally compare with a copy")
    g.add_argument("model", nargs="?", type=Path, help="trusted .blend to compare to active portrait")
    g.add_argument("--fresh", action="store_true", help="read controls again in Blender")
    assets = sub.add_parser("assets", help="compare portrait inventory, nodes, texture pixels and action keys")
    assets.add_argument("model", type=Path, help="trusted portrait .blend in this checkout")
    surface = sub.add_parser("surfaces", help="compare meshes and thick curves in five WORK frames")
    surface.add_argument("model", type=Path, help="trusted portrait .blend in this checkout")
    surface.add_argument("--detail", action="store_true", help="measure drift on mismatching surfaces")
    delta = sub.add_parser("delta", help="compare WORK body in eight blink poses with a saved copy (Blender + Rust)")
    delta.add_argument("model", type=Path, help="trusted portrait .blend in this checkout")
    delta.add_argument("--jobs", type=int, choices=[1, 2], default=1, help="parallel captures (default 1 for less RAM)")
    delta.add_argument("--fresh", action="store_true", help="recapture both sets of vertices")
    context = sub.add_parser("context", help="read evidence for a frame, mesh, module or topic")
    context.add_argument("query", nargs="*", help="e.g. 117, Eye.L, portrait_brow_character, веки")
    build = sub.add_parser("build", help="build a separate portrait copy under art/build/harness")
    build.add_argument("--fresh", action="store_true", help="rebuild every stage")
    build.add_argument("--procedural", action="store_true", help="diagnostic only: omit the authored portrait finish")
    build.add_argument("--jobs", type=int, choices=[1, 2], default=2)
    build.add_argument("--plan", action="store_true", help="show pending stages without writing or starting Blender")
    v = sub.add_parser("video", help="read MP4 motion metrics without Blender (optional source frame)")
    v.add_argument("frame", nargs="?", type=int, help="original PORTRAIT frame 1..144")
    v.add_argument("--sheet", action="store_true", help="write six nearby frames as one PNG (requires frame)")
    scan = sub.add_parser("scan", help="inspect all 144 frames and list material links in Blender")
    scan.add_argument("--model", type=Path, default=MODEL, help="trusted 1860s portrait in this checkout")
    scan.add_argument("--fresh", action="store_true", help="ignore scan cache")
    scan.add_argument("--full", action="store_true", help="recompute with all modifiers enabled as saved")
    scan.add_argument("--show", action="store_true", help="read verified report only, never start Blender")
    c = sub.add_parser("check", help="test saved motion and blink in Blender")
    c.add_argument("test", nargs="?", choices=["all", *CHECKS], default="all")
    c.add_argument("--fresh", action="store_true", help="rerun checks, verify library replay against full reports")
    c.add_argument("--full", action="store_true", help="always open the original scene normally, without cache")
    c.add_argument("--model", type=Path, default=MODEL, help="another local 1860s .blend")
    c.add_argument("--jobs", type=int, choices=[1, 2], default=2, help="maximum Blender processes")
    sub.add_parser("frame", help="preview seconds to original Blender frame").add_argument(
        "seconds")
    sub.add_parser("impact", help="trace a module or asset to assembly and checks").add_argument("module")
    args = cli.parse_args(argv)
    if args.vram:
        if sys.platform != "win32":
            cli.error("--vram requires Windows DXGI")
        os.environ["HARNESS_VRAM"] = "1"
        print("DXGI monitoring for new Blender processes. Cached stages have no new measurements.")
    if args.action == "rust":
        import portrait_rust
        portrait_rust.run(sys.modules[__name__], args)
    elif args.action == "disk":
        import clean_art_build
        try:
            clean_art_build.audit(args.retired, args.duplicates)
        except RuntimeError as error:
            raise ValueError(f"Disk review stopped: {error}") from error
    elif args.action in ("probe", "eyelids"):
        import portrait_probe
        portrait_probe.run(sys.modules[__name__], args.action)
    elif args.action == "groom":
        groom(args)
    elif args.action == "part":
        import portrait_part
        portrait_part.run(sys.modules[__name__], args)
    elif args.action == "usage":
        import harness_usage
        harness_usage.report(ROOT, args.trial)
    elif args.action == "assets":
        import portrait_assets
        portrait_assets.run(sys.modules[__name__], args.model)
    elif args.action == "surfaces":
        from rust_lab import bench_surfaces
        bench_surfaces.run(args.model, args.detail)
    elif args.action == "delta":
        import portrait_delta
        portrait_delta.run(sys.modules[__name__], args)
    elif args.action == "context":
        import portrait_context
        portrait_context.run(sys.modules[__name__], " ".join(args.query))
    elif args.action == "scan":
        import portrait_scan
        portrait_scan.run(sys.modules[__name__], args)
    elif args.action == "build":
        import portrait_build
        portrait_build.run(sys.modules[__name__], args)
        if not args.plan:
            import clean_art_build
            clean_art_build.weekly(OUT)
            print(r"Separate build only. Compare: .\harness.ps1 assets MODEL.blend and .\harness.ps1 surfaces MODEL.blend --detail")
    elif args.action == "video":
        import portrait_video
        if args.sheet and args.frame is None:
            cli.error("use video FRAME --sheet")
        video, frames = clip_info(sha(MODEL))
        portrait_video.run(video, frames, args.frame)
        if args.sheet:
            portrait_video.sheet(video, frames, args.frame, OUT / "video")
    elif args.action == "impact":
        impact(args.module)
    elif args.action == "check":
        check(args)
        import clean_art_build
        clean_art_build.weekly(OUT)
        print("Technical checks only. Visual review and Civ VI verification are separate.")
    elif args.action == "frame":
        video, frames = clip_info(sha(MODEL))
        print(f"{args.seconds}s -> PORTRAIT frame {frame_at(frames, args.seconds)}\n{video}")
    else:
        print(f"1860s portrait: {MODEL}\nPORTRAIT | 24 fps | 1-144 | WORK for checks")
        print(f"Python {sys.version.split()[0]}: {sys.executable}")
        if sys.platform == "win32":
            print(f"Harness: 2 shared Windows slots, {harness_worker.LIMIT_GIB} GiB commit limit each, "
                  f"{free_gib() or 0:.1f} GiB RAM available")
        source = sha(MODEL)
        print(f"SHA256 {source}")
        try:
            print("Blender:", blender_path())
        except ValueError as exc:
            print(exc)
        try:
            print("Verified 12 fps preview:", clip_info(source)[0])
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print("Preview unavailable:", exc)
        print(r"Checks: .\harness.ps1 check    Preview: .\harness.ps1 frame 3.25")
        print(r"Read only: context [topic] | video [frame] | scan --show | build --plan | rust | disk    Blender: scan | check | build | delta | groom | surfaces | assets | probe | eyelids")
        print(r"Imports: .\harness.ps1 impact facial_pose    Help: .\harness.ps1 --help")
        print("Human/head-v250 is a historical control. For game export see docs/3d-game-import.md.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f"Harness: {error}")
