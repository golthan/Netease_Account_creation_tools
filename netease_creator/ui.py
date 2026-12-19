from __future__ import annotations

import os
import time
from . import game_windows as game
import queue
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

from .core import AppError, InstanceLock, LogBuffer, Secrets, Store, app_directory, parse_range, local_time
from .runner import Runner
from .core import validate_prefix
from . import __version__

LEVELS = {'Tất cả': None, 'Thông tin': 'THÔNG TIN', 'Thành công': 'THÀNH CÔNG', 'Cảnh báo': 'CẢNH BÁO', 'Lỗi': 'LỖI'}
STATUSES = {'planned': 'Chưa chạy', 'email_ready': 'Đã lấy email', 'registering': 'Đang đăng ký', 'waiting_email': 'Chờ mã', 'completed': 'Hoàn tất', 'needs_user': 'Chờ xử lý', 'needs_review': 'Cần đối chiếu', 'failed': 'Lỗi', 'cancelled': 'Đã dừng'}


class Application:
    def __init__(self, root: tk.Tk, directory=None, smoke=False):
        self.root = root
        self.directory = Path(directory or app_directory())
        self.events = queue.Queue()
        self.logs = LogBuffer()
        self.store = self.runner = self.lock = None
        self.batch = ''
        self.shutting_down = False
        self.mode_changing = False
        self.smoke = smoke
        self.root.title(f'NetEase Account Creator — {__version__}')
        self.root.geometry('1180x860')
        self.root.minsize(980, 720)
        self.root.configure(bg='#f2f5fa')
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        self.launch_timer = None
        self.launch_status = tk.StringVar()
        self.copy_status = tk.StringVar()
        self.clip = game.ManualClipboard(root, self.copy_status)
        self.build_ui()
        self.open_store(False)
        self.load_password()
        self.root.after(100, self.poll)

    def build_ui(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', font=('Segoe UI', 10))
        style.configure('TFrame', background='#f2f5fa')
        style.configure('TLabel', background='#f2f5fa', foreground='#17243b')
        style.configure('TButton', padding=(12, 7))
        style.configure('Accent.TButton', background='#225ad6', foreground='white')
        style.configure('Treeview', rowheight=29, font=('Segoe UI', 10))
        style.configure('Treeview.Heading', font=('Segoe UI Semibold', 10), padding=7)
        outer = ttk.Frame(self.root, padding=20)
        outer.pack(fill='both', expand=True)
        heading = ttk.Frame(outer)
        heading.pack(fill='x')
        ttk.Label(heading, text='NetEase Account Creator', font=('Segoe UI Semibold', 23)).pack(side='left')
        self.mode = tk.BooleanVar(value=False)
        self.mode_check = ttk.Checkbutton(heading, text='Mô phỏng (không tạo tài khoản)', variable=self.mode, command=self.change_mode)
        self.mode_check.pack(side='right')
        self.mode_label = ttk.Label(outer, text='Đăng ký thật • Vietnam • Dừng ngay khi có lỗi', foreground='#546078')
        self.mode_label.pack(anchor='w', pady=(2, 14))

        style.configure('TNotebook.Tab', padding=(20, 9), font=('Segoe UI Semibold', 11))
        style.map('TNotebook.Tab', background=[('selected', '#225ad6')], foreground=[('selected', 'white')])
        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill='both', expand=True)
        outer = ttk.Frame(self.tabs, padding=8)
        self.game_tab = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(outer, text='Lập tài khoản')
        self.tabs.add(self.game_tab, text='Where Winds Meet')
        self.tabs.bind('<<NotebookTabChanged>>', self.tab_changed)
        self.prefix = tk.StringVar(value='botgolthan')
        config = ttk.LabelFrame(outer, text=' Cấu hình đợt ', padding=12)
        config.pack(fill='x')
        self.start = tk.StringVar(value='165')
        self.count = tk.StringVar(value='1')
        self.password = tk.StringVar()
        self.show_password = tk.BooleanVar()
        self.accepted = tk.BooleanVar()
        self.inputs = []
        for col, label, var, width in [(0, 'Số bắt đầu', self.start, 16), (1, 'Số lượng', self.count, 12), (2, 'Mật khẩu dùng chung', self.password, 26)]:
            box = ttk.Frame(config)
            box.grid(row=0, column=col+1, sticky='w', padx=(0, 16))
            ttk.Label(box, text=label).pack(anchor='w')
            entry = ttk.Entry(box, textvariable=var, width=width, show='•' if col == 2 else '')
            entry.pack(pady=(4, 0))
            self.inputs.append(entry)
        box = ttk.Frame(config)
        box.grid(row=0, column=0, sticky='w', padx=(0, 16))
        ttk.Label(box, text='Tiền tố').pack(anchor='w')
        self.inputs.append(ttk.Entry(box, textvariable=self.prefix, width=16))
        self.inputs[-1].pack(pady=(4, 0))
        ttk.Checkbutton(config, text='Hiện mật khẩu', variable=self.show_password, command=lambda: self.inputs[2].configure(show='' if self.show_password.get() else '•')).grid(row=0, column=4, sticky='w')
        self.range_label = ttk.Label(config, foreground='#225ad6')
        self.range_label.grid(row=1, column=0, columnspan=4, sticky='w', pady=(10, 0))
        self.terms = ttk.Checkbutton(config, text='Tôi đã đọc và chấp nhận điều khoản / quyền riêng tư của NetEase cho đợt này.', variable=self.accepted)
        self.terms.grid(row=2, column=0, columnspan=4, sticky='w', pady=(6, 0))
        self.start.trace_add('write', self.update_range)
        self.prefix.trace_add('write', self.update_range)
        self.count.trace_add('write', self.update_range)
        self.update_range()

        bar = ttk.Frame(outer)
        bar.pack(fill='x', pady=12)
        self.buttons = {}
        for title, command in [('Bắt đầu', self.begin), ('Tạm dừng', self.pause), ('Tiếp tục', self.resume), ('Dừng', self.pause), ('Đối chiếu', self.reconcile)]:
            button = ttk.Button(bar, text=title, command=command, style='Accent.TButton' if title == 'Bắt đầu' else 'TButton')
            button.pack(side='left', padx=(0, 6))
            self.buttons[title] = button
        ttk.Button(bar, text='Mở accounts.md', command=lambda: self.open_path(self.store.path)).pack(side='right')
        ttk.Button(bar, text='Mở thư mục', command=lambda: self.open_path(self.store.root)).pack(side='right', padx=6)
        self.path_label = ttk.Label(outer, text='', foreground='#546078')
        self.path_label.pack(anchor='w')
        batch_row = ttk.Frame(outer)
        batch_row.pack(fill='x', pady=(5, 0))
        ttk.Label(batch_row, text='Đợt chưa hoàn tất:').pack(side='left')
        self.batch_choice = tk.StringVar()
        self.batch_picker = ttk.Combobox(batch_row, textvariable=self.batch_choice, state='readonly', width=62)
        self.batch_picker.pack(side='left', padx=8)
        self.batch_picker.bind('<<ComboboxSelected>>', self.select_batch)
        self.auto_game = tk.BooleanVar()
        self.game_check = ttk.Checkbutton(batch_row, text='Mở game khi xong đợt', variable=self.auto_game)
        self.game_check.pack(side='right', padx=6)
        progress_row = ttk.Frame(outer)
        progress_row.pack(fill='x', pady=(8, 6))
        self.progress_label = ttk.Label(progress_row, text='Sẵn sàng', font=('Segoe UI Semibold', 11))
        self.progress_label.pack(side='left')
        self.progress = ttk.Progressbar(progress_row, length=260, mode='determinate')
        self.progress.pack(side='right')
        self.error_label = ttk.Label(outer, text='', foreground='#b42318', wraplength=1090)
        self.error_label.pack(fill='x', pady=(0, 6))

        panes = ttk.Panedwindow(outer, orient='vertical')
        panes.pack(fill='both', expand=True)
        table_frame = ttk.Frame(panes)
        panes.add(table_frame, weight=2)
        self.table = ttk.Treeview(table_frame, columns=('username', 'email', 'status', 'step'), show='headings', height=6)
        for key, title, width in [('username', 'Username', 165), ('email', 'Email', 275), ('status', 'Trạng thái', 130), ('step', 'Bước / thông báo', 420)]:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=100)
        scroll = ttk.Scrollbar(table_frame, orient='vertical', command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        self.table.tag_configure('completed', foreground='#087c55')
        self.table.tag_configure('needs_review', foreground='#b42318')
        self.table.tag_configure('needs_user', foreground='#a35e00')

        log_frame = ttk.LabelFrame(panes, text=' Nhật ký chạy ', padding=8)
        panes.add(log_frame, weight=3)
        logbar = ttk.Frame(log_frame)
        logbar.pack(fill='x', pady=(0, 8))
        self.filter = tk.StringVar(value='Tất cả')
        choose = ttk.Combobox(logbar, textvariable=self.filter, values=list(LEVELS), state='readonly', width=14)
        choose.pack(side='left')
        choose.bind('<<ComboboxSelected>>', lambda e: self.render_logs())
        ttk.Button(logbar, text='Sao chép log', command=self.copy_logs).pack(side='left', padx=6)
        ttk.Button(logbar, text='Xóa hiển thị', command=self.clear_logs).pack(side='left')
        self.auto_scroll = tk.BooleanVar(value=True)
        ttk.Checkbutton(logbar, text='Tự cuộn', variable=self.auto_scroll, command=self.scroll_latest).pack(side='right')
        self.log_counter = ttk.Label(logbar, text='0 dòng')
        self.log_counter.pack(side='right', padx=10)
        log_body = ttk.Frame(log_frame)
        log_body.pack(fill='both', expand=True)
        self.log_text = tk.Text(log_body, wrap='word', font=('Consolas', 10), bg='#101b2d', fg='#dce6f8', insertbackground='white', relief='flat', padx=12, pady=10, height=9, state='disabled')
        logscroll = ttk.Scrollbar(log_body, orient='vertical', command=self.log_scroll)
        self.log_text.configure(yscrollcommand=logscroll.set)
        self.log_text.pack(side='left', fill='both', expand=True)
        logscroll.pack(side='right', fill='y')
        self.log_text.bind('<MouseWheel>', self.on_log_wheel)
        for name, color in [('THÔNG TIN', '#dce6f8'), ('THÀNH CÔNG', '#6ee7b7'), ('CẢNH BÁO', '#fcd34d'), ('LỖI', '#fda4af')]:
            self.log_text.tag_configure(name, foreground=color)

    def open_store(self, demo):
        directory = self.directory / '.demo' if demo else self.directory
        self.lock = InstanceLock(directory)
        try:
            self.store = Store(directory, demo=demo)
        except Exception:
            self.lock.close()
            raise
        self.runner = Runner(self.store, self.events)
        self.start.set(str(self.store.suggested_start(self.prefix.get())))
        unfinished = self.store.unfinished()
        self.batch = unfinished[0]['id'] if unfinished else ''
        self.path_label.configure(text=f'Kết quả: {self.store.path}')
        self.mode_label.configure(text='MÔ PHỎNG — không tạo tài khoản thật; dữ liệu lưu riêng trong .demo' if demo else 'Đăng ký thật • Vietnam • Dừng ngay khi có lỗi')
        self.logs.append('CẢNH BÁO' if unfinished else 'THÔNG TIN', 'Có đợt chưa hoàn tất. Chương trình đang dừng; chọn Tiếp tục hoặc đối chiếu.' if unfinished else 'Sẵn sàng. Chọn số bắt đầu và số lượng để chạy.')
        self.refresh()
        self.render_logs()
        self.set_busy(False)

    def load_password(self):
        try:
            password = Secrets(self.directory).read('password')
            self.password.set(password)
            if password:
                self.logs.secrets.add(password)
        except AppError as exc:
            self.error_label.configure(text=str(exc))

    def update_range(self, *_):
        try:
            start, count = parse_range(self.start.get(), self.count.get())
            prefix = validate_prefix(self.prefix.get())
            self.range_label.configure(text=f'{prefix}{start}  →  {prefix}{start + count - 1}   •   {count:,} tài khoản   •   Vietnam')
        except AppError as exc:
            self.range_label.configure(text=str(exc))

    def prepare(self):
        if not self.mode.get() and not self.accepted.get():
            raise AppError('Cần chọn ô chấp nhận điều khoản NetEase trước khi bắt đầu đợt.')
        password = self.password.get()
        if not self.mode.get() and not password:
            raise AppError('Hãy nhập mật khẩu dùng chung. Mật khẩu được bảo vệ bằng tài khoản Windows hiện tại.')
        if password:
            self.logs.secrets.add(password)
            Secrets(self.directory).write('password', password)
        self.error_label.configure(text='')
        return password

    def begin(self):
        try:
            password = self.prepare()
            start, count = parse_range(self.start.get(), self.count.get())
            self.start.set(str(start))
            self.batch = self.store.reserve(start, count, self.prefix.get())
            self.runner.submit(self.batch, password)
            self.set_busy(True)
            self.refresh()
        except Exception as exc:
            self.show_error(exc)

    def resume(self):
        try:
            password = self.prepare()
            if not self.batch or not any(r['status'] != 'completed' for r in self.store.rows(self.batch)):
                raise AppError('Không có đợt đang dừng để tiếp tục.')
            self.runner.submit(self.batch, password)
            self.set_busy(True)
        except Exception as exc:
            self.show_error(exc)

    def pause(self):
        self.runner.stop()
        self.logs.append('THÔNG TIN', 'Đã yêu cầu dừng. Đang lưu trạng thái thao tác hiện tại; không bắt đầu tài khoản tiếp theo.')
        self.render_logs()

    def reconcile(self):
        if self.runner.active.is_set():
            return
        selected = self.table.selection()
        rows = self.store.rows(self.batch)
        row = next((r for r in rows if r['status'] != 'completed'), None)
        if selected:
            row = next((r for r in rows if r['username'] == selected[0]), row)
        if not row or row['status'] == 'completed':
            self.show_error(AppError('Chọn tài khoản chưa hoàn tất để đối chiếu.'))
            return
        dialog = tk.Toplevel(self.root)
        dialog.title('Đối chiếu tài khoản')
        dialog.geometry('640x390')
        dialog.transient(self.root)
        dialog.grab_set()
        body = ttk.Frame(dialog, padding=20)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text=row['username'], font=('Segoe UI Semibold', 17)).pack(anchor='w')
        ttk.Label(body, text=f'Email: {row["email"] or "chưa có"}', wraplength=590).pack(anchor='w', pady=8)
        ttk.Label(body, text='Ưu tiên kiểm tra màn hình thành công đang mở. Nếu đã đóng phiên, hãy đăng nhập tài khoản và tự kiểm tra các thông tin trước khi xác nhận thủ công.', wraplength=590).pack(anchor='w', pady=6)
        def automatic():
            try:
                password = self.prepare()
                self.runner.submit(self.batch, password, reconcile=row['username'])
                self.set_busy(True)
                dialog.destroy()
            except Exception as exc:
                self.show_error(exc)
        ttk.Button(body, text='Kiểm tra màn hình thành công', command=automatic).pack(anchor='w', pady=6)
        checked = tk.BooleanVar()
        ttk.Checkbutton(body, text='Tôi đã đăng nhập và xác nhận đúng username, email, Vietnam\nvà mật khẩu đã cấu hình cho tài khoản này.', variable=checked).pack(anchor='w', pady=12)
        def manual():
            try:
                if not checked.get() or not row['email'] or not row['submitted']:
                    raise AppError('Chỉ xác nhận tác vụ đã gửi đăng ký, có email và đã được bạn kiểm tra đầy đủ.')
                self.store.complete(row['username'], 'Người dùng đối chiếu thủ công sau khi đăng nhập: username/email/Vietnam/mật khẩu.')
                self.logs.append('THÀNH CÔNG', 'Đã ghi nhận xác nhận đối chiếu thủ công của người dùng.', self.batch, row['username'])
                if all(r['status'] == 'completed' for r in self.store.rows(self.batch)):
                    self.store.set_batch(self.batch, 'completed')
                self.refresh()
                self.render_logs()
                dialog.destroy()
            except Exception as exc:
                self.show_error(exc)
        ttk.Button(body, text='Xác nhận đã đối chiếu', command=manual).pack(anchor='w')

    def launch_game(self):
        if self.store.demo or self.shutting_down:
            return
        from tkinter import filedialog
        if self.launch_timer:
            return True
        def report(message):
            self.launch_status.set(message)
            self.logs.append('THÔNG TIN', message)
            self.render_logs()
        if game.game_running():
            report('Where Winds Meet đang chạy.')
            return True
        launcher = Path(r'E:\WWMclient\wwm\Win32\deploy\launcher.exe')
        if not launcher.is_file():
            selected = filedialog.askopenfilename(title='Chọn launcher Where Winds Meet', filetypes=[('Launcher', 'launcher.exe')])
            if not selected:
                return
            launcher = Path(selected)
        handle = game.launcher_window(launcher)
        if handle:
            game.user.ShowWindow(handle, 9)
            game.user.SetForegroundWindow(handle)
        else:
            try:
                os.startfile(str(launcher), cwd=str(launcher.parent))
            except OSError:
                self.show_error(AppError('Không mở được launcher Where Winds Meet. Kiểm tra đường dẫn và quyền chạy.'))
                return
        report('Đang tìm Enter Game trong 30 giây. Hãy để launcher ở phía trước.')
        deadline = time.monotonic() + 30
        def check_launcher():
            self.launch_timer = None
            if self.shutting_down or self.mode_changing or self.store.demo:
                return
            if game.game_running():
                report('Where Winds Meet đang chạy.')
                return
            if time.monotonic() >= deadline:
                report('Hết thời gian chờ. Hãy bấm Enter Game thủ công.')
                return
            handle = game.launcher_window(launcher)
            try:
                if handle and game.user.GetForegroundWindow() == handle and game.click_enter(handle, launcher):
                    report('Đã gửi một lần bấm Enter Game. Nếu game chưa mở, hãy bấm thủ công.')
                    return
            except (OSError, ValueError):
                pass
            self.launch_timer = self.root.after(750, check_launcher)
        self.launch_timer = self.root.after(500, check_launcher)
        return True

    def tab_changed(self, event=None):
        self.copy_status.set('')
        self.clip.cancel()
        if self.tabs.index('current') != 1 or not self.store:
            return
        for child in self.game_tab.winfo_children():
            child.destroy()
        if self.store.demo or self.runner.active.is_set() or self.mode_changing:
            ttk.Label(self.game_tab, text='Chuyển về chế độ thật và chờ đợt đăng ký dừng để mở game.').pack()
            return
        rows = self.store.game_accounts()
        confirmed = [r['username'] for r in rows if r['confirmed_at']]
        pending = [r['username'] for r in rows if not r['confirmed_at']]
        ink, teal, blue = '#162d4b', '#087665', '#245ac6'
        style = ttk.Style()
        for key, color, hover in [('Launch', ink, '#274869'), ('Next', blue, '#1746a5')]:
            style.configure(key+'.TButton', font=('Segoe UI Semibold', 11), padding=(16, 11),
                            background=color, foreground='white', borderwidth=0)
            style.map(key+'.TButton', background=[('active', hover)])
        body = ttk.Frame(self.game_tab, padding=10)
        body.pack(fill='both', expand=True)
        bar = ttk.Frame(body)
        bar.pack(fill='x')
        ttk.Label(bar, text='Where Winds Meet', foreground=ink, font=('Segoe UI Semibold', 20)).pack(side='left')
        ttk.Button(bar, text='Mở launcher và bấm Enter Game', style='Launch.TButton',
                   command=self.launch_game).pack(side='right')
        ttk.Label(body, textvariable=self.launch_status, foreground=blue).pack(anchor='e')
        panels = ttk.Frame(body)
        panels.pack(fill='both', expand=True, pady=(6, 0))
        panels.columnconfigure(0, weight=2, uniform='panel')
        panels.columnconfigure(1, weight=3, uniform='panel')
        panels.rowconfigure(0, weight=1)

        def panel(col, title, count, color, bg):
            card = tk.Frame(panels, bg='white', highlightthickness=1, highlightbackground='#dbe3ef')
            card.grid(row=0, column=col, sticky='nsew', padx=(0, 8) if not col else (8, 0))
            header = tk.Frame(card, bg=bg, padx=20, pady=14)
            header.pack(fill='x')
            for text, side, size in [(title, 'left', 12), (count, 'right', 17)]:
                tk.Label(header, text=text, bg=bg, fg=color, font=('Segoe UI Semibold', size)).pack(side=side)
            inner = tk.Frame(card, bg='white', padx=20, pady=16)
            inner.pack(fill='both', expand=True)
            return inner

        left = panel(0, 'Đã xác nhận WWM', f'{len(confirmed)}/{len(rows)}', teal, '#ddf6ee')
        right = panel(1, 'Tài khoản còn lại', len(pending), blue, '#e5eeff')
        if confirmed:
            items = tk.Listbox(left, font=('Segoe UI', 12), fg=ink, relief='flat', height=5,
                               highlightthickness=0, selectbackground='#d5f3e9', selectforeground=teal)
            scroll = ttk.Scrollbar(left, command=items.yview)
            scroll.pack(side='right', fill='y')
            items.configure(yscrollcommand=scroll.set)
            items.pack(fill='both', expand=True)
            items.insert('end', *reversed(confirmed))
        else:
            tk.Label(left, text='Chưa có tài khoản đã xác nhận.', bg='white', fg=ink).pack(anchor='w')
        if not pending:
            tk.Label(right, text='Đã xác nhận hết danh sách.' if rows else 'Chưa có tài khoản NetEase.',
                     bg='white', fg=teal, font=('Segoe UI Semibold', 13)).pack(expand=True)
            return
        tk.Label(right, text='Tài khoản đang xử lý', bg='white', fg=ink,
                 font=('Segoe UI Semibold', 14)).pack(anchor='w', pady=(10, 8))
        choice = ttk.Combobox(right, state='readonly', font=('Segoe UI', 14), values=pending)
        choice.pack(fill='x', ipady=6)
        choice.current(0)

        ttk.Button(right, text='Sao chép tài khoản',
                   command=lambda: self.clip.copy(choice.get())).pack(fill='x', pady=(10, 0))
        ttk.Button(right, text='Sao chép mật khẩu',
                   command=lambda: self.clip.copy(self.password.get(), secret=True)).pack(fill='x', pady=(6, 0))
        tk.Label(right, textvariable=self.copy_status, bg='white', fg=teal,
                 font=('Segoe UI', 10), wraplength=365, justify='left').pack(anchor='w', pady=(6, 0))

        def select(*_):
            self.copy_status.set('')
            self.clip.cancel()
            names = [n for n in pending[:4] if n != choice.get()][:3]
            upcoming.configure(text='Tiếp theo  •  ' + ('  →  '.join(names) or 'Cuối danh sách'))

        def save():
            name = choice.get()
            try:
                self.store.confirm_wwm(name)
            except Exception as exc:
                self.show_error(exc)
                return
            self.logs.append('THÀNH CÔNG', 'Đã xác nhận WWM.', username=name)
            self.refresh()
            self.render_logs()
            self.tab_changed()

        ttk.Button(right, text='Chuyển tiếp tài khoản tiếp theo', style='Next.TButton',
                   command=save).pack(fill='x', pady=(12, 10))
        upcoming = tk.Label(right, bg='white', fg='#496583', font=('Segoe UI', 11),
                            justify='left', anchor='w')
        upcoming.pack(fill='x')
        upcoming.bind('<Configure>', lambda e: upcoming.configure(wraplength=max(100, e.width-6)))
        choice.bind('<<ComboboxSelected>>', select)
        select()

    def show_error(self, exc, log=True):
        message = str(exc) if isinstance(exc, AppError) else f'Lỗi {type(exc).__name__}. Kiểm tra quyền ghi file hoặc dữ liệu; chương trình đã dừng.'
        message = self.logs.redact(message)
        self.error_label.configure(text=message)
        if log:
            self.logs.append('LỖI', message, self.batch)
        self.render_logs()
        if not self.smoke:
            messagebox.showerror('Đã dừng — cần xử lý', message, parent=self.root)

    def set_busy(self, busy):
        for entry in self.inputs:
            entry.configure(state='disabled' if busy else 'normal')
        self.terms.configure(state='disabled' if busy else 'normal')
        self.mode_check.configure(state='disabled' if busy else 'normal')
        self.tab_changed()
        self.game_check.configure(state='disabled' if busy or self.store.demo else 'normal')
        self.batch_picker.configure(state='disabled' if busy else 'readonly')
        for label, button in self.buttons.items():
            enabled = busy if label in ('Tạm dừng', 'Dừng') else not busy
            button.configure(state='normal' if enabled else 'disabled')

    def refresh(self):
        if not self.store:
            return
        rows = self.store.rows(self.batch) if self.batch else []
        choices = [f'{b["id"]} — {b["first_name"]} → {b["last_name"]}' for b in self.store.unfinished()]
        self.batch_picker.configure(values=choices)
        self.batch_choice.set(next((c for c in choices if c.startswith(self.batch + ' ')), ''))
        existing = set(self.table.get_children())
        for row in rows:
            name = row['username']
            values = (name, row['email'] or '—', STATUSES.get(row['status'], row['status']), row['error'] or row['step'])
            if name in existing:
                self.table.item(name, values=values, tags=(row['status'],))
                existing.remove(name)
            else:
                self.table.insert('', 'end', iid=name, values=values, tags=(row['status'],))
        for name in existing:
            self.table.delete(name)
        done = sum(r['status'] == 'completed' for r in rows)
        review = sum(r['status'] in ('needs_user', 'needs_review', 'failed') for r in rows)
        self.progress.configure(maximum=max(len(rows), 1), value=done)
        confirmed = {r['username'] for r in self.store.game_accounts() if r['confirmed_at']}
        game_done = sum(r['username'] in confirmed for r in rows)
        self.progress_label.configure(text=f'NetEase: {done}/{len(rows)}   •   WWM đã xác nhận: {game_done}/{len(rows)}   •   Cần xử lý: {review}   •   Đợt: {self.batch or "—"}')

    def select_batch(self, _event=None):
        if not self.runner.active.is_set():
            self.batch = self.batch_choice.get().split(' — ', 1)[0]
            self.refresh()

    def render_logs(self):
        position = self.log_text.yview()[0]
        self.log_text.configure(state='normal')
        self.log_text.delete('1.0', 'end')
        selected = LEVELS[self.filter.get()]
        for level, line in self.logs.rows:
            if selected is None or selected == level:
                self.log_text.insert('end', line + '\n', level)
        self.log_text.configure(state='disabled')
        if self.auto_scroll.get():
            self.log_text.see('end')
        else:
            self.log_text.yview_moveto(position)
        self.log_counter.configure(text=f'{len(self.logs.rows)} dòng' + (f' • Đã lược bỏ {self.logs.dropped} dòng cũ' if self.logs.dropped else ''))

    def log_scroll(self, *args):
        self.log_text.yview(*args)
        self.auto_scroll.set(self.log_text.yview()[1] >= .999)

    def on_log_wheel(self, event):
        if event.delta > 0:
            self.auto_scroll.set(False)
        self.root.after_idle(lambda: self.auto_scroll.set(self.log_text.yview()[1] >= .999))

    def scroll_latest(self):
        if self.auto_scroll.get():
            self.log_text.see('end')

    def copy_logs(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.log_text.get('1.0', 'end-1c'))

    def clear_logs(self):
        self.logs.clear()
        self.render_logs()

    def open_path(self, path):
        try:
            os.startfile(str(path))
        except OSError:
            self.show_error(AppError('Không mở được đường dẫn: ' + str(path)))

    def change_mode(self):
        self.tabs.select(0)
        self.mode_changing = True
        self.set_busy(True)
        self.runner.close()

    def poll(self):
        dirty = refresh = False
        try:
            for _ in range(300):
                event = self.events.get_nowait()
                kind = event[0]
                if kind == 'log':
                    _, level, message, batch, name, step = event
                    self.logs.append(level, message, batch, name, step)
                    dirty = True
                elif kind == 'refresh':
                    refresh = True
                elif kind == 'error':
                    self.show_error(AppError(event[1]), log=False)
                elif kind == 'batch_complete':
                    if self.auto_game.get() and not self.mode_changing and not self.shutting_down:
                        self.launch_game()
                elif kind == 'idle':
                    if not self.shutting_down and not self.mode_changing:
                        self.set_busy(False)
                        self.start.set(str(self.store.suggested_start(self.prefix.get())))
                    refresh = True
                elif kind == 'closed':
                    self.store.close()
                    self.lock.close()
                    if self.shutting_down:
                        self.root.destroy()
                        return
                    if self.mode_changing:
                        self.mode_changing = False
                        self.batch = ''
                        try:
                            self.open_store(self.mode.get())
                        except Exception as exc:
                            self.show_error(exc)
                            self.root.destroy()
                            return
        except queue.Empty:
            pass
        if dirty:
            self.render_logs()
        if refresh:
            self.refresh()
        self.root.after(100, self.poll)

    def close(self):
        if self.shutting_down:
            return
        self.shutting_down = True
        self.clip.cancel()
        if self.launch_timer:
            self.root.after_cancel(self.launch_timer)
        self.set_busy(True)
        self.error_label.configure(text='Đang dừng và lưu phiên trình duyệt…')
        self.runner.close()
