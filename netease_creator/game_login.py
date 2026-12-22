"""Log one account into Where Winds Meet the way the operator does, then close the game at the loading screen.

Screens are recognised by comparing fixed patches of the 1600x900-scaled game client with
patches cut from a recording. Clicks go only to a foreground wwm.exe window.
"""
import base64
import ctypes as c
import os
import time
import zlib
from ctypes import wintypes as w

import psutil
from PIL import Image, ImageChops, ImageGrab, ImageStat

from . import game_windows as game
from .core import AppError
from .game_templates import TEMPLATES

# Dialogs are drawn over the main menu, so they are checked first.
# 'menu' is the logo, which stays the same whether or not Start is highlighted.
# 'setup' is the back arrow every mode screen shows, before and after an option is picked.
# Limits sit between the match (<8) and non-match (>13) scores measured on the recording.
SCREENS = [('loading', 30), ('privacy', 20), ('saved_login', 20), ('login_form', 11), ('setup', 5), ('menu', 6)]
NEXT_LIMIT = 10
# Seconds before the same screen may be clicked again: the game shows the result of a click within ~0.5 s,
# but a second click on a screen that is fading out would land on the next one.
REPEAT = {'saved_login': 2, 'privacy': 2, 'setup': 1.5, 'setup_next': 1.5}
# Share of text pixels that differ from the recorded 'Start' word: at most 7 on every menu frame
# recorded, over 20 for any other word. Above the limit the menu button is not Start (Resume).
START_WORD_LIMIT = 15
POINTS = {'switch': (907, 553), 'account': (800, 418), 'password': (760, 468), 'login': (800, 557),
          'agree': (945, 660), 'start': (1385, 367), 'option': (265, 327), 'next': (1440, 840)}
REFERENCES = {name: Image.frombytes('L', size, zlib.decompress(base64.b64decode(data)))
              for name, (box, size, data) in TEMPLATES.items()}


def score(img, name):
    box, size, _ = TEMPLATES[name]
    return ImageStat.Stat(ImageChops.difference(img.crop(box).resize(size), REFERENCES[name])).mean[0]


def text_mask(img):
    return img.point(lambda v: 255 if v > 140 else 0)


def start_shown(img):
    box = TEMPLATES['start_word'][0]
    diff = ImageChops.difference(text_mask(img.crop(box)), text_mask(REFERENCES['start_word']))
    return ImageStat.Stat(diff).mean[0] / 2.55 < START_WORD_LIMIT


def detect(img):
    """Name the screen in a game client capture, or None."""
    img = img.convert('L').resize((1600, 900))
    for name, limit in SCREENS:
        if score(img, name) < limit:
            if name == 'menu' and not start_shown(img):
                return 'resume'
            return 'setup_next' if name == 'setup' and score(img, 'next') < NEXT_LIMIT else name
    return None


