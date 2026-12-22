"""Local account management. No service requests are made here."""
import csv
import hashlib
import io
import json
import html

STATES = {'pending': 'Chưa xác nhận', 'confirmed': 'Đã xác nhận',
          'skipped': 'Tạm bỏ qua', 'error': 'Gặp lỗi'}


class ManagementStore:
    def setup_management(self):
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS account_details (
                username TEXT PRIMARY KEY REFERENCES accounts(username),
                state TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
                changed_at TEXT NOT NULL, confirmed_at TEXT);
            CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY, username TEXT NOT NULL,
                action TEXT NOT NULL, at TEXT NOT NULL,
                previous TEXT NOT NULL, following TEXT NOT NULL,
                undone INTEGER NOT NULL DEFAULT 0);
        ''')

    def managed_accounts(self):
        with self.guard:
            rows = [dict(r) for r in self.db.execute('''
                SELECT a.username, a.email, a.batch_id, a.status AS registration_status,
                       a.created_at, d.note, d.state, d.changed_at,
                       CASE WHEN d.state IS NULL THEN COALESCE(j.confirmed_at, m.marked_at)
                            WHEN d.state='confirmed' THEN d.confirmed_at END AS confirmed_at
                FROM accounts a LEFT JOIN account_details d USING(username)
                LEFT JOIN manual_wwm m USING(username)
                LEFT JOIN jianghu_confirmations j USING(username)
                ORDER BY a.rowid''')]
            for r in rows:
                r['state'] = r['state'] or ('confirmed' if r['confirmed_at'] else 'pending')
                if r['note'] is None:
                    r['note'] = self.clean_note(self.notes.get(r['username'], ''))
            return rows

    @staticmethod
    def clean_note(note):
        tags = {'WWM chưa xác nhận', 'WWM đã xác nhận', 'WWM tạm bỏ qua', 'WWM gặp lỗi',
                'WWM', 'Đã xác nhận màn hình tải sau Enter Jianghu'}
        return ' · '.join(x for x in note.split(' · ') if x not in tags and not x.startswith('WWM ID '))

    def adopt_managed_notes(self):
        from .core import utc_now
        # All ledger identities have already been checked by _adopt_document.
        with self.db:
            for row in self.db.execute('SELECT * FROM account_details').fetchall():
                if row['username'] not in self.notes:
                    continue
                note = self.clean_note(self.notes[row['username']])
                if note == row['note']:
                    continue
                before = {k: row[k] for k in ('state', 'note', 'confirmed_at')}
                after = dict(before, note=note)
                self.db.execute('UPDATE account_details SET note=?,changed_at=? WHERE username=?',
                                (note, utc_now(), row['username']))
                self.db.execute('INSERT INTO activity(username,action,at,previous,following) VALUES (?,?,?,?,?)',
                                (row['username'], 'Nhập ghi chú Markdown', utc_now(), json.dumps(before), json.dumps(after)))

    def change_wwm(self, username, state=None, note=None, action='Trạng thái WWM'):
        from .core import AppError, utc_now, cell
        if state is not None and state not in STATES:
            raise AppError('Trạng thái WWM không hợp lệ.')
        with self.guard, self.db:
            if self.demo:
                raise AppError('Chuyển về dữ liệu thật để quản lý WWM.')
            old = next((r for r in self.managed_accounts() if r['username'] == username), None)
            if not old or old['registration_status'] != 'completed':
                raise AppError('Chỉ quản lý WWM cho tài khoản đã đăng ký.')
            before = {k: old[k] for k in ('state', 'note', 'confirmed_at')}
            after = dict(before)
            if state is not None:
                after['state'] = state
                after['confirmed_at'] = (old['confirmed_at'] or utc_now()) if state == 'confirmed' else None
            if note is not None:
                if len(note) > 2000:
                    raise AppError('Ghi chú tối đa 2000 ký tự.')
                after['note'] = cell(note.strip())
            if before == after:
                return
            if self.digest() != self.expected_hash:
                raise AppError('accounts.md đã thay đổi bên ngoài. Đóng và mở lại để đối chiếu.')
            self.db.execute('INSERT OR REPLACE INTO account_details VALUES (?,?,?,?,?)',
                            (username, after['state'], after['note'], utc_now(), after['confirmed_at']))
            self.db.execute('INSERT INTO activity(username,action,at,previous,following) VALUES (?,?,?,?,?)',
                            (username, action, utc_now(), json.dumps(before), json.dumps(after)))
            self.sync_markdown()

    def undo_wwm(self, username=None):
        from .core import AppError, utc_now
        with self.guard, self.db:
            row = self.db.execute('SELECT * FROM activity WHERE undone=0' +
                                  (' AND username=?' if username else '') + ' ORDER BY id DESC LIMIT 1',
                                  (username,) if username else ()).fetchone()
            if not row:
                raise AppError('Không có thao tác để hoàn tác.')
            current = next(r for r in self.managed_accounts() if r['username'] == row['username'])
            if {k: current[k] for k in ('state', 'note', 'confirmed_at')} != json.loads(row['following']):
                raise AppError('Dữ liệu đã đổi. Không thể hoàn tác thao tác cũ.')
            if self.digest() != self.expected_hash:
                raise AppError('accounts.md đã thay đổi bên ngoài. Mở lại ứng dụng để đối chiếu.')
            before = json.loads(row['previous'])
            self.db.execute('INSERT OR REPLACE INTO account_details VALUES (?,?,?,?,?)',
                            (row['username'], before['state'], before['note'], utc_now(), before['confirmed_at']))
            self.db.execute('UPDATE activity SET undone=1 WHERE id=?', (row['id'],))
            self.sync_markdown()
            return row['username']

    def activities(self, limit=500):
        with self.guard:
            return [dict(r) for r in self.db.execute('SELECT id,username,action,at,undone FROM activity ORDER BY id DESC LIMIT ?', (limit,))]

    def all_batches(self):
        with self.guard:
            return [dict(r) for r in self.db.execute('''SELECT b.*, MIN(a.username) AS first_name,
                MAX(a.username) AS last_name, SUM(a.status='completed') AS done FROM batches b
                JOIN accounts a ON a.batch_id=b.id GROUP BY b.id ORDER BY b.created_at DESC''')]

    def delete_accounts(self, usernames):
        """Forget accounts locally, after a backup. Names already sent to NetEase stay reserved so they are not registered twice."""
        from .core import AppError
        from .storage import backup
        with self.guard:
            rows = [r for r in self.rows() if r['username'] in set(usernames)]
            if not rows:
                raise AppError('Chưa chọn tài khoản để xóa.')
            backup(self, 'before-delete')
            names = [(r['username'],) for r in rows]
            with self.db:
                for table in ('jianghu_confirmations', 'game_ids', 'manual_wwm', 'account_details', 'errors', 'activity', 'imported_names', 'accounts'):
                    self.db.executemany(f'DELETE FROM {table} WHERE username=?', names)
                self.db.executemany('INSERT INTO imported_names VALUES (?)',
                                    [(r['username'],) for r in rows if r['submitted'] or r['status'] == 'completed'])
                for batch in {r['batch_id'] for r in rows}:
                    left = self.rows(batch)
                    if not left:
                        self.db.execute('DELETE FROM batches WHERE id=?', (batch,))
                        continue
                    done = all(r['status'] == 'completed' for r in left)
                    self.db.execute("UPDATE batches SET count=?, status=CASE WHEN ? THEN 'completed' ELSE status END WHERE id=?", (len(left), done, batch))
                self.sync_markdown()
            for name, in names:
                self.notes.pop(name, None)
                for secret in ('session_' + name, self.password_key(name)):
                    (self.root / '.state' / f'{secret}.bin').unlink(missing_ok=True)
            return len(rows)

    def export_csv(self, path):
        from .core import atomic_write
        def safe(value):
            text = str(value or '')
            return "'" + text if text.lstrip().startswith(('=', '+', '-', '@')) else text
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        writer.writerow(['Tài khoản', 'Email', 'Đợt', 'Đăng ký', 'WWM', 'Xác nhận lúc', 'Ghi chú'])
        for row in self.managed_accounts():
            writer.writerow([safe(row[k]) for k in ('username', 'email', 'batch_id', 'registration_status')] +
                            [STATES[row['state']], safe(row['confirmed_at']), safe(html.unescape(row['note']))])
        atomic_write(path, output.getvalue().encode('utf-8-sig'))

    @staticmethod
    def password_key(username):
        return 'account_' + hashlib.sha256(username.encode()).hexdigest()

    def save_account_password(self, username, password):
        from .core import Secrets, AppError
        with self.guard:
            if not self.db.execute('SELECT 1 FROM accounts WHERE username=?', (username,)).fetchone():
                raise AppError('Không tìm thấy tài khoản.')
            Secrets(self.root).write(self.password_key(username), password)

    def account_password(self, username, fallback=''):
        from .core import Secrets
        return Secrets(self.root).read(self.password_key(username)) or fallback
