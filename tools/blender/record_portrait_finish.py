"""Recreate a proposed finish from explicit project files. Never edit either scene or install the result."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import uuid

HERE = Path(__file__).resolve().parent
FIELDS = HERE/"portrait_finish_fields.json"
ROOT = HERE.parents[1]
SCRATCH = ROOT/"art/build/scratch"


def collect():
    import bpy
    import numpy as np
    sys.path.insert(0, str(ROOT/"art/3d/rebuild_1860s"))
    from portrait_finish import field
    dest = Path(sys.argv[-1]).resolve()
    if not dest.is_relative_to(SCRATCH) or dest.suffix != ".npz":
        raise ValueError("Use scratch output")
    fields = json.loads(FIELDS.read_bytes())
    arrays = {str(i): field(bpy.data.objects[obj], key)[0] for i,(obj,key) in enumerate(fields)}
    with dest.open("xb") as stream:
        np.savez(stream, **arrays)


def record(work):
    import numpy as np
    masks, manifest = {}, []
    fields = json.loads(FIELDS.read_bytes())
    with np.load(work/"procedural.npz", allow_pickle=False) as raw, np.load(
            work/"approved.npz", allow_pickle=False) as approved:
        for i, (name, field) in enumerate(fields):
            a, b = raw[str(i)], approved[str(i)]
            if a.shape != b.shape or a.dtype != b.dtype:
                raise ValueError(f"Incompatible arrays on {name} / {field}")
            masks[str(i)] = np.bitwise_xor(a.view("u1"), b.view("u1"))
            manifest.append([name, field, hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest()])
    masks["manifest"] = np.frombuffer(json.dumps(manifest).encode(), dtype="u1")
    path = work/"portrait_finish.npz"
    with path.open("xb") as stream:
        np.savez_compressed(stream, **masks)
    print(path, hashlib.sha256(path.read_bytes()).hexdigest())


def main():
    sys.path.insert(0, str(HERE.parent))
    import harness as h
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("procedural", type=Path)
    parser.add_argument("approved", type=Path)
    args = parser.parse_args()
    paths = [p.resolve(strict=True) for p in (args.procedural, args.approved)]
    if paths[0] == paths[1] or any(not p.is_relative_to(ROOT) or p.suffix != ".blend" for p in paths):
        parser.error("Choose two different trusted project .blend files")
    work = SCRATCH/("finish-"+uuid.uuid4().hex)
    work.mkdir(parents=True)
    (work/".keep").touch()
    print(work, flush=True)
    sources = [*paths, FIELDS, h.SRC/"portrait_finish.py", h.blender_path()]
    before = [h.sha(p) for p in sources]
    for label, src in zip(("procedural", "approved"), paths):
        with h.slot():
            h.run_blender([h.blender_path(), "-b", "--factory-startup", "--disable-autoexec",
                           src, "-t", "4", "--python-exit-code", "1", "--python",
                           Path(__file__).resolve(), "--", work/(label+".npz")], work/(label+".log"))
    if before != [h.sha(p) for p in sources]:
        raise ValueError("Source changed during recording")
    h.write(work/"sources.json", dict(zip((str(p) for p in sources), before)))
    record(work)


if __name__ == "__main__":
    if "bpy" in sys.modules:
        collect()
    else:
        main()
