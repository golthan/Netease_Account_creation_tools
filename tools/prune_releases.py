"""Remove only local legacy assets already verified on GitHub Releases.

Dry-run by default. Keep the current EXE/ZIP, browser runtime and v0.3.6 EXE.
"""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
import psutil

from github_releases import GitHub, ROOT
import sys
sys.path.insert(0, str(ROOT))
from netease_creator import __version__


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    api = GitHub()
    records = {}
    for p in (ROOT/'.inspection').glob('release-records*.json'):
        records.update(json.loads(p.read_text(encoding='utf8')))
    targets = []
    running_names = {(p.info['name'] or '').lower() for p in psutil.process_iter(['name'])}
    dist, release_dir = (ROOT/'dist').resolve(), (ROOT/'dist/NetEaseAccountCreator').resolve()
    releases = api.request('/releases?per_page=100')
    for version, record in records.items():
        if tuple(map(int, version.split('.'))) >= tuple(map(int, __version__.split('.'))):
            continue
        remote = next((r for r in releases if r['html_url']==record['release']),None)
        if not remote:
            raise RuntimeError('A required release is missing')
        asset = next(a for a in record['assets'] if a['name'].endswith('.zip'))
        path = dist/asset['name']
        if not path.is_file():
            continue
        remote_asset = next((a for a in remote['assets'] if a['name']==path.name),None)
        if not remote_asset or remote_asset['state']!='uploaded' or remote_asset.get('digest')!='sha256:'+sha(path):
            raise RuntimeError('Remote checksum does not match '+path.name)
        if path.resolve().parent != dist:
            raise RuntimeError('Unexpected cleanup path')
        with ZipFile(path) as z:
            exe_name = next(n for n in z.namelist() if n.endswith('/NetEaseAccountCreator.exe'))
            with z.open(exe_name) as f:
                expected = hashlib.file_digest(f,'sha256').hexdigest()
        if version != '0.3.6':
            local_exe = release_dir/('NetEaseAccountCreator.exe' if version=='0.1.1' else f'NetEaseAccountCreator-{version}.exe')
            if (local_exe.is_file() and local_exe.resolve().parent==release_dir
                    and local_exe.name.lower() not in running_names and sha(local_exe)==expected):
                targets.append(local_exe)
        targets.append(path)
    total = sum(p.stat().st_size for p in targets)
    print(json.dumps({'files':len(targets),'bytes':total,'gib':round(total/1024**3,2),'apply':args.apply}))
    if args.apply:
        audit=[]
        for path in targets:
            audit.append({'path':path.relative_to(ROOT).as_posix(),'sha256':sha(path),'bytes':path.stat().st_size})
            path.unlink()
        (ROOT/'.inspection/pruned-releases.json').write_text(json.dumps(audit,indent=2))
        print('Verified legacy assets removed. Current version, fallback executable and all account data retained.')


if __name__=='__main__':
    main()