class LoginFlow:
    """Decide the next action for each recognised screen."""
    def __init__(self):
        self.logins = 0
        self.login_at = None
        self.menu_since = None
        self.setup_clicks = self.starts = self.nexts = 0
        self.agreed = False
        self.resume_since = None
        self.entered_at = None
        self.clicked = (None, 0)

    def step(self, screen, now):
        if screen in REPEAT:
            if screen == self.clicked[0] and now - self.clicked[1] < REPEAT[screen]:
                return None
            self.clicked = (screen, now)
        if screen not in ('menu', 'resume'):
            self.menu_since = None
        if screen != 'resume':
            self.resume_since = None
        if screen == 'loading':
            return 'done'
        if screen == 'privacy':
            self.agreed = True
            return 'agree'
        if screen == 'saved_login':
            return 'switch'
        if screen == 'login_form':
            if self.login_at is not None and now - self.login_at < 15:
                return None
            if self.logins >= 2:
                raise AppError('Đăng nhập không thành công sau 2 lần. Kiểm tra mật khẩu hoặc yêu cầu xác minh trong game.')
            self.logins += 1
            self.login_at = now
            return 'login'
        if screen in ('setup', 'setup_next'):
            # Enter Jianghu fades out slowly; a second click on the fading screen sends the game back to Start.
            if self.entered_at is not None and now - self.entered_at < 15:
                return None
            self.setup_clicks += 1
            if self.setup_clicks > 16:
                raise AppError('Kẹt ở màn chọn chế độ. Hãy xử lý trong game.')
            if screen == 'setup':
                return 'option'
            self.nexts += 1
            if self.nexts >= 4:  # Guidance, Controls, Difficulty, Social: the fourth is Enter Jianghu
                self.entered_at = now
            return 'next'
        if screen == 'resume' and self.logins:
            # Resume instead of Start: this account already has a character, so it was confirmed before.
            self.resume_since = self.resume_since if self.resume_since is not None else now
            return 'resumed' if now - self.resume_since >= 10 else None
        if screen in ('menu', 'resume'):
            self.menu_since = self.menu_since if self.menu_since is not None else now
            if not self.logins:
                # The game logged in on its own: never press Start for an account we did not type.
                if now - self.menu_since >= 20:
                    raise AppError('Game đang ở menu mà chưa qua bước đăng nhập. Có thể game tự đăng nhập tài khoản khác; hãy đăng xuất rồi thử lại.')
                return None
            # The privacy dialog opens by itself ~11 s after the menu returns; Start before it costs a second login (~20 s).
            # Once agreed nothing else is expected; a repeated Start gets the slower pace.
            if now - self.menu_since >= (12 if not self.agreed else 3 if self.starts else 1):
                self.starts += 1
                if self.starts > 3:
                    raise AppError('Bấm Start nhưng game không chuyển màn. Hãy xử lý trong game.')
                self.menu_since = None
                self.nexts, self.entered_at = 0, None
                return 'start'
        return None


user = c.windll.user32
user.GetForegroundWindow.restype = w.HWND
user.WindowFromPoint.argtypes = [w.POINT]
user.WindowFromPoint.restype = w.HWND
user.SetThreadDpiAwarenessContext.restype = c.c_void_p
user.SetThreadDpiAwarenessContext.argtypes = [c.c_void_p]
WNDENUMPROC = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


def is_game(handle):
    path = game.owner(handle) if handle else None
    return bool(path) and path.name.lower() == 'wwm.exe'


def game_window():
    found = []
    def visit(handle, _):
        if user.IsWindowVisible(handle) and not user.IsIconic(handle) and is_game(handle):
            rect = w.RECT()
            user.GetClientRect(handle, c.byref(rect))
            found.append((rect.right * rect.bottom, handle))
        return True
    user.EnumWindows(WNDENUMPROC(visit), 0)
    return max(found)[1] if found else None


def client_box(handle):
    rect, origin = w.RECT(), w.POINT(0, 0)
    user.GetClientRect(handle, c.byref(rect))
    user.ClientToScreen(handle, c.byref(origin))
    return origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom


def close_game():
    processes = [p for p in psutil.process_iter(['name']) if (p.info['name'] or '').lower() == 'wwm.exe']
    for p in processes:
        p.terminate()
    _, alive = psutil.wait_procs(processes, timeout=15)
    for p in alive:
        p.kill()


