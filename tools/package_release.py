"""Assemble browser resources; never put plaintext passwords in the release."""
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from netease_creator import __version__

release = ROOT / 'dist' / 'NetEaseAccountCreator'
release.mkdir(parents=True, exist_ok=True)
browser_target = release / 'browsers'
browser_target.mkdir(exist_ok=True)
for folder in (ROOT / '.browsers').iterdir():
    if folder.is_dir() and folder.name.startswith(('chromium-', 'ffmpeg-', 'winldd-')):
        shutil.copytree(folder, browser_target / folder.name, dirs_exist_ok=True)
shutil.copy2(ROOT / 'HUONG_DAN.md', release / 'HUONG_DAN.md')
shutil.copy2(ROOT / 'VALIDATION.md', release / 'VALIDATION.md')
exe = release / f'NetEaseAccountCreator-{__version__}.exe'
checksum = hashlib.sha256(exe.read_bytes()).hexdigest()
(release / 'SHA256.txt').write_text(f'{checksum}  {exe.name}\n', encoding='ascii')
print(json.dumps({'exe': str(exe), 'size_bytes': exe.stat().st_size, 'sha256': checksum}))
