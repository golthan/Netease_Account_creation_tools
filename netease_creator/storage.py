"""Preferences and verified, local backup archives."""
import json
import re
import shutil
import sqlite3
import tempfile
import uuid
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, BadZipFile

from .core import AppError, atomic_write, utc_now

DEFAULTS = {'launcher': r'E:\WWMclient\wwm\Win32\deploy\launcher.exe',
            'geometry': '1180x900', 'tab': 0, 'topmost': False, 'sound': False,
            'auto_backup': True, 'prefix': 'botgolthan', 'auto_game': False, 'mail_site': 'mailtemp.vn',
            'sort_by_number': False}


def preferences(root):
    path = root / '.state' / 'preferences.json'
    try:
        saved = json.loads(path.read_text(encoding='utf8'))
        result = dict(DEFAULTS)
        for k, default in DEFAULTS.items():
            if isinstance(saved.get(k), type(default)):
                result[k] = saved[k]
        if not re.fullmatch(r'\d{3,4}x\d{3,4}(?:[+-]\d+){0,2}', result['geometry']):
            result['geometry'] = DEFAULTS['geometry']
        result['tab'] = max(0, min(3, result['tab']))
        return result
    except (OSError, ValueError, TypeError):
        return dict(DEFAULTS)


def save_preferences(root, values):
    atomic_write(root / '.state' / 'preferences.json', json.dumps(values, ensure_ascii=False).encode('utf8'))


def backup(store, reason='manual'):
    folder = store.root / 'backups'
    folder.mkdir(exist_ok=True)
    target = folder / ('backup-' + utc_now().replace(':', '').replace('+', '_') + '-' + uuid.uuid4().hex[:6] + '.zip')
    part = target.with_suffix('.zip.part')
    with store.guard:
        if store.digest() != store.expected_hash:
            raise AppError('accounts.md đã thay đổi. Mở lại ứng dụng trước khi sao lưu.')
        if store.db.in_transaction:
            raise AppError('Đang ghi dữ liệu. Hãy thử sao lưu lại sau.')
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            snapshot = Path(temp) / 'accounts.sqlite3'
            db = sqlite3.connect(snapshot)
            try:
                store.db.backup(db)
            finally:
                db.close()
            try:
                with ZipFile(part, 'w', ZIP_DEFLATED) as z:
                    z.write(snapshot, '.state/accounts.sqlite3')
                    z.write(store.path, 'accounts.md')
                    for p in (store.root / '.state').glob('*.bin'):
                        z.write(p, '.state/' + p.name)
                    prefs = store.root / '.state/preferences.json'
                    if prefs.exists():
                        z.write(prefs, '.state/preferences.json')
                    z.writestr('manifest.json', json.dumps({'format': 1, 'created_at': utc_now(), 'reason': reason}))
                with ZipFile(part) as z:
                    if z.testzip():
                        raise AppError('Không xác minh được bản sao lưu.')
                part.replace(target)
            finally:
                if part.exists():
                    part.unlink()
    # Retain the newest ten archives produced by this application.
    for old in sorted(folder.glob('backup-*.zip'), key=lambda p: p.stat().st_mtime, reverse=True)[10:]:
        old.unlink()
    return target


def validate_backup(archive, destination):
    """Read only known members. Never extract paths supplied by an archive."""
    destination.mkdir(parents=True, exist_ok=True)
    try:
        with ZipFile(archive) as z:
            names = z.namelist()
            if len(names) != len(set(names)) or len(names) > 20000:
                raise AppError('Bản sao lưu có mục trùng hoặc quá nhiều tệp.')
            if sum(i.file_size for i in z.infolist()) > 512 * 1024 * 1024:
                raise AppError('Bản sao lưu vượt quá dung lượng hỗ trợ.')
            if not {'manifest.json', 'accounts.md', '.state/accounts.sqlite3'} <= set(names):
                raise AppError('Bản sao lưu thiếu dữ liệu bắt buộc.')
            if json.loads(z.read('manifest.json')).get('format') != 1:
                raise AppError('Định dạng sao lưu chưa được hỗ trợ.')
            for name in names:
                allowed = name in ('accounts.md', '.state/accounts.sqlite3', '.state/preferences.json')
                allowed |= bool(re.fullmatch(r'\.state/[A-Za-z0-9_\-]+\.bin', name))
                if allowed:
                    atomic_write(destination / name, z.read(name))
                elif name != 'manifest.json':
                    raise AppError('Bản sao lưu chứa tệp không được hỗ trợ.')
        db = sqlite3.connect(destination / '.state/accounts.sqlite3')
        try:
            if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok' or db.execute('PRAGMA foreign_key_check').fetchone():
                raise AppError('Cơ sở dữ liệu sao lưu bị lỗi.')
            required = {'accounts', 'batches', 'manual_wwm', 'game_ids', 'jianghu_confirmations'}
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not required <= tables:
                raise AppError('Bản sao lưu thiếu bảng dữ liệu.')
        finally:
            db.close()
        # Verify that the ledger and database agree, using an isolated copy.
        from .core import Store
        clone = Store(destination)
        clone.close()
    except (BadZipFile, ValueError, KeyError, sqlite3.Error, UnicodeError) as exc:
        raise AppError('Bản sao lưu không hợp lệ. Dữ liệu hiện tại được giữ nguyên.') from exc


def apply_restore(root, staged):
    """Called only after the worker and DB close, with the instance lock held.

    The staged snapshot is retained until installation finishes. Startup can
    replay the operation after an interruption.
    """
    request = root / '.state/restore-pending.json'
    atomic_write(request, json.dumps({'stage': staged.name}).encode())
    finish_restore(root)


def finish_restore(root):
    request = root / '.state/restore-pending.json'
    if not request.exists():
        return
    data = json.loads(request.read_text())
    name = data.get('stage', '')
    if not re.fullmatch(r'restore-[a-f0-9]{32}', name):
        raise AppError('Yêu cầu khôi phục không hợp lệ.')
    stage = root / '.state' / name
    if not (stage / '.state/accounts.sqlite3').is_file():
        raise AppError('Thiếu dữ liệu khôi phục. Giữ nguyên thư mục .state để kiểm tra.')
    for suffix in ('-wal', '-shm'):
        path = root / ('.state/accounts.sqlite3' + suffix)
        if path.exists():
            path.unlink()
    atomic_write(root / '.state/accounts.sqlite3', (stage / '.state/accounts.sqlite3').read_bytes())
    atomic_write(root / 'accounts.md', (stage / 'accounts.md').read_bytes())
    restored = {p.name for p in (stage / '.state').glob('*.bin')}
    for path in (root / '.state').glob('*.bin'):
        if path.name not in restored:
            path.unlink()
    for path in (stage / '.state').iterdir():
        if path.suffix == '.bin' or path.name == 'preferences.json':
            atomic_write(root / '.state' / path.name, path.read_bytes())
    request.unlink()
    # Keep the staging files for recovery until the next successful startup.


def cleanup_restore_stages(root):
    state = (root / '.state').resolve()
    if (state / 'restore-pending.json').exists():
        return
    for candidate in state.glob('restore-*'):
        if (re.fullmatch(r'restore-[a-f0-9]{32}', candidate.name) and candidate.is_dir()
                and not candidate.is_symlink() and candidate.resolve().parent == state):
            try:
                shutil.rmtree(candidate)
            except OSError:
                pass
