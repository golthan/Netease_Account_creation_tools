"""Package a versioned executable without copying any live user data."""
import hashlib
import shutil
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
release = ROOT / 'dist' / 'NetEaseAccountCreator'
sys.path.insert(0, str(ROOT))
from netease_creator import __version__
version = __version__
exe = release / f'NetEaseAccountCreator-{version}.exe'
digest = hashlib.sha256(exe.read_bytes()).hexdigest()
for name in ('HUONG_DAN.md', 'VALIDATION.md'):
    shutil.copy2(ROOT / name, release / name)
(release / f'SHA256-{version}.txt').write_text(f'{digest}  {exe.name}\n', encoding='ascii')
archive = ROOT / 'dist' / f'NetEaseAccountCreator-Windows-{version}.zip'
temporary = archive.with_suffix('.zip.part')
with ZipFile(temporary, 'w', ZIP_DEFLATED, compresslevel=4) as z:
    z.write(exe, 'NetEaseAccountCreator/NetEaseAccountCreator.exe')
    for name in ('HUONG_DAN.md', 'VALIDATION.md'):
        z.write(release / name, 'NetEaseAccountCreator/' + name)
    z.writestr('NetEaseAccountCreator/SHA256.txt', f'{digest}  NetEaseAccountCreator.exe\n')
    for path in (release / 'browsers').rglob('*'):
        if path.is_file():
            z.write(path, 'NetEaseAccountCreator/' + path.relative_to(release).as_posix())
with ZipFile(temporary) as z:
    assert z.testzip() is None
    assert not any('/.state/' in n or n.endswith('/accounts.md') for n in z.namelist())
temporary.replace(archive)
print('Patch archive verified:', archive)
