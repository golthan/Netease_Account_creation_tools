from __future__ import annotations

import ctypes
import hashlib
import html
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone, timedelta
from pathlib import Path

from .management import ManagementStore

LOCAL_TZ = timezone(timedelta(hours=7))


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def local_time(value=None):
    dt = datetime.fromisoformat(value) if value else datetime.now(timezone.utc)
    return dt.astimezone(LOCAL_TZ).strftime('%Y-%m-%d %H:%M:%S')


def app_directory():
    return Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[1]


class AppError(Exception):
    """An intentionally user-safe error; never wrap raw server responses."""


class UserAction(AppError):
    pass


class Stopped(AppError):
    pass


def validate_prefix(prefix):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', prefix):
        raise AppError('Tiền tố dài 1–64 ký tự, bắt đầu bằng chữ cái Latin, chỉ dùng chữ không dấu, số và dấu _.')
    return prefix


def parse_range(start, count):
    if not re.fullmatch(r'[0-9]+', str(start)) or not re.fullmatch(r'[0-9]+', str(count)):
        raise AppError('Số bắt đầu và số lượng phải là số nguyên; không được để trống.')
    s, n = int(start), int(count)
    if n < 1:
        raise AppError('Số lượng phải lớn hơn 0.')
    if n > 100_000 or s + n - 1 > 9_223_372_036_854_775_807:
        raise AppError('Dải quá lớn. Mỗi đợt hỗ trợ tối đa 100.000 mục tiêu và chỉ số trong giới hạn 64 bit.')
    return s, n


def atomic_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f'.{path.name}.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(5):
            try:
                os.replace(name, path)
                break
            except PermissionError as exc:
                # Windows scanners or preview tools can briefly hold a file open.
                if os.name != 'nt' or getattr(exc, 'winerror', None) not in (5, 32, 33) or attempt == 4:
                    raise
                time.sleep(.05 * (2 ** attempt))
    finally:
        if os.path.exists(name):
            os.unlink(name)


class InstanceLock:
    def __init__(self, root: Path):
        (root / '.state').mkdir(parents=True, exist_ok=True)
        self.file = (root / '.state' / 'instance.lock').open('a+b')
        self.file.seek(0)
        self.file.write(b'0')
        self.file.flush()
        self.file.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise AppError('Đã có một chương trình khác đang sử dụng thư mục dữ liệu này.') from None

    def close(self):
        if not self.file.closed:
            self.file.close()


