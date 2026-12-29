"""Blender-only fault injection. Mutate scratch data in memory, never save it."""
from pathlib import Path
import sys
import bpy

root = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"art/3d/rebuild_1860s"))
import portrait_strand_audit as audit

work = Path(sys.argv[-1]).resolve()
if not work.is_relative_to(root/"art/build/scratch") or bpy.data.filepath:
    raise ValueError("Use a scratch copy and factory startup")
with bpy.data.libraries.load(str(work/"copy.blend"), link=False) as (_, requested):
    requested.collections = list(audit.GROUPS)


def capture():
    return audit.audit(requested.collections)


def rejected(reason):
    try:
        capture()
    except ValueError as exc:
        if reason in str(exc):
            print("Detected:", exc, flush=True)
            return
        raise
    raise AssertionError(reason)


before = capture()
name = "Moustache.L"
curve = bpy.data.objects[name].data
lag = curve.shape_keys.key_blocks["Strand lag"]
idx = len(curve.splines[0].points)//2
point = lag.data[idx]
for field in ("co", "radius", "tilt"):
    old = getattr(point, field)
    if field == "co":
        old = old.copy()
        point.co.x += .00001
    else:
        setattr(point, field, old+.001)
    changed = capture()
    if [n for n in before if before[n] != changed[n]] != [name]:
        raise AssertionError(field)
    a, b = before[name]["keys"], changed[name]["keys"]
    if [k for k in a if a[k]!=b[k]] != ["Strand lag"]:
        raise AssertionError(field)
    print("Detected one changed",field, "at",name,idx,flush=True)
    setattr(point,field,old)
root_point = lag.data[0]
original = root_point.co.copy()
root_point.co.z += .00001
rejected("lag moves a strand root")
root_point.co = original
driver = curve.shape_keys.animation_data.drivers.find(lag.path_from_id("value"))
driver.mute = True
rejected("missing lag driver")
driver.mute = False
if capture() != before:
    raise AssertionError("Restored data changed")
print("Restored control fingerprints match")
