"""Copy the mod (only files listed in the .modinfo) into the game's Mods folder.

python tools/install.py            # validate, then install
python tools/install.py --check    # compare files without writing
python tools/install.py --remove   # delete the installed copy

Override the target with CIV6_MODS_DIR. The game reads the mod list at startup, so restart it afterwards.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "mod"  # the mod itself (ModBuddy project); reference/ stays outside its pantry
MODINFO = MOD / "RemselysAlexanderII.modinfo"
MODS_DIR = Path(os.environ.get("CIV6_MODS_DIR") or Path.home() / "Documents" / "My Games" / "Sid Meier's Civilization VI" / "Mods")
TARGET = MODS_DIR / "RemselysAlexanderII"


def same_bytes(source: Path, target: Path) -> bool:
    if source.stat().st_size != target.stat().st_size:
        return False
    with source.open("rb") as left, target.open("rb") as right:
        while chunk := left.read(1024 * 1024):
            if chunk != right.read(len(chunk)):
                return False
        return not right.read(1)


def line_endings_only(source: Path, target: Path) -> bool:
    if source.suffix.lower() not in {".sql", ".lua", ".xml", ".modinfo", ".dep", ".artdef", ".xlp"}:
        return False
    with source.open("rb") as left, target.open("rb") as right:
        for line in left:
            if line.replace(b"\r\n", b"\n") != right.readline().replace(b"\r\n", b"\n"):
                return False
        return not right.read(1)


def check_install(files: list[Path]) -> int:
    print(f"Comparing {MOD} with {TARGET}")
    expected = set(files)
    differences = 0
    for rel in files:
        if not (MOD / rel).is_file():
            print(f"missing source: {rel}")
        elif not (TARGET / rel).is_file():
            print(f"missing installed: {rel}")
        elif not same_bytes(MOD / rel, TARGET / rel):
            kind = "line endings only" if line_endings_only(MOD / rel, TARGET / rel) else "different"
            print(f"{kind}: {rel}")
        else:
            continue
        differences += 1
    if TARGET.is_dir():
        for root, _, names in os.walk(TARGET, onerror=raise_walk_error):
            for name in sorted(names):
                rel = (Path(root) / name).relative_to(TARGET)
                if rel not in expected:
                    print(f"extra: {rel}")
                    differences += 1
    print(f"{differences} differences, {len(files)} expected files")
    return int(bool(differences))


def raise_walk_error(error: OSError) -> None:
    raise error


def main() -> int:
    parser = argparse.ArgumentParser(description="Replace the installed copy by default.", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare only, without writing")
    mode.add_argument("--remove", action="store_true", help="delete the installed copy")
    args = parser.parse_args()
    if args.remove:
        shutil.rmtree(TARGET, ignore_errors=True)
        print(f"removed {TARGET}")
        return 0
    files = [Path(MODINFO.name)]
    for entry in etree.parse(str(MODINFO)).findall("./Files/File"):
        rel = Path((entry.text or "").strip())
        if rel.anchor or not rel.parts or ".." in rel.parts:
            parser.error(f"invalid manifest path: {entry.text!r}")
        files.append(rel)
    if args.check:
        return check_install(files)
    if subprocess.call([sys.executable, str(ROOT / "tools" / "validate.py")]) != 0:
        return 1
    shutil.rmtree(TARGET, ignore_errors=True)
    for rel in files:
        dst = TARGET / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(MOD / rel, dst)
    print(f"installed {len(files)} files to {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