def protect(data: bytes, decrypt=False):
    if os.name != 'nt':
        raise AppError('Kho bí mật chỉ hỗ trợ Windows.')

    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_ubyte))]

    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    func = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not func(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise AppError('Không đọc/ghi được bí mật Windows. Hãy nhập lại mật khẩu trên tài khoản Windows này.')
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        ctypes.windll.kernel32.LocalFree(target.data)


class Secrets:
    def __init__(self, root):
        self.root = root / '.state'
        self.root.mkdir(parents=True, exist_ok=True)

    def write(self, name, value):
        atomic_write(self.root / f'{name}.bin', protect(value.encode('utf-8')))

    def read(self, name):
        path = self.root / f'{name}.bin'
        return protect(path.read_bytes(), True).decode('utf-8') if path.exists() else ''


class LogBuffer:
    def __init__(self, limit=5000):
        self.rows = deque(maxlen=limit)
        self.dropped = 0
        self.secrets = set()

    def redact(self, text):
        text = str(text)
        for secret in sorted(self.secrets, key=len, reverse=True):
            if secret:
                text = text.replace(secret, '[đã che]')
        text = re.sub(r'(?i)\b(password|otp|cookie|token|authorization)\s*[:=]\s*\S+', r'\1=[đã che]', text)
        return text

    def append(self, level, message, batch='', username='', step=''):
        if len(self.rows) == self.rows.maxlen:
            self.dropped += 1
        fields = [local_time(), f'[{level}]', f'[{batch}]' if batch else '', f'[{username}]' if username else '', f'[{step}]' if step else '', message]
        self.rows.append((level, self.redact(' '.join(x for x in fields if x))))

    def clear(self):
        self.rows.clear()
        self.dropped = 0


BEGIN = '<!-- NETEASE-ACCOUNTS:BEGIN -->'
END = '<!-- NETEASE-ACCOUNTS:END -->'
ISSUE_BEGIN = '<!-- NETEASE-ISSUES:BEGIN -->'
ISSUE_END = '<!-- NETEASE-ISSUES:END -->'


def cell(value):
    return str(value or '').replace('&', '&amp;').replace('|', '&#124;').replace('<', '&lt;').replace('>', '&gt;').replace('\r', ' ').replace('\n', ' ')


class Store(ManagementStore):
    """Durable reservations plus a single human-readable account ledger."""
    def __init__(self, root: Path, demo=False):
        self.root = root
        self.demo = demo
        self.guard = threading.RLock()
        self.path = root / 'accounts.md'
        (root / '.state').mkdir(parents=True, exist_ok=True)
        # Test both file creation and atomic replacement before touching a service.
        probe = root / '.state' / 'write-probe'
        atomic_write(probe, b'1')
        atomic_write(probe, b'2')
        probe.unlink()
        self.db = sqlite3.connect(root / '.state' / 'accounts.sqlite3', check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=FULL;
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS batches (
                id TEXT PRIMARY KEY, start INTEGER NOT NULL, count INTEGER NOT NULL,
                status TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS accounts (
                username TEXT PRIMARY KEY, sequence INTEGER NOT NULL,
                batch_id TEXT NOT NULL REFERENCES batches(id), email TEXT UNIQUE,
                status TEXT NOT NULL, step TEXT NOT NULL DEFAULT '',
                created_at TEXT, updated_at TEXT NOT NULL,
                error TEXT NOT NULL DEFAULT '', evidence TEXT NOT NULL DEFAULT '',
                submitted INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS imported_names (username TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS game_ids (
                username TEXT PRIMARY KEY REFERENCES accounts(username), game_id TEXT UNIQUE NOT NULL);
            CREATE TABLE IF NOT EXISTS jianghu_confirmations (
                username TEXT PRIMARY KEY REFERENCES game_ids(username), confirmed_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS manual_wwm (
                username TEXT PRIMARY KEY REFERENCES accounts(username), marked_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS errors (id INTEGER PRIMARY KEY, username TEXT,
                at TEXT NOT NULL, step TEXT NOT NULL, message TEXT NOT NULL);
        ''')
        self.setup_management()
        schema = self.db.execute("SELECT sql FROM sqlite_master WHERE name='accounts'").fetchone()[0]
        if 'sequence INTEGER UNIQUE' in schema:
            # Rebuild the legacy table atomically while preserving child references.
            self.db.execute('PRAGMA foreign_keys=OFF')
            try:
                with self.db:
                    self.db.execute('BEGIN IMMEDIATE')
                    self.db.execute(schema.replace('TABLE accounts', 'TABLE accounts_new', 1)
                                    .replace('sequence INTEGER UNIQUE', 'sequence INTEGER'))
                    self.db.execute('INSERT INTO accounts_new SELECT * FROM accounts')
                    self.db.execute('DROP TABLE accounts')
                    self.db.execute('ALTER TABLE accounts_new RENAME TO accounts')
                    if self.db.execute('PRAGMA foreign_key_check').fetchone():
                        raise AppError('Không thể chuyển dữ liệu cũ. Đã hoàn tác thay đổi.')
            finally:
                self.db.execute('PRAGMA foreign_keys=ON')
        with self.db:
            self.db.execute("UPDATE batches SET status='stopped' WHERE status='running'")
            self.db.execute("UPDATE accounts SET status='needs_review',error='Phiên trước bị ngắt. Cần đối chiếu trước khi tiếp tục.' WHERE status NOT IN ('planned','completed','needs_review','needs_user','failed','cancelled')")
        self.document = self.path.read_text(encoding='utf-8-sig') if self.path.exists() else ''
        self.expected_hash = self.digest()
        self.notes = {}
        self._adopt_document()
        self.adopt_managed_notes()
        if not self.demo:
            with self.db:
                self.db.executemany(
                    "INSERT OR IGNORE INTO manual_wwm SELECT username, ? FROM accounts WHERE username=? AND status='completed' AND NOT EXISTS (SELECT 1 FROM account_details d WHERE d.username=accounts.username)",
                    [(utc_now(), name) for name, note in self.notes.items()
                     if 'WWM đã xác nhận' in note.split(' · ')])
        self.sync_markdown()

    def digest(self):
        return hashlib.sha256(self.path.read_bytes()).hexdigest() if self.path.exists() else None

    def _adopt_document(self):
        text = self.document
        existing_names = set(re.findall(r'(?<!\w)botgolthan[0-9]+(?!\w)', text))
        existing_names.update(re.findall(r'(?m)^(?:\|\s*|- \*\*)?([A-Za-z][A-Za-z0-9_]*[0-9])(?=\s*\||\*\*|\s*$)', text))
        with self.db:
            for name in existing_names:
                if not self.db.execute('SELECT 1 FROM accounts WHERE username=?', (name,)).fetchone():
                    self.db.execute('INSERT OR IGNORE INTO imported_names VALUES (?)', (name,))
        if BEGIN in text:
            if any(text.count(marker) != 1 for marker in (BEGIN, END, ISSUE_BEGIN, ISSUE_END)):
                raise AppError('accounts.md có vùng quản lý không hợp lệ. Hãy kiểm tra file trước khi chạy.')
            section = text.split(BEGIN, 1)[1].split(END, 1)[0]
            for line in section.splitlines():
                if not line.startswith('| ') or line.startswith(('| Username |', '| --- ')):
                    continue
                parts = [p.strip() for p in line.strip().strip('|').split('|')]
                if len(parts) != 6:
                    raise AppError('Một dòng trong accounts.md bị sai định dạng; chương trình đã dừng để bảo toàn dữ liệu.')
                name, email, region, created, batch, note = parts
                if name in self.notes:
                    raise AppError('accounts.md chứa dòng trùng: ' + name)
                row = self.db.execute('SELECT * FROM accounts WHERE username=?', (name,)).fetchone()
                if row and (row['status'] != 'completed' or cell(row['email']) != email or region != 'Vietnam' or row['batch_id'] != batch or local_time(row['created_at']) != created):
                    raise AppError('accounts.md mâu thuẫn với tiến độ nội bộ: ' + name)
                self.notes[name] = note
            # Rows pasted from another ledger become managed accounts; any that cannot be adopted are kept verbatim.
            self.foreign_rows = [line for line in section.splitlines() if line.startswith('| ') and line.split('|')[1].strip() in self.notes and not self.db.execute('SELECT 1 FROM accounts WHERE username=?', (line.split('|')[1].strip(),)).fetchone()]
            self.foreign_rows = [line for line in self.foreign_rows if not self._adopt_row(line)]
        else:
            self.foreign_rows = []
            prefix = text.rstrip() + '\n\n' if text.strip() else '# Danh sách tài khoản NetEase\n\n'
            if self.demo:
                prefix = '# DỮ LIỆU MÔ PHỎNG — KHÔNG PHẢI TÀI KHOẢN THẬT\n\n' + prefix
            self.document = prefix + f'## Tài khoản đã hoàn tất\n\n{BEGIN}\n{END}\n\n## Đợt đang dừng / cần kiểm tra\n\n{ISSUE_BEGIN}\n{ISSUE_END}\n'

    def _adopt_row(self, line):
        """Add one completed ledger row to the database so it shows in the WWM list. False if it does not fit."""
        name, email, _region, created, batch, _note = [p.strip() for p in line.strip().strip('|').split('|')]
        number = re.search(r'([0-9]+)$', name)
        try:
            when = datetime.strptime(created, '%Y-%m-%d %H:%M:%S').replace(tzinfo=LOCAL_TZ).astimezone(timezone.utc).isoformat(timespec='seconds')
        except ValueError:
            return False
        email = html.unescape(email)
        with self.db:
            if not number or self.db.execute('SELECT 1 FROM accounts WHERE email=?', (email,)).fetchone():
                return False
            self.db.execute("INSERT OR IGNORE INTO batches VALUES (?,?,0,'completed',?)", (batch, int(number.group(1)), when))
            self.db.execute("UPDATE batches SET count=count+1 WHERE id=? AND status='completed'", (batch,))
            self.db.execute("INSERT INTO accounts (username,sequence,batch_id,email,status,step,created_at,updated_at,submitted) VALUES (?,?,?,?,'completed','Nhập từ accounts.md',?,?,1)",
                            (name, int(number.group(1)), batch, email, when, utc_now()))
        return True

    def sync_markdown(self):
        with self.guard:
            if self.digest() != self.expected_hash:
                raise AppError('accounts.md đã bị sửa ngoài chương trình. Đã dừng; mở lại ứng dụng để đối chiếu, không ghi đè file.')
            lines = ['| Username | Email | Vùng | Thời gian tạo | Mã đợt | Ghi chú |', '| --- | --- | --- | --- | --- | --- |']
            lines.extend(self.foreign_rows)
            for row in self.db.execute("SELECT * FROM accounts LEFT JOIN game_ids USING(username) LEFT JOIN jianghu_confirmations USING(username) LEFT JOIN manual_wwm USING(username) LEFT JOIN account_details USING(username) WHERE status='completed' ORDER BY sequence"):
                fields = [row['username'], cell(row['email']), 'Vietnam', local_time(row['created_at']), row['batch_id'],
                          row['note'] if row['note'] is not None else self.notes.get(row['username'], 'Mô phỏng' if self.demo else '')]
                pending = 'WWM chưa xác nhận'
                fields[-1] = ' · '.join(part for part in fields[-1].split(' · ') if part not in (pending, 'WWM đã xác nhận', 'WWM tạm bỏ qua', 'WWM gặp lỗi'))
                if row['game_id']:
                    tag = 'WWM ID ' + row['game_id']
                    if tag not in fields[-1].split(' · '):
                        fields[-1] = ' · '.join(filter(None, [fields[-1], tag]))
                if row['state'] is not None:
                    fields[-1] = ' · '.join(part for part in fields[-1].split(' · ')
                        if part not in ('WWM', 'Đã xác nhận màn hình tải sau Enter Jianghu'))
                    tag = {'confirmed': 'WWM đã xác nhận', 'pending': pending,
                           'skipped': 'WWM tạm bỏ qua', 'error': 'WWM gặp lỗi'}[row['state']]
                    fields[-1] = ' · '.join(filter(None, [fields[-1], tag]))
                elif row['confirmed_at']:
                    tag = 'WWM · Đã xác nhận màn hình tải sau Enter Jianghu'
                    if tag not in fields[-1]:
                        fields[-1] = ' · '.join(filter(None, [fields[-1], tag]))
                elif row['marked_at']:
                    fields[-1] = ' · '.join(filter(None, [fields[-1], 'WWM đã xác nhận']))
                elif not self.demo:
                    fields[-1] = ' · '.join(filter(None, [fields[-1], pending]))
                lines.append('| ' + ' | '.join(fields) + ' |')
            issues = []
            for row in self.db.execute("SELECT * FROM accounts WHERE status NOT IN ('planned','completed') ORDER BY sequence"):
                issues.append(f"- **{row['username']}** — {cell(row['status'])}; bước: {cell(row['step'])}; {cell(row['error'])}")
            document = self.document
            for begin, end, content in [(BEGIN, END, '\n'.join(lines)), (ISSUE_BEGIN, ISSUE_END, '\n'.join(issues) or 'Chưa có.')]:
                before, rest = document.split(begin, 1)
                _, after = rest.split(end, 1)
                document = before + begin + '\n' + content + '\n' + end + after
            # Recheck after rendering; an external edit must not be silently discarded.
            if self.digest() != self.expected_hash:
                raise AppError('accounts.md vừa thay đổi; đã dừng trước khi ghi.')
            atomic_write(self.path, document.encode('utf-8'))
            self.document = document
            self.expected_hash = self.digest()

    def reserve(self, start, count, prefix='botgolthan'):
        validate_prefix(prefix)
        start, count = parse_range(start, count)
        with self.guard:
            self.sync_markdown()
            names = [f'{prefix}{i}' for i in range(start, start + count)]
            occupied = {r[0].lower() for r in self.db.execute('SELECT username FROM accounts UNION SELECT username FROM imported_names')}
            conflicts = [name for name in names if name.lower() in occupied]
            if conflicts:
                raise AppError('Dải bị trùng: ' + ', '.join(conflicts[:10]))
            batch = uuid.uuid4().hex[:10]
            now = utc_now()
            with self.db:
                self.db.execute('INSERT INTO batches VALUES (?,?,?,?,?)', (batch, start, count, 'stopped', now))
                self.db.executemany('INSERT INTO accounts(username,sequence,batch_id,status,updated_at) VALUES (?,?,?,?,?)', [(name, start+i, batch, 'planned', now) for i, name in enumerate(names)])
            return batch

    def rows(self, batch=None):
        with self.guard:
            sql = 'SELECT * FROM accounts' + (' WHERE batch_id=?' if batch else '') + ' ORDER BY sequence'
            return [dict(r) for r in self.db.execute(sql, (batch,) if batch else ())]

    def unfinished(self):
        with self.guard:
            return [dict(r) for r in self.db.execute("""SELECT b.*, a.username AS first_name, z.username AS last_name
                FROM batches b JOIN accounts a ON a.batch_id=b.id AND a.sequence=b.start
                JOIN accounts z ON z.batch_id=b.id AND z.sequence=b.start+(b.count-1)
                WHERE b.status!='completed' ORDER BY b.created_at DESC""")]

    def set_batch(self, batch, status):
        with self.guard, self.db:
            self.db.execute('UPDATE batches SET status=? WHERE id=?', (status, batch))

    def update(self, username, **fields):
        allowed = {'email', 'status', 'step', 'error', 'evidence', 'submitted', 'created_at'}
        if not fields or not set(fields) <= allowed:
            raise ValueError('Unexpected account fields')
        fields['updated_at'] = utc_now()
        with self.guard, self.db:
            self.db.execute('UPDATE accounts SET ' + ','.join(f'{key}=?' for key in fields) + ' WHERE username=?', (*fields.values(), username))

    def record_error(self, name, step, message, status='needs_review'):
        with self.guard, self.db:
            self.db.execute('INSERT INTO errors(username,at,step,message) VALUES (?,?,?,?)', (name, utc_now(), step, message))
            self.db.execute('UPDATE accounts SET status=?,step=?,error=?,updated_at=? WHERE username=? AND status!=?', (status, step, message, utc_now(), name, 'completed'))

    def game_accounts(self):
        with self.guard:
            return list(self.db.execute("""SELECT a.username, game_id,
                CASE WHEN d.state IS NULL THEN COALESCE(j.confirmed_at, m.marked_at)
                     WHEN d.state='confirmed' THEN d.confirmed_at END AS confirmed_at
                FROM accounts a LEFT JOIN game_ids USING(username)
                LEFT JOIN jianghu_confirmations j USING(username)
                LEFT JOIN manual_wwm m USING(username)
                LEFT JOIN account_details d USING(username)
                WHERE status='completed' ORDER BY a.rowid"""))

    def confirm_wwm(self, username):
        self.change_wwm(username, 'confirmed', action='Xác nhận WWM')

    def record_game_id(self, username, game_id, *, seen_loading=False):
        if self.demo or not re.fullmatch('[0-9]{1,32}', game_id):
            raise AppError('ID game phải gồm 1 đến 32 chữ số và chỉ lưu trong chế độ thật.')
        with self.guard:
            if self.digest() != self.expected_hash:
                raise AppError('accounts.md đã thay đổi. Mở lại ứng dụng để đối chiếu.')
            with self.db:
                if not self.db.execute("SELECT 1 FROM accounts WHERE username=? AND status='completed'", (username,)).fetchone():
                    raise AppError('Chỉ lưu ID cho tài khoản đã hoàn tất.')
                existing = self.db.execute('SELECT * FROM game_ids WHERE username=? OR game_id=?', (username, game_id)).fetchone()
                if existing and (existing['username'] != username or existing['game_id'] != game_id):
                    raise AppError('Tài khoản hoặc ID đã được ghi nhận. Hãy đối chiếu trước khi lưu.')
                if not existing:
                    self.db.execute('INSERT INTO game_ids VALUES (?,?)', (username, game_id))
                if seen_loading:
                    self.db.execute('INSERT OR IGNORE INTO jianghu_confirmations VALUES (?,?)', (username, utc_now()))
            self.sync_markdown()

    def complete(self, username, evidence):
        if not evidence:
            raise AppError('Thiếu bằng chứng hoàn tất tài khoản.')
        self.update(username, status='completed', created_at=utc_now(), evidence=evidence, error='', step='Hoàn tất')
        self.sync_markdown()

    def suggested_start(self, prefix='botgolthan'):
        with self.guard:
            indices = [n for name, n in self.db.execute('SELECT username, sequence FROM accounts')
                       if name.lower() == prefix.lower() + str(n)]
            indices += [int(name[len(prefix):]) for name, in self.db.execute('SELECT username FROM imported_names')
                        if name.lower().startswith(prefix.lower()) and name[len(prefix):].isdigit()]
            return max(indices) + 1 if indices else 165

    def close(self):
        self.db.close()
