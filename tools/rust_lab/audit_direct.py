"""Reproduce the two conversion checks on disposable inputs, inside Windows jobs."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import harness_worker

SCRATCH = Path(__file__).resolve().parents[2] / "art/build/scratch"
LAB = SCRATCH / "direct-rust"
PINS = {
    "bonedry": "3cabb67500f4391276e1c4417a216b87a3d32ec1a3a14585ae82b40f2e20552d",
    "hullyeah": "16dfa4f535db28bad96552cdc5ff71efc1e7c0684e27b5dbd74d83fa65412e21",
}
CLIP = """rig = biped_rig("test", res=24, stiffness=0.55, cor=true, mode="cor")
clip = rig
  | animate(name="test", duration=1.4, fps=30, loop=true)
  | idle_breathe(amp=1.0)
  | blink_cycle(interval=1.4, duration=0.18, phase=0.2)
  | lip_sync("Test", at=0.08, cps=11)
  | lint(swept_collision=false)
"""


def execute(folder, name, tag, args):
    binary = LAB / name / "target/release" / (name+".exe")
    if hashlib.sha256(binary.read_bytes()).hexdigest() != PINS[name]:
        raise ValueError(f"Unverified {name}")
    log = folder / (tag+".log")
    with harness_worker.job(None, 512 << 20) as handle:
        peak = harness_worker.run(handle, [binary, "eval", "--strict", *args], log,
                                  folder, 20, label=name)
    print(tag, peak, "MiB", log.read_text(encoding="utf-8").splitlines()[0])


def inspect_morphs(path):
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise ValueError("Missing glTF header")
    size = struct.unpack_from("<I", data, 12)[0]
    meta = json.loads(data[20:20+size])
    if not any(c["target"]["path"] == "weights"
               for a in meta.get("animations", []) for c in a["channels"]):
        raise ValueError("No animated weights")
    names = set()
    for mesh in meta["meshes"]:
        for primitive in mesh["primitives"]:
            for name, target in zip(mesh.get("extras", {}).get("targetNames", []),
                                    primitive.get("targets", []), strict=True):
                acc = meta["accessors"][target["POSITION"]]
                view = meta["bufferViews"][acc["bufferView"]]
                if acc["type"] != "VEC3" or acc["componentType"] != 5126 or "sparse" in acc:
                    raise ValueError("Unexpected morph encoding")
                start = 28+size+view.get("byteOffset", 0)+acc.get("byteOffset", 0)
                delta = {struct.unpack_from("<3f", data, start+j*view.get("byteStride", 12))
                         for j in range(acc["count"])}
                names.add(name)
                print(name, acc["count"], "vertices,", len(delta), "unique displacements",
                      next(iter(delta)) if len(delta) == 1 else "")
    if names != {"blink", "jaw_open", "smile"}:
        raise ValueError("Missing facial targets")


def main():
    source = Path(sys.argv[1]).resolve(strict=True)
    if not source.is_relative_to(SCRATCH) or source.name != "reference.json":
        raise ValueError("Pass reference.json from bench_turn.py")
    folder = SCRATCH / ("convert-" + uuid.uuid4().hex)
    folder.mkdir()
    print(folder)
    (folder/"test.bd").write_text(CLIP, encoding="ascii")
    execute(folder, "bonedry", "clip", ["--out", "test.glb", "test.bd"])
    inspect_morphs(folder/"test.glb")
    d = json.loads(source.read_bytes())
    with (folder/"rings.obj").open("w", encoding="ascii") as f:
        for v in d["vertices"]:
            print("v", *map(float, v), file=f)
        for face in d["faces"]:
            print("f", *(int(i)+1 for i in face), file=f)
    for tag, code in [("original", "| weld(eps=0.0000001)"), ("lod", "| decimate(tris=4096)")]:
        execute(folder, "hullyeah", tag, ["--in", "rings.obj", "--obj", tag+".obj", "-e", code])


if __name__ == "__main__":
    main()
