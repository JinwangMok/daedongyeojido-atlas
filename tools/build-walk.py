"""Build regional pedestrian ways (requires pyosmium). Usage: build-walk.py korea.osm.pbf output"""
import gzip
import hashlib
import itertools
import json
import math
from collections import OrderedDict
from pathlib import Path
import struct
import sys
import tempfile

import osmium

ALLOWED = {'yes','permissive','designated','official'}
ROADS = set('footway pedestrian steps path living_street residential service unclassified tertiary tertiary_link secondary secondary_link primary primary_link track'.split())
NODE = struct.Struct('<dii')
HEADER = struct.Struct('<HB')
SCALE = 20

def usable(t):
    if t.get('highway') not in ROADS or t.get('area') == 'yes' or t.get('motorroad') == 'yes' or t.get('construction'):
        return False
    if t.get('foot:conditional') or t.get('access:conditional') or t.get('foot','yes') not in ALLOWED:
        return False
    if t.get('access','yes') not in ALLOWED and t.get('foot') not in ALLOWED:
        return False
    if t.get('highway') in {'primary','secondary','tertiary'} and (t.get('sidewalk')=='no' or t.get('tunnel')=='yes') and t.get('foot') not in ALLOWED:
        return False
    return t.get('oneway:foot') not in {'yes','-1'} and t.get('conveying') not in {'yes','forward','backward'}

def cell(n):
    return n[1]//50000, n[2]//50000

class Atlas(osmium.SimpleHandler):
    def __init__(self, directory):
        super().__init__()
        self.directory = directory
        self.handles = OrderedDict()
        self.blocked = set()
        self.ways = 0

    def node(self,n):
        t=n.tags
        if (t.get('barrier') not in {None,'no','entrance'} or t.get('foot','yes') not in ALLOWED or
                t.get('access','yes') not in ALLOWED and t.get('foot') not in ALLOWED or t.get('crossing')=='no'):
            self.blocked.add(n.id)

    def emit(self, cells, points, raised):
        if len(points)<2: return
        for start in range(0,len(points)-1,65534):
            part=points[start:start+65535]
            data=HEADER.pack(len(part), int(raised))+b''.join(NODE.pack(*p) for p in part)
            for x,y in cells:
                name=f'{x}-{y}'
                f=self.handles.pop(name,None)
                if f is None:
                    if len(self.handles)>=48: self.handles.popitem(last=False)[1].close()
                    f=(self.directory/name).open('ab')
                self.handles[name]=f
                f.write(data)

    def way(self,w):
        if not usable(w.tags): return
        raised=any(w.tags.get(k) not in {None,'no','0'} for k in ('bridge','tunnel','indoor','layer','level'))
        prev=None
        part=[]
        last=()
        for ref in w.nodes:
            if ref.ref in self.blocked or not ref.location.valid():
                self.emit(last,part,raised)
                prev=None; part=[]; last=()
                continue
            pt=(ref.ref,round(ref.lon*1e6),round(ref.lat*1e6))
            if prev:
                a,b=cell(prev),cell(pt)
                cells=(a,) if a==b else tuple(itertools.product(range(min(a[0],b[0]),max(a[0],b[0])+1),range(min(a[1],b[1]),max(a[1],b[1])+1)))
                if cells!=last:
                    self.emit(last,part,raised)
                    last=cells; part=[prev]
                part.append(pt)
            prev=pt
        self.emit(last,part,raised)
        self.ways+=1

if __name__=='__main__':
    out=Path(sys.argv[2])
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        h=Atlas(folder)
        h.apply_file(sys.argv[1],locations=True,idx='sparse_mem_array')
        for f in h.handles.values(): f.close()
        catalog={}
        for path in sorted(folder.iterdir()):
            data=gzip.compress(path.read_bytes(),compresslevel=6,mtime=0)
            (out/(path.name+'.gz')).write_bytes(data)
            catalog[path.name]=hashlib.sha256(data).hexdigest()
            path.unlink()
        (out/'index.json').write_text(json.dumps(catalog,separators=(',',':')))
        print(f'{h.ways} ways, {len(catalog)} regional files',flush=True)
