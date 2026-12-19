"""Publish allowlisted Windows assets using the existing Git credential helper.

Credentials remain in memory and are never logged. Run --inspect first.
"""
import argparse
import hashlib
import http.client
import json
import os
import re
import subprocess
import sys
import uuid
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
REPO = 'golthan/Netease_Account_creation_tools'
API = 'https://api.github.com/repos/' + REPO


class UploadConnection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        kwargs['blocksize'] = 1024 * 1024
        super().__init__(*args, **kwargs)


class UploadHandler(urllib.request.HTTPSHandler):
    def https_open(self, request):
        return self.do_open(UploadConnection, request, context=self._context)


def credential():
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if token:
        return token
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')
    result = subprocess.run(['git', 'credential', 'fill'], input='protocol=https\nhost=github.com\n\n',
                            text=True, capture_output=True, cwd=ROOT, env=env, timeout=30)
    fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    if result.returncode or not fields.get('password'):
        raise RuntimeError('GitHub authentication is unavailable in the existing Git credential helper.')
    return fields['password']


class GitHub:
    def __init__(self):
        self.token = credential()

    def request(self, path, method='GET', payload=None, content_type='application/json'):
        url = path if path.startswith('https://') else API + path
        if urllib.parse.urlsplit(url).hostname not in ('api.github.com', 'uploads.github.com'):
            raise RuntimeError('Unexpected API host')
        if method == 'GET':
            url += ('&' if '?' in url else '?') + '_verification=' + uuid.uuid4().hex
        data = json.dumps(payload).encode() if isinstance(payload, dict) else payload
        headers = {'Authorization': 'Bearer ' + self.token, 'Accept': 'application/vnd.github+json',
                   'X-GitHub-Api-Version': '2026-03-10', 'User-Agent': 'NetEase-release-publisher',
                   'Content-Type': content_type, 'Cache-Control': 'no-cache'}
        if hasattr(data, 'fileno'):
            headers['Content-Length'] = str(os.fstat(data.fileno()).st_size)
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.build_opener(UploadHandler()).open(request, timeout=600) as response:
                if response.status == 204:
                    return None
                return json.load(response)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f'GitHub API returned HTTP {exc.code} for {method} {urllib.parse.urlsplit(url).path}') from None

    def release(self, version, commit):
        old = tuple(map(int, version.split('.'))) < (0, 3, 6)
        tag = ('archive-v' if old else 'v') + version
        for release in self.request('/releases?per_page=100'):
            if release['tag_name'] == tag:
                return release
        body = (f'Windows binary archive for version {version}.\n\n'
                'The ZIP contains the executable, bundled browser, documentation and SHA256 file. '
                'It contains no account database or local user sessions.\n\n')
        if old:
            body += ('Historical source was not preserved. This archive tag points to the first retained source commit '
                     'and does not represent the exact source used to build this binary.\n')
        else:
            notes = ROOT / 'CHANGELOG.md'
            if notes.exists() and tuple(map(int, version.split('.'))) >= (0,4,1):
                body += notes.read_text(encoding='utf8').split('## ', 2)[1] if '## ' in notes.read_text(encoding='utf8') else ''
        return self.request('/releases', 'POST', {'tag_name': tag, 'target_commitish': commit,
                            'name': f'NetEase Account Creator {version}', 'body': body,
                            'draft': tuple(map(int,version.split('.'))) >= (0,4,1),
                            'prerelease': version in ('0.3.4', '0.3.5'),
                            'make_latest': 'false'})

    def upload(self, release, path, retry_incomplete=False):
        digest = hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()
        assets = self.request('/releases/' + str(release['id']) + '/assets?per_page=100')
        asset = next((a for a in assets if a['name'] == path.name), None)
        if (asset and retry_incomplete and asset['state'] == 'starter' and not asset.get('digest')
                and asset['size'] in (0, path.stat().st_size)):
            self.request('/releases/assets/'+str(asset['id']), 'DELETE')
            asset = None
        if asset:
            if asset['size'] != path.stat().st_size or asset.get('digest') != 'sha256:' + digest:
                raise RuntimeError('An existing asset has different contents. It will not be overwritten.')
        else:
            url = release['upload_url'].split('{')[0] + '?name=' + urllib.parse.quote(path.name)
            total = path.stat().st_size
            with path.open('rb') as stream:
                class Progress:
                    def __init__(self):
                        self.sent, self.bucket = 0, 0
                    def fileno(self):
                        return stream.fileno()
                    def read(self, size=-1):
                        block = stream.read(size)
                        self.sent += len(block)
                        bucket = self.sent * 4 // max(1, total)
                        if bucket > self.bucket:
                            self.bucket = bucket
                            print(path.name, str(min(100, bucket*25))+'%', flush=True)
                        return block
                asset = self.request(url, 'POST', Progress(), 'application/octet-stream')
        if asset['state'] != 'uploaded' or asset.get('digest') != 'sha256:' + digest:
            raise RuntimeError('Uploaded asset checksum could not be verified.')
        return {'name': path.name, 'sha256': digest, 'size': path.stat().st_size,
                'url': asset['browser_download_url'], 'asset_id': asset['id']}


