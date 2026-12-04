"""Pack the public SEMAS CSV snapshot as searchable municipality files (no API keys)."""
import argparse, csv, gzip, io, json, re, zipfile
from collections import defaultdict
from pathlib import Path

def varint(n):
    out = bytearray()
    while n >= 128:
        out.append((n & 127) | 128)
        n >>= 7
    out.append(n)
    return out

def strings(items):
    return varint(len(items)) + b''.join(varint(len(b))+b for b in (s.encode() for s in items))

def sorted_names(items):
    # Front-code adjacent shop names. Lengths use the same UTF-16 units as JS slice.
    shared, lengths, suffixes = bytearray(), bytearray(), bytearray()
    previous = ''
    for name in items:
        common = 0
        for a, b in zip(name, previous):
            if a != b: break
            common += 1
        suffix = name[common:].encode('utf-16le')
        shared += varint(len(name[:common].encode('utf-16le')) // 2)
        lengths += varint(len(suffix) // 2)
        suffixes += suffix
        previous = name
    return varint(len(items)) + shared + lengths + suffixes

def number(s):
    parts = re.fullmatch(r'(산)?(\d+)(?:-(\d+))?',s)
    if not parts: return None
    return (int(parts[2]) * 10000 + int(parts[3] or 0))*2 + bool(parts[1])

def deltas(values):
    out = bytearray()
    previous = 0
    for value in values:
        n = value - previous
        previous = value
        out += varint(n*2 if n>=0 else -2*n-1)
    return out

def pack(rows):
    addr_by_key, shops, coordinates = {}, defaultdict(set), {}
    for row in rows:
        road = row['도로명주소'].strip().rsplit(' ',1)
        parcel = row['지번주소'].strip().replace(' 산 ', ' 산').rsplit(' ',1)
        if len(road)!=2 or len(parcel)!=2: continue
        a,b = number(parcel[1]),number(road[1])
        if a is None or b is None: continue
        key=(parcel[0], a, road[0], b)
        x,y=round(float(row['경도'])*1e5),round(float(row['위도'])*1e5)
        if not (12400000<x<13200000 and 3290000<y<3870000):continue
        addr_by_key.setdefault(key,(x,y))
        name=(row['상호명']+' '+row['지점명']).strip()
        if name:
            shops[name,key].add(row['상권업종소분류코드'])
            coordinates.setdefault((name,key),(x,y))
    if not addr_by_key:return
    keys=sorted(addr_by_key)
    ids={k:i for i,k in enumerate(keys)}
    prefixes=sorted({k[i] for k in keys for i in [0,2]})
    labels={v:i for i,v in enumerate(prefixes)}
    cols=[(labels[k[0]], k[1], labels[k[2]], k[3], *addr_by_key[k]) for k in keys]
    out=bytearray([0,2])+strings(prefixes)+varint(len(keys))
    for col in zip(*cols):out+=deltas(col)
    ordered=sorted(shops)
    names=[name for name,key in ordered]
    out+=sorted_names(names)
    out+=deltas(ids[key] for name,key in ordered)
    classifications = [','.join(sorted(shops[key])) for key in ordered]
    catalog = sorted(set(classifications))
    codes = {value:i for i,value in enumerate(catalog)}
    out += strings(catalog)
    for value in classifications: out += varint(codes[value])
    # Most shops share the parcel coordinate. Keep sparse offsets for shops
    # that have their own entrance/position within the same building or lot.
    offsets = []
    for i, pair in enumerate(ordered):
        x, y = coordinates[pair]
        ax, ay = addr_by_key[pair[1]]
        if (x,y) != (ax,ay): offsets.append((i,x-ax,y-ay))
    out += varint(len(offsets))
    for column in zip(*offsets): out += deltas(column)
    x,y=zip(*addr_by_key.values(),*coordinates.values())
    return gzip.compress(out,compresslevel=9,mtime=0),[min(x),min(y),max(x),max(y)],len(keys),len(ordered),{s.split()[-1] for s in prefixes}

def pack_streets(index):
    groups=defaultdict(list)
    for token,codes in sorted(index.items()):groups[tuple(sorted(codes))].append(token)
    return gzip.compress(json.dumps(sorted(groups.items()),ensure_ascii=False,separators=(',',':')).encode(),compresslevel=9,mtime=0)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('zip');parser.add_argument('output',type=Path)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    manifest=[]
    street_index=defaultdict(list)
    with zipfile.ZipFile(args.zip) as z:
        for entry in z.namelist():
            if not entry.endswith('.csv'):continue
            groups=defaultdict(list)
            fields=['도로명주소','지번주소','경도','위도','상호명','지점명','상권업종소분류코드']
            for row in csv.DictReader(io.TextIOWrapper(z.open(entry),encoding='utf-8-sig')):
                key=(row['시군구코드'],row['시도명']+' '+row['시군구명'])
                groups[key].append({f:row[f] for f in fields})
            for (code,name),rows in groups.items():
                result=pack(rows)
                if not result:continue
                data,bounds,addresses,shops,tokens=result
                for token in tokens:street_index[token].append(code)
                (args.output/(code+'.gz')).write_bytes(data)
                manifest.append([code,name,bounds,addresses,shops])
            print(entry,flush=True)
    (args.output/'street-index.gz').write_bytes(pack_streets(street_index))
    (args.output/'index.json').write_text(json.dumps(manifest,ensure_ascii=False,separators=(',',':')))
    print('municipalities',len(manifest),'addresses',sum(r[3] for r in manifest),'shops',sum(r[4] for r in manifest),'bytes',sum(p.stat().st_size for p in args.output.glob('*')))
if __name__=='__main__':main()
