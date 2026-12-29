"""Compare four deterministic CPU renders, including the saved audience camera."""
from pathlib import Path
import shutil
import sys
import uuid
import tempfile

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import harness as h


def main():
    if len(sys.argv) != 2:
        raise ValueError("Pass one trusted .blend under this checkout")
    other = Path(sys.argv[1]).resolve(strict=True)
    if not other.is_relative_to(h.ROOT) or other.suffix != ".blend":
        raise ValueError("Expected project .blend")
    work = h.ROOT/"art/build/scratch"/("pixels-"+uuid.uuid4().hex)
    work.mkdir(parents=True)
    print(work, flush=True)
    inputs = {n: h.sha(p) for n,p in [("original", h.MODEL), ("rebuilt", other)]}
    result = {"sha256": inputs, "peaks": {}, "images": {}}
    for name, source in [("original", h.MODEL), ("rebuilt", other)]:
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            path = Path(tmp)/(name+".blend")
            shutil.copyfile(source, path)
            if h.sha(path) != inputs[name]:
                raise ValueError("Input changed during copy")
            with h.slot():
                result["peaks"][name] = h.run_blender(
                    [h.blender_path(), "-b", "--factory-startup", "--disable-autoexec", path,
                     "-t", "4", "--python-exit-code", "1", "--python", HERE/"portrait_image_probe.py",
                     "--", work, name], work/(name+".log"))
    for label in ("PORTRAIT-1", "PORTRAIT-11", "AUDIENCE-69", "AUDIENCE-117"):
        with Image.open(work/f"original-{label}.png") as a, Image.open(work/f"rebuilt-{label}.png") as b:
            if a.size != b.size or a.mode != "RGBA" or b.mode != a.mode:
                raise ValueError(f"{label}: different image formats")
            maxima = [hi for _,hi in ImageChops.difference(a,b).getextrema()]
            result["images"][label] = maxima
            print(label, a.size, "max RGBA differences", maxima)
    h.write(work/"report.json", result)
    if h.sha(h.MODEL) != inputs["original"] or h.sha(other) != inputs["rebuilt"]:
        raise ValueError("Source changed during render")
    if any(any(values) for values in result["images"].values()):
        raise ValueError("Rendered images differ")


if __name__ == "__main__":
    main()