def check_archive(path):
    with ZipFile(path) as z:
        for name in z.namelist():
            lower = name.lower()
            if any(p in lower.split('/') for p in ('.state', '.demo', 'backups')) or lower.endswith(('accounts.md', '.sqlite3', '.log', '.env')):
                raise RuntimeError('Private data found in archive ' + path.name)
        if not any(n.endswith('NetEaseAccountCreator.exe') for n in z.namelist()):
            raise RuntimeError('Executable missing from archive')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--inspect', action='store_true')
    parser.add_argument('--archives', action='store_true')
    parser.add_argument('--version')
    parser.add_argument('--retry-incomplete', action='store_true')
    args = parser.parse_args()
    api = GitHub()
    if args.inspect:
        repo = api.request('')
        print(json.dumps({'repo': repo['full_name'], 'private': repo['private'],
                          'push': repo.get('permissions', {}).get('push'),
                          'releases': [r['tag_name'] for r in api.request('/releases?per_page=100')]}))
        return
    paths = sorted((ROOT/'dist').glob('NetEaseAccountCreator-Windows-*.zip'))
    if args.version:
        paths = [p for p in paths if p.name.endswith('-'+args.version+'.zip')]
    elif args.archives:
        paths = [p for p in paths if tuple(map(int,re.search(r'(\d+\.\d+\.\d+)\.zip$',p.name)[1].split('.'))) <= (0,3,6)]
    else:
        parser.error('Choose --inspect, --archives or --version')
    records_path = ROOT/'.inspection'/('release-records'+('-'+args.version if args.version else '')+'.json')
    records = json.loads(records_path.read_text()) if records_path.exists() else {}
    for path in paths:
        check_archive(path)
        version = re.search(r'(\d+\.\d+\.\d+)\.zip$',path.name)[1]
        ref = '31de718' if tuple(map(int,version.split('.'))) < (0,3,6) else ('v0.3.6' if version=='0.3.6' else 'HEAD')
        commit = subprocess.check_output(['git','rev-parse',ref+'^{commit}'],cwd=ROOT,text=True).strip()
        release = api.release(version,commit)
        checksum = path.with_suffix('.sha256.txt')
        digest = hashlib.file_digest(path.open('rb'),'sha256').hexdigest()
        checksum.write_text(digest+'  '+path.name+'\n',encoding='ascii')
        records[version] = {'release': release['html_url'], 'assets': []}
        for asset in (path,checksum):
            print('Uploading',asset.name,flush=True)
            records[version]['assets'].append(api.upload(release,asset,args.retry_incomplete))
        if release['draft']:
            release = api.request('/releases/'+str(release['id']), 'PATCH', {'draft':False,'make_latest':'true'})
            records[version]['release'] = release['html_url']
        published_assets = {a['id']: a for a in api.request('/releases/'+str(release['id'])+'/assets?per_page=100')}
        for entry in records[version]['assets']:
            entry['url'] = published_assets[entry['asset_id']]['browser_download_url']
        records_path.parent.mkdir(exist_ok=True)
        records_path.write_text(json.dumps(records,indent=2),encoding='utf8')
        print('Verified',release['html_url'],flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(type(exc).__name__ + ': ' + str(exc),file=sys.stderr)
        raise SystemExit(1)
