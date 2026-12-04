"""Build the next SEMAS quarterly edition from its public file download."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTAL = 'https://www.data.go.kr'
SOURCE = PORTAL + '/data/15083033/fileData.do'

def request(url, fields=None):
    body = urllib.parse.urlencode(fields).encode() if fields else None
    return urllib.request.urlopen(urllib.request.Request(url, data=body, headers={
        'User-Agent': 'Daedongyeojido-Atlas/1.0', 'Referer': SOURCE,
        'X-Requested-With': 'XMLHttpRequest', 'Accept': 'text/html,application/json,*/*',
    }), timeout=180)

def catalog():
    with request(SOURCE) as reply:
        html = reply.read().decode()
    edition = re.search(r'상가\(상권\)정보_(20\d{6})', html)
    button = re.search(r"fn_fileDataDown\('15083033',\s*'([^']+)',\s*'([^']*)',\s*'(\d+)'", html)
    if not edition or not button:
        raise ValueError('Official file information is missing')
    return edition[1], button.groups()

def download(button, path):
    detail, attachment, number = button
    with request(PORTAL+'/tcs/dss/selectFileDataDownload.do', {
        'publicDataPk':'15083033', 'publicDataDetailPk':detail, 'atchFileId':attachment,
        'fileDetailSn':number, 'publicDataTyCode':'PR0051',
    }) as reply:
        record = json.load(reply)
    if not record.get('status'):
        raise ValueError('Official download is unavailable')
    query = urllib.parse.urlencode({key:record[key] for key in ('atchFileId','fileDetailSn')})
    with request(PORTAL+'/cmm/cmm/fileDownload.do?'+query) as reply, path.open('wb') as target:
        while chunk := reply.read(1 << 20):
            target.write(chunk)

def publish_index(directory, edition):
    areas = json.loads((directory/'index.json').read_text())
    files = sorted(directory.glob('*.gz')) + [directory/'index.json']
    codes = {r[0] for r in areas}
    if (len(codes) != len(areas) or len(codes) < 220 or sum(r[4] for r in areas) < 1_000_000 or
        {p.name for p in files} != {code+'.gz' for code in codes} | {'street-index.gz','index.json'}):
        raise ValueError('Incomplete municipal files')
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    manifest = {'format':1,'edition':edition,'files':hashes}
    (ROOT/'v1'/'catalog.json').write_text(json.dumps(manifest, separators=(',',':'))+'\n')

def main():
    args = argparse.ArgumentParser()
    args.add_argument('--archive',type=Path)
    args.add_argument('--edition')
    options = args.parse_args()
    previous = ROOT/'v1'/'catalog.json'
    if options.archive:
        edition = options.edition
        if not edition or not re.fullmatch(r'20\d{6}',edition):
            raise ValueError('Supply --edition YYYYMMDD for the verified archive')
    else:
        edition, button = catalog()
    if previous.exists() and json.loads(previous.read_text())['edition'] >= edition:
        return
    with tempfile.TemporaryDirectory() as temp:
        archive = options.archive or Path(temp)/'source.zip'
        if not options.archive:
            download(button, archive)
        with zipfile.ZipFile(archive) as data:
            dates = {re.search(r'(20\d{4})\.csv$',name)[1] for name in data.namelist() if name.endswith('.csv')}
            if dates != {edition[:6]}:
                raise ValueError('CSV edition does not match official catalog')
        dest = ROOT/'v1'/edition
        subprocess.run([sys.executable,str(ROOT/'tools'/'pack_places.py'),str(archive),str(dest)],check=True)
        publish_index(dest,edition)

if __name__ == '__main__':
    main()
