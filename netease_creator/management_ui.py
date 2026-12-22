import html
import json
import os
import queue
import threading
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

from .core import AppError, Secrets, local_time
from .management import STATES, name_order
from .storage import backup, validate_backup, save_preferences, preferences


class ManagementUI:
    def setup_management_ui(self):
        self.settings = preferences(self.directory)
        self.current_name = tk.StringVar(value='')
        self.search = tk.StringVar()
        self.state_filter = tk.StringVar(value='Tất cả')
        self.mini = None
        self.restore_stage = None
        self.backup_timer = None
        self.last_backup_revision = None
        self.overview_tab = self.settings_tab = None
        self.auto_stop = None

    def notify(self):
        if self.settings.get('sound') and not self.smoke:
            self.root.bell()

    def save_ui_settings(self):
        self.settings.update(geometry=self.root.geometry(), tab=self.tabs.index('current'),
                             prefix=self.prefix.get(), auto_game=self.auto_game.get(), mail_site=self.mail_site.get())
        save_preferences(self.directory, self.settings)

    def render_overview(self):
        body = self.overview_tab
        for child in body.winfo_children():
            child.destroy()
        if not self.store:
            return
        rows = self.store.managed_accounts()
        completed = [r for r in rows if r['registration_status'] == 'completed']
        done = sum(r['state'] == 'confirmed' for r in completed)
        errors = sum(r['state'] == 'error' for r in completed)
        cards = ttk.Frame(body)
        cards.pack(fill='x', pady=(8, 20))
        for i, (title, value, color) in enumerate([
            ('Đã đăng ký', len(completed), '#1f7fc4'), ('Đã xác nhận WWM', done, '#087665'),
            ('WWM còn lại', len(completed)-done, '#805d16'), ('WWM gặp lỗi', errors, '#b42318')]):
            cards.columnconfigure(i, weight=1)
            card = tk.Frame(cards, bg='white', padx=18, pady=18, highlightthickness=1, highlightbackground='#cfe5f6')
            card.grid(row=0, column=i, sticky='nsew', padx=5)
            tk.Label(card, text=title, bg='white', fg='#58718a', font=('Segoe UI', 11)).pack(anchor='w')
            tk.Label(card, text=str(value), bg='white', fg=color, font=('Segoe UI Semibold', 26)).pack(anchor='w')
        ratio = done / len(completed) * 100 if completed else 0
        ttk.Label(body, text=f'Tiến độ WWM  {ratio:.1f}%  •  Trạng thái do bạn xác nhận', font=('Segoe UI Semibold', 12)).pack(anchor='w')
        ttk.Progressbar(body, value=ratio, maximum=100).pack(fill='x', pady=(8, 16))
        bar = ttk.Frame(body)
        bar.pack(fill='x')
        ttk.Button(bar, text='Xuất CSV cho Excel', command=self.export_accounts).pack(side='left')
        ttk.Button(bar, text='Mở accounts.md', command=lambda: self.open_path(self.store.path)).pack(side='left', padx=8)
        ttk.Button(bar, text='Sao lưu ngay', command=self.backup_now).pack(side='left')
        head = ttk.Frame(body)
        head.pack(fill='x', pady=(18, 6))
        ttk.Label(head, text='Lịch sử các đợt đăng ký', font=('Segoe UI Semibold', 13)).pack(side='left')
        ttk.Button(head, text='Nhận bàn giao', command=self.receive_work).pack(side='right')
        ttk.Button(head, text='Bàn giao đợt đã chọn', command=lambda: self.hand_over_work(batches.selection())).pack(side='right', padx=8)
        batches = self.make_tree(body, [('id', 'Đợt', 140), ('created', 'Thời gian', 170),
                                      ('done', 'Hoàn tất', 110), ('status', 'Trạng thái', 130)], height=4)
        for b in self.store.all_batches():
            batches.insert('', 'end', iid=b['id'], values=(b['id'], local_time(b['created_at']),
                           f"{b['done']}/{b['count']}", 'Hoàn tất' if b['status']=='completed' else 'Đang dừng'))
        def open_batch(_):
            if batches.selection() and not self.runner.active.is_set():
                self.batch = batches.selection()[0]
                self.tabs.select(self.registration_tab)
                self.refresh()
        batches.bind('<Double-1>', open_batch)
        ttk.Label(body, text='Lịch sử thao tác WWM', font=('Segoe UI Semibold', 13)).pack(anchor='w', pady=(14, 6))
        history = self.make_tree(body, [('at', 'Thời gian', 175), ('name', 'Tài khoản', 160),
                                      ('action', 'Thao tác', 230), ('undo', 'Kết quả', 120)], height=4)
        for event in self.store.activities():
            history.insert('', 'end', values=(local_time(event['at']), event['username'], event['action'],
                                             'Đã hoàn tác' if event['undone'] else 'Đã lưu'))

    def hand_over_work(self, batches, path=None, include_done=False):
        try:
            if self.runner.active.is_set() or self.auto_stop or self.mode_changing:
                raise AppError('Chờ tác vụ dừng rồi mới bàn giao.')
            if not batches:
                raise AppError('Chọn đợt trong bảng Lịch sử các đợt đăng ký trước khi bàn giao. Giữ Ctrl để chọn nhiều đợt.')
            if path is None:
                rows = [r for b in batches for r in self.store.rows(b)]
                done = sum(r['status'] == 'completed' for r in rows)
                sent = sum(r['status'] != 'completed' and r['submitted'] for r in rows)
                left = len(rows) - done - sent
                if left:
                    message = f'{left} tài khoản chưa tạo sẽ chuyển hẳn sang file bàn giao và rời khỏi máy này. Email lấy dở bị bỏ; máy nhận sẽ lấy email mới.'
                    if sent:
                        message += f'\n\n{sent} tài khoản đã gửi đăng ký nhưng chưa rõ kết quả sẽ ở lại máy này để bạn đối chiếu.'
                    if not messagebox.askokcancel('Bàn giao công việc', message, parent=self.root):
                        return
                if done:
                    include_done = messagebox.askyesnocancel('Bàn giao công việc', f'Gửi kèm {done} tài khoản đã hoàn tất để máy kia làm tiếp Where Winds Meet?\n\nMáy này vẫn giữ một bản. File có email và ghi chú, không có mật khẩu.', parent=self.root)
                    if include_done is None:
                        return
                path = filedialog.asksaveasfilename(parent=self.root, title='Lưu file bàn giao', defaultextension='.json',
                                                    initialfile=f'ban-giao-{local_time()[:10]}.json', filetypes=[('File bàn giao', '*.json')])
                if not path:
                    return
            moved, copied, kept = self.store.hand_over(set(batches), Path(path), include_done)
            self.logs.append('THÀNH CÔNG', f'Đã bàn giao {moved} tài khoản chưa tạo' + (f' và gửi kèm {copied} tài khoản đã hoàn tất' if copied else '') + f' vào {Path(path).name}. Chỉ nhận file này trên một máy.')
            if kept:
                self.logs.append('CẢNH BÁO', 'Ở lại máy này để đối chiếu: ' + ', '.join(kept))
            self.accounts_changed()
        except Exception as exc:
            self.show_error(exc)

    def receive_work(self, path=None):
        try:
            if self.runner.active.is_set() or self.auto_stop or self.mode_changing:
                raise AppError('Chờ tác vụ dừng rồi mới nhận bàn giao.')
            path = path or filedialog.askopenfilename(parent=self.root, title='Chọn file bàn giao', filetypes=[('File bàn giao', '*.json')])
            if not path:
                return
            planned, done, skipped = self.store.receive_handover(Path(path))
            message = f'Đã nhận {planned} tài khoản chưa tạo và {done} tài khoản đã hoàn tất.' + (f' Bỏ qua {skipped} tài khoản đã có trên máy này.' if skipped else '')
            self.logs.append('THÀNH CÔNG', message)
            self.batch = ''  # show the newest unfinished batch, normally the one just received
            self.accounts_changed()
            if not self.smoke:
                messagebox.showinfo('Nhận bàn giao', message + '\n\nNhập mật khẩu dùng chung ở tab Lập tài khoản, chọn đợt rồi bấm Tiếp tục.', parent=self.root)
        except Exception as exc:
            self.show_error(exc)

    @staticmethod
    def make_tree(parent, columns, height=6):
        frame = ttk.Frame(parent)
        frame.pack(fill='both', expand=True)
        tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show='headings', height=height)
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, width=width, minwidth=75)
        scroll = ttk.Scrollbar(frame, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        return tree

    def completed_accounts(self):
        rows = [r for r in self.store.managed_accounts() if r['registration_status']=='completed']
        return sorted(rows, key=lambda r: name_order(r['username'], self.settings['sort_by_number']))

    def ensure_current(self):
        rows = self.completed_accounts()
        if self.current_name.get() not in {r['username'] for r in rows}:
            self.current_name.set(next((r['username'] for r in rows if r['state']=='pending'), ''))
        return rows

    def render_wwm(self):
        body = self.game_tab
        for child in body.winfo_children():
            child.destroy()
        if self.store.demo or self.runner.active.is_set() or self.mode_changing:
            ttk.Label(body, text='Chuyển về dữ liệu thật và chờ đợt đăng ký dừng để quản lý WWM.').pack(pady=25)
            return
        rows = self.ensure_current()
        done = sum(r['state']=='confirmed' for r in rows)
        ready = [r['username'] for r in rows if r['state']=='pending']
        bar = ttk.Frame(body)
        bar.pack(fill='x', pady=(8, 12))
        ttk.Label(bar, text='Where Winds Meet', font=('Segoe UI Semibold', 21)).pack(side='left')
        ttk.Button(bar, text='Dừng tự vào game' if self.auto_stop else 'Tự vào game các tài khoản chờ', style='Accent.TButton', command=self.auto_play).pack(side='right')
        ttk.Button(bar, text='Mở launcher và bấm Enter Game', command=self.launch_game).pack(side='right', padx=(0, 8))
        ttk.Button(bar, text='Mini Mode', command=self.open_mini).pack(side='right', padx=8)
        ttk.Label(body, textvariable=self.launch_status, foreground='#1f7fc4').pack(anchor='e')
        stats = '  •  '.join(f'{STATES[s]} {sum(r["state"]==s for r in rows)}' for s in STATES)
        ttk.Label(body, text=stats, font=('Segoe UI Semibold', 11)).pack(anchor='w', pady=(0, 8))
        ttk.Progressbar(body, maximum=max(len(rows),1), value=done).pack(fill='x', pady=(0, 14))
        panels = ttk.Frame(body)
        panels.pack(fill='both', expand=True)
        panels.columnconfigure(0, weight=3, uniform='panel')
        panels.columnconfigure(1, weight=2, uniform='panel')
        panels.rowconfigure(0, weight=1)
        left, right = (ttk.LabelFrame(panels, text=t, padding=12) for t in [' Danh sách tài khoản ', ' Tài khoản đang xử lý '])
        left.grid(row=0, column=0, sticky='nsew', padx=(0,8))
        right.grid(row=0, column=1, sticky='nsew', padx=(8,0))
        find = ttk.Entry(left, textvariable=self.search)
        find.pack(fill='x', pady=(0,6))
        find.bind('<KeyRelease>', lambda e: fill())
        filter_bar = ttk.Frame(left)
        filter_bar.pack(fill='x', pady=(0,8))
        sort_button = ttk.Button(filter_bar, width=24)
        sort_button.pack(side='right', padx=(8,0))
        filt = ttk.Combobox(filter_bar, values=['Tất cả', *STATES.values()], textvariable=self.state_filter, state='readonly')
        filt.pack(side='left', fill='both', expand=True)
        filt.bind('<<ComboboxSelected>>', lambda e: fill())
        self.wwm_tree = self.make_tree(left, [('name','Tài khoản',160), ('state','Trạng thái',130)], height=7)
        for s, color in [('confirmed','#087665'),('error','#b42318'),('skipped','#805d16'),('pending','#1f7fc4')]:
            self.wwm_tree.tag_configure(s, foreground=color)
        def fill():
            self.wwm_tree.delete(*self.wwm_tree.get_children())
            query, state = self.search.get().casefold().strip(), self.state_filter.get()
            for r in rows:
                if (not query or query in (r['username']+' '+(r['email'] or '')+' '+html.unescape(r['note'])).casefold()) and (state=='Tất cả' or STATES[r['state']]==state):
                    self.wwm_tree.insert('', 'end', iid=r['username'], values=(r['username'],STATES[r['state']]), tags=(r['state'],))
        def show_sort():
            sort_button.configure(text='Sắp xếp: ' + ('Số thứ tự' if self.settings['sort_by_number'] else 'Tiền tố'))
        def toggle_sort():
            self.settings['sort_by_number'] = not self.settings['sort_by_number']
            rows[:] = self.completed_accounts()
            show_sort()
            fill()
            self.current_choice.configure(values=[r['username'] for r in rows])
            self.show_upcoming(rows)
        sort_button.configure(command=toggle_sort)
        show_sort()
        fill()
        self.current_choice = ttk.Combobox(right, values=[r['username'] for r in rows], textvariable=self.current_name, state='readonly', font=('Segoe UI Semibold',13))
        self.current_choice.pack(fill='x', ipady=4, pady=(3,8))
        self.wwm_state_label = ttk.Label(right, foreground='#087665')
        self.wwm_state_label.pack(anchor='w', pady=(0,6))
        self.account_actions(right)
        ttk.Label(right, text='Ghi chú tài khoản').pack(anchor='w', pady=(10,4))
        self.note_text = tk.Text(right, height=3, font=('Segoe UI',10), wrap='word', relief='flat', borderwidth=0, padx=6, pady=0, highlightthickness=1, highlightbackground='#cfe5f6', highlightcolor='#2b95dc')
        self.note_text.pack(fill='x')
        note_bar = ttk.Frame(right)
        note_bar.pack(fill='x', pady=6)
        ttk.Button(note_bar, text='Lưu ghi chú', command=self.save_note).pack(side='left')
        ttk.Button(note_bar, text='Đặt mật khẩu riêng', command=self.set_private_password).pack(side='right')
        self.upcoming_label = ttk.Label(body, foreground='#58718a', wraplength=1000)
        self.upcoming_label.pack(side='bottom', fill='x', before=panels, pady=(10,4))
        def selected(event=None):
            self.clip.cancel()
            self.copy_status.set('')
            self.sync_current_display()
        self.current_choice.bind('<<ComboboxSelected>>', selected)
        def tree_selected(event=None):
            selection = self.wwm_tree.selection()
            if selection:
                self.current_name.set(selection[0])
                selected()
        self.wwm_tree.bind('<<TreeviewSelect>>', tree_selected)
        self.sync_current_display()

    def account_actions(self, parent, mini=False):
        ttk.Button(parent, text='Sao chép tài khoản', command=self.copy_account).pack(fill='x', pady=3)
        ttk.Button(parent, text='Sao chép mật khẩu', command=self.copy_account_password).pack(fill='x', pady=3)
        ttk.Label(parent, textvariable=self.copy_status, foreground='#087665', wraplength=340).pack(anchor='w', pady=4)
        ttk.Button(parent, text='Chuyển tiếp tài khoản tiếp theo', style='Accent.TButton',
                   command=lambda: self.wwm_change('confirmed')).pack(fill='x', pady=(8,6))
        row = ttk.Frame(parent)
        row.pack(fill='x')
        ttk.Button(row, text='Tạm bỏ qua', command=lambda: self.wwm_change('skipped')).pack(side='left', expand=True, fill='x', padx=(0,4))
        ttk.Button(row, text='Gặp lỗi', command=lambda: self.wwm_change('error')).pack(side='left', expand=True, fill='x')
        row = ttk.Frame(parent)
        row.pack(fill='x', pady=5)
        ttk.Button(row, text='Đưa về chờ', command=lambda: self.wwm_change('pending', advance=False)).pack(side='left', expand=True, fill='x', padx=(0,4))
        ttk.Button(row, text='Hoàn tác', command=self.undo_current).pack(side='left', expand=True, fill='x')

    def sync_current_display(self):
        rows = self.completed_accounts()
        current = next((r for r in rows if r['username']==self.current_name.get()), None)
        if hasattr(self, 'note_text') and self.note_text.winfo_exists():
            self.note_text.delete('1.0','end')
            self.note_text.insert('1.0', html.unescape(current['note']) if current else '')
            self.wwm_state_label.configure(text=STATES[current['state']] if current else 'Không có tài khoản đang chọn')
        self.show_upcoming(rows)

    def show_upcoming(self, rows):
        if hasattr(self, 'upcoming_label') and self.upcoming_label.winfo_exists():
            self.upcoming_label.configure(text=self.upcoming_text(rows))
        if self.mini and self.mini.winfo_exists():
            self.mini_next.configure(text=self.upcoming_text(rows))

    def upcoming_text(self, rows):
        current = self.current_name.get()
        index = next((i for i, r in enumerate(rows) if r['username'] == current), -1)
        ordered = rows[index+1:] + rows[:index+1]
        names = [r['username'] for r in ordered if r['state']=='pending' and r['username']!=current][:3]
        return 'Tiếp theo  •  ' + ('  →  '.join(names) if names else 'Hết tài khoản đang chờ')

    def copy_account(self):
        self.clip.copy(self.current_name.get())

    def copy_account_password(self):
        if not self.current_name.get():
            self.copy_status.set('Chưa chọn tài khoản.')
            return
        try:
            password = self.store.account_password(self.current_name.get(), self.password.get())
            self.logs.secrets.add(password)
            self.clip.copy(password, secret=True)
        except Exception as exc:
            self.show_error(exc)

    def after_management(self):
        self.clip.cancel()
        self.copy_status.set('')
        self.render_wwm()
        self.sync_current_display()
        self.refresh()
        self.notify()

    def wwm_change(self, state, advance=True, name=None):
        if self.runner.active.is_set() or self.store.demo or self.mode_changing:
            return
        name = name or self.current_name.get()
        try:
            if not name:
                raise AppError('Chưa chọn tài khoản.')
            self.store.change_wwm(name, state, action=STATES[state])
            if advance:
                rows = self.completed_accounts()
                names = [r['username'] for r in rows]
                start = names.index(name)+1
                ordered = rows[start:]+rows[:start]
                self.current_name.set(next((r['username'] for r in ordered if r['state']=='pending'), ''))
            self.after_management()
        except Exception as exc:
            self.show_error(exc)

    def auto_play(self):
        """Log the selected pending account into the game, confirm it at the loading screen and go on to the next."""
        from .game_login import Game
        if self.auto_stop:
            self.auto_stop.set()
            self.launch_status.set('Đang dừng tự vào game…')
            return
        if self.runner.active.is_set() or self.store.demo or self.mode_changing or self.shutting_down:
            return
        try:
            name = self.current_name.get()
            row = next((r for r in self.completed_accounts() if r['username'] == name), None)
            if not row or row['state'] != 'pending':
                raise AppError('Chọn một tài khoản đang chờ để tự vào game.')
            password = self.store.account_password(name, self.password.get())
            if not password:
                raise AppError('Nhập mật khẩu dùng chung ở tab Lập tài khoản hoặc đặt mật khẩu riêng.')
            launcher = Path(self.settings['launcher'])
            if not launcher.is_file():
                raise AppError('Chưa tìm thấy launcher. Đặt đường dẫn launcher trong tab Cài đặt.')
        except Exception as exc:
            self.show_error(exc)
            return
        self.logs.secrets.add(password)
        self.clip.cancel()
        stop, results = threading.Event(), queue.Queue()
        self.auto_stop = stop
        def report(message):
            results.put(('log', message))
        def work():
            try:
                Game(stop, report, self.root.winfo_id()).play(name, password, launcher)
                results.put(('done', None))
            except Exception as exc:
                results.put(('error', exc if isinstance(exc, AppError) else AppError(f'Lỗi {type(exc).__name__} khi tự vào game. Đã dừng.')))
        def poll():
            try:
                while True:
                    kind, value = results.get_nowait()
                    if kind == 'log':
                        self.launch_status.set(value)
                        self.logs.append('THÔNG TIN', value, '', name)
                        self.render_logs()
                        continue
                    self.auto_stop = None
                    if kind == 'error':
                        self.render_wwm()
                        self.show_error(value)
                        return
                    self.logs.append('THÀNH CÔNG', 'Đã vào tới màn hình tải sau Enter Jianghu và tắt game.', '', name)
                    self.wwm_change('confirmed', name=name)
                    if not stop.is_set() and not self.shutting_down and self.current_name.get():
                        self.root.after(1000, self.auto_play)
                    return
            except queue.Empty:
                pass
            except Exception as exc:
                self.auto_stop = None
                self.render_wwm()
                self.show_error(exc)
                return
            self.root.after(300, poll)
        threading.Thread(target=work, name='wwm-auto', daemon=True).start()
        self.render_wwm()
        poll()

    def undo_current(self):
        if self.runner.active.is_set() or self.store.demo or self.mode_changing:
            return
        try:
            self.current_name.set(self.store.undo_wwm())
            self.after_management()
        except Exception as exc:
            self.show_error(exc)

    def save_note(self):
        if self.runner.active.is_set() or self.store.demo or self.mode_changing:
            return
        try:
            self.store.change_wwm(self.current_name.get(), note=self.note_text.get('1.0','end-1c'), action='Ghi chú')
            self.after_management()
        except Exception as exc:
            self.show_error(exc)

    def set_private_password(self):
        name = self.current_name.get()
        if not name:
            return
        dialog = tk.Toplevel(self.root)
        dialog.title('Mật khẩu riêng • '+name)
        dialog.transient(self.root)
        body = ttk.Frame(dialog,padding=20)
        body.pack(fill='both',expand=True)
        value = tk.StringVar()
        ttk.Label(body,text='Để trống để dùng mật khẩu chung. Thao tác này chỉ lưu trong chương trình.').pack()
        ttk.Entry(body,textvariable=value,show='•',width=42).pack(fill='x',pady=12)
        def save():
            try:
                self.store.save_account_password(name,value.get())
                self.logs.secrets.add(value.get())
                value.set('')
                dialog.destroy()
            except Exception as exc:
                self.show_error(exc)
        ttk.Button(body,text='Lưu mật khẩu riêng',command=save).pack(anchor='e')

    def open_mini(self):
        if self.store.demo or self.runner.active.is_set():
            return
        if self.mini and self.mini.winfo_exists():
            self.mini.lift()
            return
        self.mini = tk.Toplevel(self.root)
        self.mini.title('WWM • Mini Mode')
        self.mini.geometry('410x435')
        self.mini.minsize(380,420)
        self.mini.attributes('-topmost',self.settings['topmost'])
        body = ttk.Frame(self.mini,padding=18)
        body.pack(fill='both',expand=True)
        ttk.Label(body,textvariable=self.current_name,font=('Segoe UI Semibold',19)).pack(anchor='w',pady=(0,8))
        self.account_actions(body,mini=True)
        self.mini_next = ttk.Label(body,text=self.upcoming_text(self.completed_accounts()),wraplength=365)
        self.mini_next.pack(anchor='w',pady=10)
        def close():
            self.clip.cancel()
            self.mini.destroy()
            self.mini=None
        self.mini.protocol('WM_DELETE_WINDOW',close)

    def export_accounts(self):
        path = filedialog.asksaveasfilename(parent=self.root,title='Xuất tài khoản',defaultextension='.csv',filetypes=[('CSV','*.csv')])
        if path:
            try:
                self.store.export_csv(Path(path))
                self.logs.append('THÀNH CÔNG','Đã xuất danh sách CSV.')
                self.render_logs()
            except Exception as exc:
                self.show_error(exc)

    def backup_now(self, automatic=False):
        try:
            if self.runner.active.is_set() or self.mode_changing:
                if not automatic:
                    raise AppError('Chờ tác vụ dừng rồi sao lưu.')
                return
            path = backup(self.store, 'auto' if automatic else 'manual')
            self.last_backup_revision = (self.store.db.total_changes,self.store.expected_hash)
            self.logs.append('THÀNH CÔNG','Đã sao lưu '+path.name)
            self.render_logs()
            if not automatic and self.tabs.select()==str(self.settings_tab):
                self.render_settings()
            return path
        except Exception as exc:
            if automatic:
                self.logs.append('CẢNH BÁO','Sao lưu tự động chưa thành công. Thử lại trong Cài đặt.')
                self.render_logs()
            else:
                self.show_error(exc)

    def scheduled_backup(self):
        self.backup_timer = None
        if self.shutting_down:
            return
        revision = (self.store.db.total_changes,self.store.expected_hash)
        if self.settings['auto_backup'] and revision != self.last_backup_revision:
            self.backup_now(automatic=True)
        self.backup_timer = self.root.after(600000,self.scheduled_backup)

    def restore_backup(self, path=None):
        if self.runner.active.is_set() or self.mode_changing or self.restore_stage:
            self.show_error(AppError('Chờ tác vụ dừng trước khi khôi phục.'))
            return
        if path is None:
            path = filedialog.askopenfilename(parent=self.root,title='Chọn bản sao lưu',filetypes=[('Sao lưu','*.zip')],initialdir=self.store.root/'backups')
        if not path:
            return
        if self.mini and self.mini.winfo_exists():
            self.mini.destroy()
            self.mini = None
        stage = self.store.root/'.state'/('restore-'+uuid.uuid4().hex)
        try:
            validate_backup(Path(path),stage)
            if not self.smoke and not messagebox.askyesno('Khôi phục bản sao lưu',
                    'Bản này sẽ thay thế danh sách và tiến độ hiện tại. Chương trình sẽ sao lưu hiện trạng trước khi khôi phục. Tiếp tục?',parent=self.root):
                return
            backup(self.store,'before-restore')
            self.restore_stage = stage
            self.clip.cancel()
            self.mode_changing = True
            self.set_busy(True)
            self.runner.close()
        except Exception as exc:
            self.show_error(exc)

    def render_settings(self):
        body = self.settings_tab
        for child in body.winfo_children():
            child.destroy()
        ttk.Label(body,text='Cài đặt',font=('Segoe UI Semibold',21)).pack(anchor='w',pady=(6,15))
        box = ttk.LabelFrame(body,text=' Launcher và giao diện ',padding=14)
        box.pack(fill='x')
        launcher = tk.StringVar(value=self.settings['launcher'])
        ttk.Label(box,text='Đường dẫn launcher Where Winds Meet').pack(anchor='w')
        ttk.Entry(box,textvariable=launcher).pack(fill='x',pady=6)
        def browse():
            selected=filedialog.askopenfilename(parent=self.root,title='Chọn launcher',filetypes=[('Launcher','launcher.exe')])
            if selected:
                launcher.set(selected)
        ttk.Button(box,text='Chọn launcher',command=browse).pack(anchor='w')
        flags={}
        for key,title in [('topmost','Luôn hiển thị trên cùng'),('sound','Âm thanh khi hoàn tất hoặc gặp lỗi'),('auto_backup','Sao lưu tự động khi mở và mỗi 10 phút nếu dữ liệu thay đổi')]:
            flags[key]=tk.BooleanVar(value=self.settings[key])
            ttk.Checkbutton(box,text=title,variable=flags[key]).pack(anchor='w',pady=3)
        def save():
            self.settings.update({k:v.get() for k,v in flags.items()})
            self.settings['launcher']=launcher.get().strip()
            try:
                self.root.attributes('-topmost',self.settings['topmost'])
                if self.mini and self.mini.winfo_exists():
                    self.mini.attributes('-topmost',self.settings['topmost'])
                self.save_ui_settings()
                self.logs.append('THÀNH CÔNG','Đã lưu cài đặt.')
                self.render_logs()
            except Exception as exc:
                self.show_error(exc)
        ttk.Button(box,text='Lưu cài đặt',style='Accent.TButton',command=save).pack(anchor='e',pady=5)
        box=ttk.LabelFrame(body,text=' Sao lưu và khôi phục • giữ 10 bản gần nhất ',padding=14)
        box.pack(fill='both',expand=True,pady=16)
        bar=ttk.Frame(box)
        bar.pack(fill='x',pady=(0,10))
        ttk.Button(bar,text='Sao lưu ngay',command=self.backup_now).pack(side='left')
        ttk.Button(bar,text='Khôi phục từ ZIP',command=self.restore_backup).pack(side='left',padx=8)
        ttk.Button(bar,text='Mở thư mục sao lưu',command=lambda:self.open_path(self.store.root/'backups')).pack(side='left')
        backups=self.make_tree(box,[('name','Bản sao lưu',360),('size','Dung lượng',120)],height=4)
        for path in sorted((self.store.root/'backups').glob('backup-*.zip'),reverse=True):
            backups.insert('','end',values=(path.name,f'{path.stat().st_size/1024:.0f} KB'))
        ttk.Label(body,text='Bản sao lưu chứa dữ liệu tài khoản. Kho mật khẩu và phiên được giữ ở dạng Windows đã bảo vệ.',foreground='#58718a').pack(anchor='w')
