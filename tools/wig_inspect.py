"""Read a local Civ VI WIG structure for research; never writes game files.

Validates the tentative hair-record layout against the complete input. Treat
successful parsing as format evidence, not proof that authored WIGs work.
"""
from collections import Counter
import math
from pathlib import Path
import argparse,json,struct

class Reader:
 def __init__(self,data):self.data=data;self.at=0
 def take(self,n):
  if n<0 or self.at+n>len(self.data):raise ValueError(f'out of bounds at {self.at}, size {n}')
  value=self.data[self.at:self.at+n];self.at+=n;return value
 def uint(self):return struct.unpack('<I',self.take(4))[0]
 def text(self):
  n=self.uint()
  if n>1024:raise ValueError(f'bad string length {n} at {self.at-4}')
  return self.take(n).decode('utf-8')
 def transform(self):return struct.unpack('<9f',self.take(36))

def inspect(path):
 data=Path(path).read_bytes();r=Reader(data)
 magic=r.take(3)
 if magic!=b'WIG':raise ValueError('not WIG')
 version=r.take(4).hex();creator=r.text();source=r.text();root=r.text();root_transform=r.transform()
 count=r.uint()
 if count>1000:raise ValueError(f'group count {count} at {r.at-4}')
 result=[]
 for gi in range(count):
  offset=r.at;name=r.text();transform=r.transform();strands=r.uint()
  if strands>100000:raise ValueError(f'strand count {strands} at {r.at-4} group {name}')
  bone_counts=Counter();point_counts=Counter();uvs=Counter();all_bones=Counter();max_error=0
  for si in range(strands):
   strand_name=r.text();strand_transform=r.transform();uv=struct.unpack('<2f',r.take(8));bones=r.uint()
   if not all(math.isfinite(v) for v in uv):raise ValueError(f'bad UV group {name} strand {si}')
   if bones>1024:raise ValueError(f'bone count {bones} at {r.at-4}, group {name} strand {si}')
   names=[r.text() for _ in range(bones)];points=r.uint()
   if points>10000:raise ValueError(f'point count {points} at {r.at-4}, group {name} strand {si}')
   bone_counts[bones]+=1;point_counts[points]+=1;uvs[uv]+=1;all_bones.update(names)
   for pi in range(points):
    position=struct.unpack('<3f',r.take(12));indices=struct.unpack('<8I',r.take(32));weights=struct.unpack('<8f',r.take(32))
    if not all(abs(v)<1e6 for v in position):raise ValueError(f'bad position group {name}, strand {si}, point {pi}')
    if any(not 0<=v<=1.0001 for v in weights):raise ValueError(f'bad weights group {name}, strand {si}, point {pi}')
    if any(index>=bones for index,weight in zip(indices,weights) if weight>1e-6):raise ValueError(f'bad bone index group {name}, strand {si}, point {pi}')
    max_error=max(max_error,abs(sum(weights)-1))
  result.append({'name':name,'offset':offset,'strands':strands,'bone_count_histogram':dict(bone_counts),
                 'point_count_histogram':dict(point_counts),'uv_pairs':{str(k):v for k,v in uvs.items()},
                 'most_common_bones':all_bones.most_common(15),'max_weight_sum_error':max_error})
 if r.at!=len(data):raise ValueError(f'{len(data)-r.at} unparsed bytes at {r.at}')
 return {'file':str(path),'size':len(data),'version_hex':version,'creator':creator,'source':source,
         'root':root,'groups':result,'bytes_consumed':r.at}

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('file');p.add_argument('--out');a=p.parse_args()
 report=inspect(a.file);text=json.dumps(report,indent=2)
 if a.out:Path(a.out).write_text(text,encoding='utf-8')
 print(text)
