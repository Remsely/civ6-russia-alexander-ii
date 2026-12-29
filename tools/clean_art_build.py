"""Preview reclaimable Blender work files. Deletion requires the exact preview ID."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "art/build"
GIB = 1024**3
WEEK = 7 * 86400
SCRATCH_EXTENSIONS = {".blend", ".blend1", ".exr", ".png", ".jpg", ".npz", ".npy", ".cache", ".log"}

# Closed experiments predating the scratch convention. Never infer closure
# from a directory's age. A later stage must explicitly use scratch.
RETIRED_BEFORE = datetime(2026, 12, 4, tzinfo=timezone.utc).timestamp()
STAGES = {
    "brow-refit", "brow-temple-profile", "chin-forelock", "detail-registration",
    "face-likeness", "facial-details", "fitted-eyes", "front-wave", "jaw-contour",
    "likeness-anatomy", "likeness-brows", "likeness-study", "likeness-whiskers",
    "oblique-orbital", "portrait-volume", "scalp-relief", "structure-pass",
    "three-details", "whisker-finish",
}
CHECKPOINT = re.compile(
    r"(^|[/_.-])(accepted|approved|archive|backup|baseline|before|checkpoint|delivery|"
    r"base|final|input|library|original|previous|proven|publication|published|release|"
    r"result|reviewed|source|verified)([/_.-]|$)", re.I
)
OLD_TRIAL = re.compile(
    r"^(research_|unfinished_|stress[_-]|head_|candidate[_.-]|study[.-]|"
    r"diagnostic[.-]|clay\.|trial\.|oral-stand\.|cut\.)", re.I
)
OLD_SERIES = {
    "portrait-detail-review", "orbit-and-uniform", "head-v250-reference-revision",
    "head-v250-brow-balance", "head-v250-scalp-ear-repair", "head-v250-jaw-rounding",
    "user-review-20261107", "user-review-20261108",
}
OLD_FRAME = re.compile(
    r"(?:(?:before-|after-)?f\d{3}-(?:front|portrait|profile|left|right|back|below|eyes|mouth|threequarter)"
    r"(?:-fibres)?|review_f\d{3}_(?:head|mouth|eyes)-?\d+(?:e-?\d+)?|"
    r"(?:portrait|eyes|eyes-angle|mouth-angle|threequarter|front|profile|below|left|right)-\d{3})\.png"
)


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def check_directory(path):
    if not path.is_relative_to(BUILD) or ".." in path.parts:
        raise RuntimeError(f"Outside art/build: {path}")
    folder = ROOT
    for part in path.relative_to(ROOT).parts:
        folder /= part
        if linked(folder.lstat()):
            raise RuntimeError(f"Linked directory: {folder}")
    if path.resolve(strict=True) != path:
        raise RuntimeError(f"Redirected directory: {path}")


def files(folder):
    with os.scandir(folder) as entries:
        for entry in entries:
            info = entry.stat(follow_symlinks=False)
            if linked(info):
                continue
            if stat.S_ISDIR(info.st_mode):
                yield from files(Path(entry.path))
            elif stat.S_ISREG(info.st_mode):
                yield Path(entry.path), info


def scratch_run(relative):
    parts = relative.parts
    if len(parts) >= 3 and parts[0] == "scratch":
        return Path(*parts[:2])
    if len(parts) >= 4 and parts[0] == "rebuild-1860s" and parts[2] == "scratch":
        return Path(*parts[:3])
    return None


def retired_reason(relative):
    if len(relative.parts) < 3:
        return None
    project, stage, *rest = relative.parts
    name = relative.name.lower()
    if stage in {"archive", "backup", "baseline", "published", "accepted", "final", "source", "reference"}:
        return None
    if project == "head-v250" and stage.startswith(("harness", "shape-reset", "source-", "einar-source")):
        return None
    if project == "head-v250" and OLD_FRAME.fullmatch(name):
        if not CHECKPOINT.search(relative.as_posix()) and "reference" not in relative.as_posix():
            return "old render frames"
        return None
    if relative.suffix.lower() not in {".blend", ".blend1"}:
        return None
    if CHECKPOINT.search("/".join(rest)) or "reference" in name:
        return None
    if project == "head-v250":
        eye_series = ("head-v250-orbit-", "head-v250-left-", "head-v250-upper-", "head-v250-fitted-")
        if stage.startswith(eye_series) and name in {"animated.blend", "alexander_ii_head_v250.blend"}:
            return "retired head trials"
        if OLD_TRIAL.match(name) or stage in OLD_SERIES:
            return "retired head trials"
        if name.endswith(("_wip.blend1", "_review.blend1")):
            return "old review autosaves"
    if project == "rebuild-1860s" and stage in STAGES:
        if name.startswith("alexander") or relative.stem in {"portrait", "checked", "complete-packed", "finish"}:
            return None
        return "closed portrait studies"
    return None


def references(documents):
    """Keep paths mentioned in project notes, including short stage-relative links."""
    notes = set()
    for document in documents:
        text = document.read_text(encoding="utf-8", errors="replace").lower().replace("\\", "/")
        for name in re.findall(r"[\w./-]+\.(?:blend1?|png|jpg|npz|npy|exr|cache|log)\b", text):
            notes.add(name.lstrip("./"))
            if "/" in name:
                # Relative markdown links can walk up to the workspace root.
                absolute = Path(os.path.abspath(document.parent / name))
                if absolute.is_relative_to(BUILD):
                    notes.add(absolute.relative_to(BUILD).as_posix().lower())
            if "/" not in name:
                notes.add(f"{document.parent.name.lower()}/{name}")
    return notes


def ignored(paths):
    if not paths:
        return set()
    payload = b"".join(os.fsencode(path.relative_to(ROOT).as_posix()) + b"\0" for path in paths)
    result = subprocess.run(["git", "check-ignore", "-z", "--stdin"], input=payload,
                            stdout=subprocess.PIPE, cwd=ROOT)
    if result.returncode not in (0, 1):
        raise RuntimeError("git check-ignore failed")
    return {ROOT / os.fsdecode(name) for name in result.stdout.split(b"\0") if name}


def fingerprint(path):
    info = path.lstat()
    if linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise RuntimeError(f"Unsafe file: {path}")
    return info.st_size, info.st_mtime_ns, info.st_dev, info.st_ino


def plan(retired=False, *, retained=None):
    if not BUILD.exists():
        return Counter(), []
    check_directory(BUILD)
    now = time.time()
    # Saved by the dependency audit of the pre-scratch scenes. This list
    # can only subtract from the selection, never supply paths to delete.
    links = BUILD / "cleanup-links.json"
    exclusions = set()
    if links.exists():
        if linked(links.lstat()):
            raise RuntimeError(f"Linked dependency manifest: {links}")
        names = json.loads(links.read_bytes())
        if not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
            raise ValueError(f"Invalid dependency list: {links}")
        exclusions = {Path(name) for name in names}
    sizes = Counter()
    pending = {}
    protected = set()
    documents = []
    depth = len(BUILD.parts)
    for path, info in files(BUILD):
        # files() walks direct descendants only. Avoid traversing every ancestor
        # of every render with Path.relative_to on the full Windows path.
        rel = Path(*path.parts[depth:])
        sizes[rel.parts[0] if len(rel.parts) > 1 else "(root)"] += info.st_size
        if path.name == ".keep":
            protected.add(rel.parent)
        if path.suffix == ".md" or path.name in {"harness-state.json", "inputs.json"} or (
            rel.parts[0] == "head-v250" and path.suffix == ".html"
        ):
            documents.append(path)
        run = scratch_run(rel)
        created = getattr(info, "st_birthtime", info.st_ctime if os.name == "nt" else 0)
        last_change = max(info.st_mtime, created)
        if run and (last_change >= now - WEEK or path.name == ".keep"):
            protected.add(run)
        if run and path.suffix.lower() in SCRATCH_EXTENSIONS:
            if run not in protected:
                pending[path] = "scratch"
        elif retired and last_change < min(now - WEEK, RETIRED_BEFORE):
            reason = retired_reason(rel)
            if reason:
                pending[path] = reason

    def record(path, why):
        if retained is not None and pending[path] != "scratch":
            retained[why, "files"] += 1
            retained[why, "bytes"] += path.lstat().st_size

    for path in list(pending):
        rel = path.relative_to(BUILD)
        if rel in exclusions:
            record(path, "dependency manifest")
        elif not protected.isdisjoint(rel.parents):
            record(path, "protected directory")
        else:
            continue
        del pending[path]
    if not pending:
        return sizes, []
    for folder in (ROOT / "docs", ROOT / "art/3d"):
        if folder.is_dir() and not linked(folder.lstat()):
            documents.extend(p for p, _ in files(folder) if p.suffix in {".md", ".json"})
    documents.extend(ROOT.glob("*.md"))
    notes = references(documents)
    candidates = []
    eligible = ignored(pending)
    if retained is not None:
        for path in pending.keys() - eligible:
            record(path, "tracked or not ignored")
    for path in sorted(eligible):
        rel = path.relative_to(BUILD)
        parts = path.relative_to(ROOT).parts
        if any("/".join(parts[i:]).lower() in notes for i in range(len(parts) - 1)):
            record(path, "documented path")
            continue
        if path.lstat().st_nlink != 1:
            record(path, "hard links")
            continue
        candidates.append((rel.as_posix(), pending[path], *fingerprint(path)))
    return sizes, candidates


def preview_id(entries):
    data = json.dumps([str(ROOT), entries], ensure_ascii=True).encode()
    return hashlib.sha256(data).hexdigest()[:16]


def apply(entries, expected):
    if not entries or preview_id(entries) != expected:
        raise SystemExit("Empty or changed selection. Run a fresh preview.")
    check_directory(BUILD)
    log = BUILD / f"cleanup-{expected}-{time.time_ns()}.jsonl"
    with log.open("x", encoding="utf-8") as report:
        for rel, reason, *signature in entries:
            path = BUILD / rel
            check_directory(path.parent)
            if any((BUILD / parent / ".keep").exists() for parent in Path(rel).parents):
                raise RuntimeError(f"Protected since preview: {rel}")
            if list(fingerprint(path)) != signature:
                raise RuntimeError(f"Changed since preview: {rel}")
            path.unlink()
            print(json.dumps({"path": rel, "reason": reason, "bytes": signature[0]}), file=report, flush=True)
    print(f"Deletion log: {log}")


def audit(retired=False, duplicates=False, *, brief=False):
    """Report candidates separately from duplicate content, which can include backups."""
    import shutil
    retained = Counter()
    sizes, entries = plan(retired, retained=retained if retired else None)
    amount = sum(row[2] for row in entries)
    print(f"art/build {sum(sizes.values())/GIB:.2f} GiB | free {shutil.disk_usage(ROOT).free/GIB:.1f} GiB"
          f" | eligible {len(entries)} files ({amount/GIB:.2f} GiB) | preview only")
    if brief:
        return
    if retired:
        scratch = [row for row in entries if row[1] == "scratch"]
        scratch_bytes = sum(row[2] for row in scratch)
        print(f"  scratch: {len(scratch)} files ({scratch_bytes/GIB:.2f} GiB)"
              f" | retired: {len(entries)-len(scratch)} files ({(amount-scratch_bytes)/GIB:.2f} GiB)")
        for why in sorted({key for key, _ in retained}):
            print(f"  kept from retired selection ({why}): {retained[why, 'files']} files,"
                  f" {retained[why, 'bytes']/GIB:.2f} GiB")
    for folder, size in sizes.most_common(8):
        print(f"  {size/GIB:8.2f} GiB  {folder}")
    if entries:
        print("Review before removal: python tools/clean_art_build.py --list" +
              (" --retired" if retired else ""))
    if not duplicates or not BUILD.is_dir():
        return
    buckets = {}
    for path, info in files(BUILD):
        if info.st_size >= 1 << 20:
            buckets.setdefault(info.st_size, []).append(path)
    groups = []
    for size, paths in buckets.items():
        if len(paths) < 2:
            continue
        by_hash = {}
        for path in paths:
            check_directory(path.parent)
            info = path.lstat()  # Windows DirEntry.stat() can return zero links.
            if linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                continue
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if fingerprint(path) != (size, info.st_mtime_ns, info.st_dev, info.st_ino):
                raise RuntimeError(f"Changed during disk review: {path}")
            by_hash.setdefault(digest, []).append(path.relative_to(BUILD).as_posix())
        groups.extend((size*(len(items)-1), sorted(items)) for items in by_hash.values() if len(items)>1)
    print(f"Repeated bytes in files >=1 MiB: {sum(g[0] for g in groups)/GIB:.2f} GiB"
          " (includes protected copies, not a deletion plan)")
    for size, paths in sorted(groups, reverse=True)[:8]:
        print(f"  {size/GIB:.2f} GiB, {len(paths)} copies: {paths[0]} | {paths[1]}")


def weekly(output):
    """At most one synchronous preview per week on a successful build or check."""
    import sys
    if output != BUILD/"harness" or not BUILD.is_dir():
        return
    marker = output/"storage-preview"
    try:
        check_directory(output)
        if marker.is_symlink() or (marker.exists() and fingerprint(marker)[0] != 0):
            raise ValueError("Unexpected storage preview marker")
        if marker.exists() and time.time()-marker.stat().st_mtime < WEEK:
            return
        from harness import exclusive
        with exclusive("storage-preview"):
            if marker.exists() and time.time()-marker.stat().st_mtime < WEEK:
                return
            audit(brief=True)
            marker.touch()
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Disk preview skipped: {error}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retired", action="store_true", help="Include closed November 2026 Blender experiments")
    parser.add_argument("--list", action="store_true", help="Print all eligible paths")
    parser.add_argument("--apply", metavar="PREVIEW_ID", help="Recompute and permanently delete this exact selection")
    args = parser.parse_args()
    if args.retired and args.apply and not (BUILD / "cleanup-links.json").is_file():
        parser.error("Historical cleanup requires the local art/build/cleanup-links.json dependency audit")
    sizes, entries = plan(args.retired)
    print(f"art/build: {sum(sizes.values()) / GIB:.2f} GiB")
    for folder, size in sizes.most_common(6):
        print(f"  {size / GIB:8.2f} GiB  {folder}")
    amounts = Counter()
    for rel, reason, size, *_ in entries:
        amounts[reason] += size
        if args.list:
            print(f"{size}\t{reason}\t{rel}")
    for reason, size in amounts.items():
        print(f"  eligible: {size / GIB:.2f} GiB  {reason}")
    print(f"Eligible: {len(entries)} files, {sum(amounts.values()) / GIB:.2f} GiB")
    if args.apply:
        apply(entries, args.apply)
    elif entries:
        print(f"Preview only. To delete, repeat with --apply {preview_id(entries)}")


if __name__ == "__main__":
    main()
