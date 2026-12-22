import queue
import threading
import time

from .browser import BrowserAdapter, DemoAdapter
from .core import AppError, UserAction, Stopped


class Runner:
    def __init__(self, store, events, adapter_factory=None):
        self.store, self.events = store, events
        self.commands = queue.Queue()
        self.interrupt = threading.Event()
        self.pause_after_current = threading.Event()
        self.closing = threading.Event()
        self.active = threading.Event()
        self.adapter_factory = adapter_factory or (DemoAdapter if store.demo else BrowserAdapter)
        self.adapter = None
        self.batch = ''
        self.current = ''
        self.step = ''
        self.thread = threading.Thread(target=self.loop, name='browser-worker', daemon=True)
        self.thread.start()

    def checkpoint(self):
        if self.interrupt.is_set() or self.closing.is_set():
            raise Stopped('Đã dừng theo yêu cầu. Chỉ tiếp tục khi người dùng chọn.')

    def report(self, level, message, username='', step=''):
        self.current, self.step = username, step
        self.events.put(('log', level, message, self.batch, username, step))
        self.events.put(('refresh',))

    def submit(self, batch, password, reconcile=None, mail_site='mailtemp.vn'):
        if self.active.is_set():
            raise AppError('Chương trình đang xử lý một tác vụ.')
        self.active.set()
        self.interrupt.clear()
        self.pause_after_current.clear()
        self.commands.put(('run', batch, password, reconcile, mail_site))

    def pause(self):
        self.pause_after_current.set()

    def stop(self):
        self.interrupt.set()

    def close(self):
        self.closing.set()
        self.interrupt.set()
        self.commands.put(('close',))

    def loop(self):
        try:
            while not self.closing.is_set():
                command = self.commands.get()
                if command[0] == 'close':
                    break
                _, self.batch, password, reconcile, mail_site = command
                started = time.monotonic()
                self.current = self.step = ''
                try:
                    if not self.adapter:
                        self.adapter = self.adapter_factory(self.store.root, self.store, self.checkpoint, self.report)
                    self.adapter.mail_site = mail_site
                    self.store.sync_markdown()
                    self.checkpoint()
                    self.adapter.start()
                    self.store.set_batch(self.batch, 'running')
                    self.report('THÔNG TIN', 'Bắt đầu / tiếp tục đợt; xử lý tuần tự và dừng khi có lỗi.')
                    rows = self.store.rows(self.batch)
                    last = next((r['username'] for r in reversed(rows) if r['status'] != 'completed'), '')
                    for row in rows:
                        if row['status'] == 'completed':
                            continue
                        self.current = row['username']
                        self.checkpoint()
                        self.step = 'Đối chiếu' if reconcile == row['username'] else 'Chuẩn bị'
                        self.report('THÔNG TIN', 'Đang xử lý tài khoản.', self.current, self.step)
                        if reconcile and reconcile != self.current:
                            raise AppError('Cần xử lý tài khoản chưa hoàn tất đầu tiên của đợt trước.')
                        self.adapter.expect_next = not reconcile and self.current != last
                        evidence = self.adapter.reconcile(row, password) if reconcile else self.adapter.run(row, password)
                        if not self.store.demo:
                            self.store.save_account_password(self.current, password)
                        self.step = 'Ghi accounts.md'
                        # Once creation is verified, always persist before honoring a stop.
                        self.store.complete(self.current, evidence)
                        self.report('THÀNH CÔNG', 'Đã xác nhận và ghi vào accounts.md.', self.current, self.step)
                        if reconcile or self.pause_after_current.is_set():
                            break
                    complete = all(r['status'] == 'completed' for r in self.store.rows(self.batch))
                    self.store.set_batch(self.batch, 'completed' if complete else 'stopped')
                    if complete and not reconcile and not self.store.demo and not self.interrupt.is_set():
                        self.events.put(('batch_complete',))
                    self.report('THÀNH CÔNG' if complete else 'THÔNG TIN', ('Đã hoàn tất đợt.' if complete else 'Đã đối chiếu; chọn Tiếp tục để chạy phần còn lại.') + f' Thời gian tác vụ: {time.monotonic()-started:.1f} giây.')
                except Exception as exc:
                    safe = str(exc) if isinstance(exc, AppError) else f'Lỗi {type(exc).__name__} ở bước {self.step or "khởi động"}. Đã dừng; không tự thử lại. Kiểm tra kết nối, quyền ghi hoặc cửa sổ trình duyệt.'
                    status = 'needs_user' if isinstance(exc, (UserAction, Stopped)) else 'needs_review'
                    persistence_error = False
                    try:
                        if self.current:
                            self.store.record_error(self.current, self.step, safe, status)
                        self.store.set_batch(self.batch, 'stopped')
                        self.store.sync_markdown()
                    except Exception:
                        persistence_error = True
                    if persistence_error:
                        safe += ' Không đồng bộ được file kết quả; giữ nguyên dữ liệu hiện có và kiểm tra quyền ghi / thay đổi ngoài chương trình.'
                    self.report('CẢNH BÁO' if isinstance(exc, Stopped) else 'LỖI', safe, self.current, self.step)
                    self.report('THÔNG TIN', 'Đã dừng cả đợt. Không xử lý tài khoản tiếp theo.')
                    if not isinstance(exc, Stopped):
                        self.events.put(('error', safe))
                finally:
                    password = ''
                    if self.adapter:
                        self.adapter.drop_spare()
                    self.active.clear()
                    self.events.put(('idle',))
        finally:
            if self.adapter:
                try:
                    self.adapter.close()
                except Exception:
                    pass
            self.active.clear()
            self.events.put(('closed',))