class Game:
    def __init__(self, stop, report, clip_window):
        self.stop, self.report, self.clip_window = stop, report, clip_window

    def wait(self, seconds):
        if self.stop.wait(seconds):
            raise AppError('Đã dừng tự vào game. Game vẫn để nguyên để bạn kiểm tra.')

    def front(self):
        """Return the game window and its client box when it is safe to look at and click."""
        handle = game_window()
        if not handle:
            return None
        if game.input_blocked(handle):
            raise AppError(game.ADMIN_HINT)
        if not is_game(user.GetForegroundWindow()):
            user.SetForegroundWindow(handle)
            return None
        box = client_box(handle)
        width, height = box[2] - box[0], box[3] - box[1]
        if width < 640 or abs(width / height - 16 / 9) > .03:
            raise AppError('Cửa sổ game cần tỉ lệ 16:9 (ví dụ 1600x900) để nhận diện nút.')
        return handle, box

    def click(self, box, name):
        x = box[0] + round(POINTS[name][0] * (box[2] - box[0]) / 1600)
        y = box[1] + round(POINTS[name][1] * (box[3] - box[1]) / 900)
        # Never click anything but the game, and never fight the operator's mouse.
        if not is_game(user.GetForegroundWindow()) or not is_game(user.WindowFromPoint(w.POINT(x, y))) or user.GetAsyncKeyState(1) & 0x8000:
            return False
        user.SetCursorPos(x, y)
        user.mouse_event(2, 0, 0, 0, 0)
        user.mouse_event(4, 0, 0, 0, 0)
        return True

    @staticmethod
    def keys(*codes):
        for code in codes:
            user.keybd_event(code, 0, 0, 0)
        for code in reversed(codes):
            user.keybd_event(code, 0, 2, 0)

    def type_into(self, box, field, text):
        if not self.click(box, field):
            return False
        self.wait(.3)
        self.keys(0x11, 0x41)  # Ctrl+A replaces whatever the field holds.
        game.clipboard(self.clip_window, text)
        try:
            self.keys(0x11, 0x56)  # Ctrl+V
            self.wait(.5)
        finally:
            game.clipboard(self.clip_window)
        return True

    def launch(self, launcher):
        handle = game.launcher_window(launcher)
        if handle:
            user.ShowWindow(handle, 9)
        else:
            os.startfile(str(launcher), cwd=str(launcher.parent))
        self.report('Đang mở launcher và tìm Enter Game.')
        deadline = time.monotonic() + 60
        while not game.game_running():
            if time.monotonic() > deadline:
                raise AppError('Không bấm được Enter Game trong 60 giây. Hãy mở game thủ công rồi thử lại.')
            handle = game.launcher_window(launcher)
            if handle:
                if game.input_blocked(handle):
                    raise AppError(game.ADMIN_HINT)
                if user.GetForegroundWindow() != handle:
                    user.SetForegroundWindow(handle)
                elif game.click_enter(handle, launcher):
                    self.wait(5)
            self.wait(1)

    def play(self, username, password, launcher):
        user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
        if game.game_running():
            raise AppError('Hãy tắt Where Winds Meet trước khi tự vào game, để không dùng nhầm tài khoản đang đăng nhập.')
        self.launch(launcher)
        flow, last_seen, deadline = LoginFlow(), time.monotonic(), time.monotonic() + 360
        self.report(f'Đang chờ màn hình đăng nhập cho {username}.')
        while True:
            now = time.monotonic()
            if now > deadline or now - last_seen > 120:
                raise AppError('Không nhận ra màn hình game trong thời gian chờ. Hãy kiểm tra cửa sổ game.')
            if not game.game_running():
                raise AppError('Game đã tắt trước khi vào được Giang Hồ.')
            front = self.front()
            screen = detect(ImageGrab.grab(bbox=front[1], all_screens=True)) if front else None
            if screen:
                last_seen = now
            action = flow.step(screen, now) if screen else None
            if action == 'resumed':
                self.report(f'{username} hiện nút Resume thay cho Start: tài khoản đã vào game trước đó. Đang tắt game.')
                close_game()
                return
            if action == 'done':
                self.report('Đã thấy màn hình tải sau Enter Jianghu. Đang tắt game.')
                close_game()
                return
            if action == 'login':
                done = self.type_into(front[1], 'account', username) and self.type_into(front[1], 'password', password) and self.click(front[1], 'login')
                if done:
                    self.report('Đã điền tài khoản, mật khẩu và bấm Log In.')
                else:
                    flow.logins -= 1
                    flow.login_at = None
                self.wait(3)
            elif action:
                self.click(front[1], action)
                self.wait({'start': 2, 'switch': 1.2, 'agree': 1}.get(action, .5))
            else:
                self.wait(.3)
