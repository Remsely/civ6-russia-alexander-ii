"""Install the audited Windows binaries from a trusted local offline bundle."""
import hashlib
import os
from pathlib import Path
import tempfile
import zipfile

from portrait_part import BINARY_SHA
from portrait_delta import RUST_SHA, SOURCE_SHA

CORE = "2c959f10bcd75bbd3adfea23572dfdfa675b27ef103239bcf2b545638427be02"
PINS = {"mesh_delta.exe": RUST_SHA, "face_core.exe": CORE, "sculta.exe": BINARY_SHA,
        "sculta-LICENSE.txt": "975e156b77c19283c36cc6ba576e31269ee5d3dcb79c3a8a2eb3aec6d9512675"}
SOURCES = {"mesh_delta.rs": SOURCE_SHA,
           "face_core.rs": "75d564e561d3bd0bc57429b58825921937731fb2c28706787b95e6fe5aeaaeab"}


def validate(name, data):
    if hashlib.sha256(data).hexdigest() != PINS[name]:
        raise ValueError(f"Unverified {name}. No tools installed.")
    return data


def install(folder, bundle):
    with zipfile.ZipFile(bundle) as z:
        if sorted(z.namelist()) != sorted(PINS) or any(i.file_size > 16 << 20 for i in z.infolist()):
            raise ValueError("Unexpected Rust bundle contents")
        payload = {name: validate(name, z.read(name)) for name in PINS}
    folder.mkdir(parents=True, exist_ok=True)
    for name in PINS:
        dest = folder/name
        if dest.exists():
            validate(name, dest.read_bytes())
    # No extraction of archive paths or replacement of installed binaries.
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        for name, data in payload.items():
            dest = folder/name
            if not dest.exists():
                tmp = Path(temp)/name
                tmp.write_bytes(data)
                os.link(tmp, dest)


def run(h, args):
    folder = h.OUT/"bin"
    for src, digest in SOURCES.items():
        if h.sha(h.ROOT/"tools/rust_lab"/src) != digest:
            raise ValueError(f"Source mismatch: {src}")
    if args.install:
        if folder.resolve() != folder:
            raise ValueError("Redirected bin directory")
        try:
            install(folder, args.install)
        except zipfile.BadZipFile as exc:
            raise ValueError("Invalid bundle") from exc
    missing = []
    for name, digest in PINS.items():
        ok = (folder/name).is_file() and h.sha(folder/name) == digest
        print(name, "OK" if ok else "missing or changed")
        if not ok:
            missing.append(name)
    if missing:
        raise ValueError("Use harness.ps1 rust --install PATH.zip with the local verified bundle.")
    if args.pack:
        out = h.ROOT/"dist"/"portrait-rust-win64.zip"
        out.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(out, "x", compression=zipfile.ZIP_DEFLATED) as z:
            for name in PINS:
                z.writestr(name, validate(name, (folder/name).read_bytes()))
        print(out, h.sha(out))
