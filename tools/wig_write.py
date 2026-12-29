"""Write an isolated experimental Civ VI WIG from explicit guide data.

The layout is inferred from complete local SDK samples. It has not been
validated by Civ VI. This utility never modifies an installed game or mod.
"""
import json,math,struct
from pathlib import Path

IDENTITY=(0.,0.,0.,0.,0.,0.,1.,1.,1.)
def u32(v):return struct.pack('<I',v)
def text(v):
 b=v.encode('utf-8')
 if len(b)>1024:raise ValueError('name too long')
 return u32(len(b))+b
def transform(v):
 if len(v)!=9 or not all(math.isfinite(x) for x in v):raise ValueError('bad transform')
 return struct.pack('<9f',*v)
def build(document):
 root=document['root'];groups=document['groups'];version=bytes.fromhex(document.get('version_hex','00000101'))
 if len(version)!=4:raise ValueError('version must be four bytes')
 parts=[b'WIG',version,text(document.get('creator','Asset Editor')),
        text(document.get('source','Experimental Blender guides')),text(root),
        transform(document.get('transform',IDENTITY)),u32(len(groups))]
 names=set()
 for group in groups:
  name=group['name']
  if name in names:raise ValueError('duplicate group')
  names.add(name);strands=group['strands']
  parts.extend((text(name),transform(group.get('transform',IDENTITY)),u32(len(strands))))
  strands_seen=set()
  for strand in strands:
   name=strand['name']
   if name in strands_seen:raise ValueError('duplicate strand')
   strands_seen.add(name);bones=strand['bones'];points=strand['points']
   # The eight slots belong to each control point, not to the strand palette.
   # Vanilla Barbarossa strands contain up to 15 palette names.
   if not 1<=len(bones)<=1024 or len(set(bones))!=len(bones):raise ValueError('invalid bone palette')
   uv=strand.get('uv',(0.,0.))
   if len(uv)!=2 or not all(math.isfinite(v) for v in uv):raise ValueError('bad strand UV')
   parts.extend((text(name),transform(strand.get('transform',IDENTITY)),struct.pack('<2f',*uv),u32(len(bones))))
   parts.extend(text(bone) for bone in bones);parts.append(u32(len(points)))
   for point in points:
    position=point['position'];weights=point['weights']
    if len(position)!=3 or not all(math.isfinite(v) for v in position):raise ValueError('bad point')
    if any(k not in bones or not math.isfinite(v) or v<0 for k,v in weights.items()):raise ValueError('bad weights')
    if abs(sum(weights.values())-1)>1e-5:raise ValueError('weights must sum to one')
    pairs=[(bones.index(k),v) for k,v in weights.items() if v>0]
    if len(pairs)>8:raise ValueError('too many influences')
    slots=pairs+[(0,0.)]*(8-len(pairs))
    parts.append(struct.pack('<3f8I8f',*position,*[i for i,_ in slots],*[w for _,w in slots]))
 return b''.join(parts)

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('input');p.add_argument('output');a=p.parse_args()
 data=build(json.loads(Path(a.input).read_text(encoding='utf-8')))
 path=Path(a.output).resolve();workspace=(Path(__file__).resolve().parents[1]/'art/build').resolve()
 if not path.is_relative_to(workspace):raise ValueError('experimental output must remain under art/build')
 path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists():raise FileExistsError(path)
 path.write_bytes(data);print('EXPERIMENTAL_WIG',path,len(data))
