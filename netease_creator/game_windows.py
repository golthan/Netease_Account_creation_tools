import base64
import ctypes as c
import zlib
from ctypes import wintypes as w
from pathlib import Path

import psutil
from PIL import ImageGrab
from .launch_mask import MASK

user = c.windll.user32
kernel = c.windll.kernel32
advapi = c.windll.advapi32
kernel.OpenProcess.restype = w.HANDLE
kernel.GlobalAlloc.argtypes = [w.UINT, c.c_size_t]
kernel.GlobalAlloc.restype = kernel.GlobalLock.restype = w.HANDLE
kernel.GlobalLock.argtypes = kernel.GlobalUnlock.argtypes = kernel.GlobalFree.argtypes = [w.HANDLE]
user.SetClipboardData.argtypes = [w.UINT, w.HANDLE]
user.SetClipboardData.restype = w.HANDLE
user.GetClipboardSequenceNumber.restype = w.DWORD


def put_format(fmt, data):
    block = kernel.GlobalAlloc(2, len(data))
    if not block:
        raise MemoryError()
    try:
        ptr = kernel.GlobalLock(block)
        if not ptr:
            raise c.WinError()
        c.memmove(ptr, data, len(data))
        kernel.GlobalUnlock(block)
        if not user.SetClipboardData(fmt, block):
            raise c.WinError()
    except Exception:
        kernel.GlobalFree(block)
        raise


def clipboard(hwnd, text=None, expected=None):
    if not user.OpenClipboard(hwnd):
        raise c.WinError()
    try:
        if expected is not None and expected != user.GetClipboardSequenceNumber():
            raise ValueError()
        if not user.EmptyClipboard():
            raise c.WinError()
        if text is not None:
            fmt = user.RegisterClipboardFormatW('ExcludeClipboardContentFromMonitorProcessing')
            if not fmt:
                raise c.WinError()
            put_format(fmt, bytes(4))
            put_format(13, (text + '\0').encode('utf-16le'))
    finally:
        user.CloseClipboard()
    sequence = user.GetClipboardSequenceNumber()
    if text is not None and user.GetClipboardOwner() != hwnd:
        raise OSError('Clipboard changed')
    return sequence


user.GetForegroundWindow.restype = w.HWND
user.FindWindowW.restype = w.HWND
user.WindowFromPoint.argtypes = [w.POINT]
user.WindowFromPoint.restype = w.HWND
user.GetAsyncKeyState.restype = c.c_short
user.SetThreadDpiAwarenessContext.restype = c.c_void_p
user.SetThreadDpiAwarenessContext.argtypes = [c.c_void_p]
mask = zlib.decompress(base64.b64decode(MASK))


def owner(handle):
    pid = w.DWORD()
    user.GetWindowThreadProcessId(handle, c.byref(pid))
    try:
        return Path(psutil.Process(pid.value).exe())
    except (psutil.Error, OSError):
        return None


ADMIN_HINT = ('Launcher/game đang chạy bằng quyền Administrator nên Windows chặn chuột và phím từ chương trình. '
              'Đóng NetEase Account Creator rồi mở lại bằng chuột phải → Run as administrator.')


def elevated(pid=None):
    """True when the process runs as administrator; a token we may not read is treated as elevated."""
    handle = kernel.OpenProcess(0x1000, False, kernel.GetCurrentProcessId() if pid is None else pid)
    if not handle:
        return True
    token = w.HANDLE()
    try:
        if not advapi.OpenProcessToken(handle, 8, c.byref(token)):
            return True
        value, size = w.DWORD(), w.DWORD()
        ok = advapi.GetTokenInformation(token, 20, c.byref(value), 4, c.byref(size))
        kernel.CloseHandle(token)
        return bool(value.value) if ok else True
    finally:
        kernel.CloseHandle(handle)


def input_blocked(handle):
    """Windows silently drops our clicks and keys on a window of a process with higher rights."""
    pid = w.DWORD()
    user.GetWindowThreadProcessId(handle, c.byref(pid))
    return not elevated() and elevated(pid.value)


def game_running():
    return any((p.info['name'] or '').lower() == 'wwm.exe' for p in psutil.process_iter(['name']))


def launcher_window(path):
    handle = user.FindWindowW('Qt5152QWindowOwnDCIcon', 'Where Winds Meet')
    return handle if handle and owner(handle) == path else None


def matches(image):
    if abs(image.width / image.height - 1286 / 730) > .02:
        return False
    button = image.resize((1286, 730)).crop((990, 650, 1135, 674))
    actual = button.convert('L').point(lambda v: 255 if v < 120 else 0).tobytes()
    return sum(a != b for a, b in zip(mask, actual)) < 180


def click_enter(handle, path):
    previous = user.SetThreadDpiAwarenessContext(-4)
    try:
        if user.IsIconic(handle) or not matches(ImageGrab.grab(window=handle)):
            return False
        rect = w.RECT()
        user.GetWindowRect(handle, c.byref(rect))
        x = rect.left + round((rect.right - rect.left) * 1062 / 1286)
        y = rect.top + round((rect.bottom - rect.top) * 660 / 730)
        if user.WindowFromPoint(w.POINT(x, y)) != handle or owner(handle) != path:
            return False
        if user.GetForegroundWindow() != handle or user.GetAsyncKeyState(1) & 0x8000:
            return False
        if not user.SetCursorPos(x, y):
            return False
        if user.GetForegroundWindow() != handle or user.WindowFromPoint(w.POINT(x, y)) != handle:
            return False
        user.mouse_event(2, 0, 0, 0, 0)
        user.mouse_event(4, 0, 0, 0, 0)
        return True
    finally:
        if previous:
            user.SetThreadDpiAwarenessContext(previous)


class ManualClipboard:
    def __init__(self, root, status):
        self.root, self.status = root, status
        self.timer = self.sequence = None

    def cancel(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.sequence is not None:
            try:
                clipboard(self.root.winfo_id(), expected=self.sequence)
            except ValueError:
                pass  # The user has copied something else.
            except OSError:
                self.status.set('Clipboard đang bận. Hãy sao chép nội dung khác để xóa mật khẩu.')
            self.sequence = None

    def expire(self):
        self.timer = None
        self.status.set('Đã hết thời gian dán mật khẩu.')
        self.cancel()

    def copy(self, text, *, secret=False):
        if not text:
            self.status.set('Thiếu mật khẩu dùng chung ở tab Lập tài khoản.' if secret else 'Chưa chọn tài khoản.')
            return
        try:
            sequence = clipboard(self.root.winfo_id(), text)
        except (OSError, MemoryError):
            self.status.set('Không thể sao chép. Vui lòng thử lại.')
            return
        if self.timer is not None:
            self.root.after_cancel(self.timer)
        self.timer = self.sequence = None
        if secret:
            self.sequence = sequence
            self.timer = self.root.after(20000, self.expire)
            self.status.set('Đã sao chép mật khẩu. Dán trong 20 giây.')
        else:
            self.status.set('Đã sao chép tài khoản.')
