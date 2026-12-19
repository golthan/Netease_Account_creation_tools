"""Assemble browser resources; never put plaintext passwords in the release."""
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from netease_creator.core import Secrets

release = ROOT / 'dist' / 'NetEaseAccountCreator'
release.mkdir(parents=True, exist_ok=True)
browser_target = release / 'browsers'
browser_target.mkdir(exist_ok=True)
for folder in (ROOT / '.browsers').iterdir():
    if folder.is_dir() and folder.name.startswith(('chromium-', 'ffmpeg-', 'winldd-')):
        shutil.copytree(folder, browser_target / folder.name, dirs_exist_ok=True)
shutil.copy2(ROOT / 'HUONG_DAN.md', release / 'HUONG_DAN.md')
shutil.copy2(ROOT / 'VALIDATION.md', release / 'VALIDATION.md')
# Seed only on the build machine's Windows user. Other users enter their password once.
spec = (ROOT / 'NETEASE_ACCOUNT_AUTOMATION_SPEC.md').read_text(encoding='utf-8')
match = re.search(r'\| Mật khẩu dùng chung theo yêu cầu \| `([^`]+)`', spec)
if match and not (release / '.state' / 'password.bin').exists():
    try:
        Secrets(release).write('password', match.group(1))
        print('Saved requested password using Windows DPAPI.')
    except Exception:
        print('Password not seeded: enter it once in the application on the target Windows user.')
exe = release / 'NetEaseAccountCreator.exe'
checksum = hashlib.sha256(exe.read_bytes()).hexdigest()
(release / 'SHA256.txt').write_text(f'{checksum}  {exe.name}\n', encoding='ascii')
print(json.dumps({'exe': str(exe), 'size_bytes': exe.stat().st_size, 'sha256': checksum}))
