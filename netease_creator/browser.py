from __future__ import annotations

import json
import hashlib
import os
import re
import sys
import time
from pathlib import Path
from contextlib import contextmanager
from urllib.parse import urlparse

from .core import AppError, UserAction, Secrets, app_directory

ACCOUNT_URL = 'https://account.wherewindsmeetgame.com/page/account-management/wherewindsmeet/home'
MAIL_URL = 'https://temp-mail.io/en'


def extract_code(text):
    codes = set(re.findall(r'(?:your\s+)?verification\s+code\s*(?:is)?\s*[:：]?\s*[*\s]*(\d{6})(?!\d)', text, re.I))
    if len(codes) != 1:
        raise UserAction('Không xác định được duy nhất một mã xác minh NetEase trong thư. Hãy kiểm tra hộp thư.')
    return codes.pop()


def configure_browser_path():
    base = Path(getattr(sys, '_MEIPASS', app_directory()))
    candidates = [app_directory() / 'browsers', base / 'browsers', app_directory() / '.browsers']
    for folder in candidates:
        if folder.is_dir():
            os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(folder)
            return
    raise AppError('Thiếu trình duyệt đi kèm. Hãy giải nén đầy đủ gói chương trình, gồm thư mục browsers.')


class BrowserAdapter:
    """Ordinary visible browser actions. No private API calls or challenge bypass."""
    def __init__(self, root, store, checkpoint, report, headless=False):
        self.root, self.store, self.checkpoint, self.report = root, store, checkpoint, report
        self.headless = headless
        self.secret_store = Secrets(root)
        self.pw = self.browser = self.context = self.mail = self.page = None
        self.name = ''
        self.stage = ''
        self.network_error = None
        self.region_ok = False
        self.baseline = set()
        self.message_open = False
        self.message_sender = ''

    def start(self):
        if self.browser:
            return
        configure_browser_path()
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        try:
            self.browser = self.pw.chromium.launch(headless=self.headless)
        except Exception:
            self.pw.stop()
            self.pw = None
            raise AppError('Không khởi động được trình duyệt đi kèm. Hãy kiểm tra gói chương trình và quyền chạy.') from None

    def response(self, response):
        host = urlparse(response.url).hostname or ''
        relevant = host == 'passport.mpsdk.easebar.com' or host.endswith('.temp-mail.io') or host == 'temp-mail.io'
        if relevant and response.request.resource_type in ('xhr', 'fetch', 'document') and response.status in (403, 429, 500, 502, 503, 504):
            self.network_error = f'Dịch vụ {host} trả HTTP {response.status}. Đã dừng; không tự gửi lại.'

    def check(self):
        self.checkpoint()
        if self.network_error:
            raise AppError(self.network_error)
        for page in (self.page, self.mail):
            if page is None:
                continue
            if page.is_closed():
                raise UserAction('Cửa sổ trình duyệt đã đóng. Cần khôi phục và đối chiếu trạng thái trước khi tiếp tục.')
            for frame in page.locator('iframe[src*="/bframe"], iframe[title*="challenge" i]').all():
                if frame.is_visible():
                    raise UserAction('Có CAPTCHA. Hãy xử lý trực tiếp trong trình duyệt rồi chọn Tiếp tục.')
        if self.page and not self.page.is_closed():
            errors = self.page.locator('.toast-text:visible, .The-input-component.error .hint:visible, .error-hint:visible')
            for error in errors.all():
                text = error.inner_text().strip()
                if text:
                    # Deliberately expose categories, not a raw server message.
                    if re.search(r'already|exist|taken|not available', text, re.I):
                        raise UserAction('Email hoặc username đã được sử dụng / không khả dụng. Đã dừng cả đợt.')
                    if re.search(r'code|verification', text, re.I):
                        raise UserAction('Dịch vụ báo lỗi xác minh. Hãy xem thông báo trong trình duyệt; không tự gửi lại mã.')
                    raise UserAction('Biểu mẫu đang báo lỗi. Hãy kiểm tra thông báo trong trình duyệt rồi xử lý trước khi tiếp tục.')

    def wait_for(self, condition, seconds, message):
        deadline = time.monotonic() + seconds
        while True:
            self.check()
            result = condition()
            if result:
                return result
            if time.monotonic() >= deadline:
                raise UserAction(message)
            target = self.page or self.mail
            if target and not target.is_closed():
                target.wait_for_timeout(200)
            else:
                time.sleep(.2)

    def save_session(self):
        if self.context:
            payload = {'state': self.context.storage_state(), 'stage': self.stage,
                       'mail_url': self.mail.url if self.mail else MAIL_URL,
                       'page_url': self.page.url if self.page else '',
                       'region_ok': self.region_ok, 'baseline': sorted(self.baseline),
                       'message_open': self.message_open, 'message_sender': self.message_sender}
            self.secret_store.write('session_' + self.name, json.dumps(payload))

    def advance(self, stage, status, label, **fields):
        self.stage = stage
        self.store.update(self.name, status=status, step=label, error='', **fields)
        self.save_session()
        self.report('THÔNG TIN', label, self.name, stage)

    def create_context(self, state=None):
        if self.context:
            self.context.close()
        self.context = self.browser.new_context(locale='en-US', storage_state=state, viewport={'width': 1100, 'height': 820})
        self.context.set_default_timeout(8000)
        self.context.set_default_navigation_timeout(25000)
        self.context.on('response', self.response)
        self.page = self.mail = None

    @contextmanager
    def form_action(self, label):
        from playwright.sync_api import TimeoutError as BrowserTimeout
        self.report('THÔNG TIN', label, self.name, label)
        self.check()
        try:
            yield
        except BrowserTimeout:
            raise UserAction(f'Hết thời gian chờ khi {label.lower()}. Form chưa sẵn sàng hoặc điều khiển không thao tác được. Đã dừng trước thao tác tiếp theo.') from None

    def prepare_registration(self, email):
        """Wait for asynchronously loaded country data; never submit here."""
        country_item = self.page.locator('.area-select .basic-form-item').filter(has_text='Country/Region')
        region = country_item.locator('input')
        dropdown = country_item.locator('.scroll-wrapper.open')
        with self.form_action('Kiểm tra và chọn quốc gia Vietnam'):
            self.wait_for(
                lambda: region.is_visible() and (dropdown.is_visible() or bool(region.input_value().strip())),
                30, 'Ô Country/Region chưa tải xong sau 30 giây. Đã dừng; chưa gửi form đăng ký.')
            if dropdown.is_visible() or region.input_value().strip() != 'Vietnam':
                if not dropdown.is_visible():
                    region.click()
                self.wait_for(lambda: dropdown.is_visible(), 10, 'Không mở được danh sách quốc gia. Đã dừng; chưa gửi form.')
                # A focused country input is a search box, not the selected value.
                region.fill('Vietnam')
                dropdown.get_by_role('button', name='Vietnam', exact=True).click()
            self.wait_for(lambda: region.input_value().strip() == 'Vietnam' and not dropdown.is_visible(),
                          10, 'Không xác nhận được lựa chọn Vietnam. Đã dừng trước khi gửi form.')
            self.region_ok = True
        with self.form_action('Điền địa chỉ email'):
            self.page.locator('input[name="email"]').fill(email)
        with self.form_action('Điền xác nhận email'):
            self.page.locator('input[name="confirmEmail"]').fill(email)
        with self.form_action('Chọn điều khoản bắt buộc'):
            required = self.page.locator('.extra-form-item').filter(has_text='(*Required)').locator('.check-box')
            if not re.search(r'\b(checked|active|selected)\b', required.get_attribute('class') or ''):
                required.click()
            if not re.search(r'\b(checked|active|selected)\b', required.get_attribute('class') or ''):
                raise AppError('Chưa xác nhận được ô điều khoản bắt buộc trên form.')
        self.check()

    def run(self, row, password):
        self.start()
        name = row['username']
        if self.name != name or not self.context or (self.page and self.page.is_closed()):
            self.name = name
            self.network_error = None
            session = self.secret_store.read('session_' + name)
            if row['status'] != 'planned' and session:
                saved = json.loads(session)
                self.create_context(saved['state'])
                self.stage, self.region_ok = saved['stage'], saved['region_ok']
                self.baseline = set(saved['baseline'])
                self.message_open = saved.get('message_open', False)
                self.message_sender = saved.get('message_sender', '')
                self.mail = self.context.new_page()
                self.mail.goto(saved['mail_url'], wait_until='domcontentloaded')
                self.page = self.context.new_page()
                if saved['page_url']:
                    self.page.goto(saved['page_url'], wait_until='domcontentloaded')
                if row['submitted']:
                    # A page reload cannot safely recreate the React success state.
                    raise UserAction('Phiên trước đã gửi yêu cầu đăng ký. Đã mở lại phiên để kiểm tra; không tự gửi lại. Dùng Đối chiếu tài khoản để xác minh bằng đăng nhập.')
            elif row['status'] != 'planned' and row['email']:
                raise UserAction('Không có phiên trình duyệt để khôi phục tài khoản này. Cần đối chiếu; không cấp email mới hoặc đăng ký lại.')
            else:
                self.create_context()
                self.stage = 'new'
                self.region_ok = False
                self.baseline = set()
                self.message_open = False
                self.message_sender = ''
        else:
            # Explicit user resume permits observing the service again, never replaying a submit.
            self.network_error = None

        if self.stage == 'new':
            self.report('THÔNG TIN', 'Đang lấy hộp thư mới.', name, 'Email')
            self.mail = self.context.new_page()
            self.mail.goto(MAIL_URL, wait_until='domcontentloaded')
            def read_email():
                loc = self.mail.locator('#email')
                value = loc.input_value() if loc.count() else ''
                return value if re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value) else None
            email = self.wait_for(read_email, 40, 'Không lấy được địa chỉ email. Hãy kiểm tra Temp Mail trong trình duyệt.')
            if any(r['email'] == email and r['username'] != name for r in self.store.rows()):
                raise AppError('Temp Mail trả về email đã được sử dụng trong danh sách. Đã dừng.')
            self.baseline = {self.message_key(item) for item in self.mail.locator('[data-qa="message"]').all()}
            self.advance('email_ready', 'email_ready', 'Đã lấy email và lưu phiên.', email=email)

        email = next(r for r in self.store.rows(row['batch_id']) if r['username'] == name)['email']
        if self.stage == 'email_ready':
            self.check()
            self.page = self.context.new_page()
            self.page.goto(ACCOUNT_URL, wait_until='domcontentloaded')
            with self.context.expect_page(timeout=15000) as popup:
                self.page.get_by_alt_text('nt_passport', exact=True).click()
            self.page = popup.value
            self.page.wait_for_load_state('domcontentloaded')
            self.check()
            self.page.get_by_text('Register', exact=True).click()
            self.wait_for(lambda: self.page.locator('input[name="email"]').is_visible(), 20, 'Không tìm thấy form đăng ký NetEase.')
            self.advance('form_ready', 'registering', 'Đã mở form đăng ký.')

        if self.stage == 'form_ready':
            self.prepare_registration(email)
            self.advance('email_submitted', 'waiting_email', 'Đang gửi yêu cầu mã xác minh.')
            self.page.locator('.area-select .resister-continue-button').click()

        if self.stage == 'email_submitted':
            self.wait_for(lambda: self.page.locator('input[name="code"]').is_visible(), 30, 'Chưa xác nhận được yêu cầu mã. Kiểm tra trình duyệt; chương trình không tự gửi lại.')
            self.advance('waiting_code', 'waiting_email', 'Đang chờ thư xác minh (tối đa 180 giây).')

        if self.stage == 'waiting_code':
            code = self.read_verification(email)
            self.check()
            self.page.locator('input[name="code"]').fill(code)
            self.page.locator('input[name="nickname"]').fill(name)
            self.page.locator('input[name="hash_password"]').fill(password)
            self.page.locator('input[name="confirmPassword"]').fill(password)
            self.check()
            if self.page.locator('input[name="nickname"]').input_value() != name:
                raise AppError('Username trong form không khớp mục tiêu.')
            # Persist intent before the irreversible submission. Never replay automatically.
            self.advance('final_submitted', 'registering', 'Đang gửi đăng ký; chờ xác nhận kết quả.', submitted=1)
            self.page.locator('.check-code .resister-continue-button').click()

        if self.stage == 'final_submitted':
            self.wait_for(lambda: self.page.locator('.register-success-container').is_visible(), 30, 'Chưa xác định được kết quả sau khi gửi đăng ký. Không gửi lại; hãy kiểm tra trang hiện tại hoặc Đối chiếu tài khoản.')
            box = self.page.locator('.register-success-container')
            if box.locator('.username').inner_text().strip() != name or box.locator('.email').inner_text().strip().lower() != email.lower() or not self.region_ok:
                raise AppError('Thông tin trên màn hình thành công không khớp username/email/vùng đã yêu cầu.')
            self.stage = 'verified'
            self.save_session()
            return 'Màn hình NetEase register-success-container xác nhận username/email; Vietnam đã được đọc lại trước khi gửi form.'
        if self.stage == 'verified':
            return 'Đã xác nhận màn hình đăng ký thành công trong phiên hiện tại; đồng bộ lại file kết quả.'
        raise UserAction('Trạng thái trình duyệt cần đối chiếu trước khi tiếp tục.')

    @staticmethod
    def message_key(item):
        # Stable across relative timestamp changes; never persist the OTP itself.
        subject = item.locator('[data-qa="message-subject"]').inner_text()
        sender = item.locator('[data-qa="heading"] [title]').first.get_attribute('title') or ''
        body = item.locator('.message__body').inner_text()
        return hashlib.sha256((sender + '\n' + subject + '\n' + body).encode()).hexdigest()

    def read_verification(self, email):
        deadline = time.monotonic() + 180
        next_refresh = time.monotonic() + 5
        while time.monotonic() < deadline:
            self.check()
            current_email = self.mail.locator('#email')
            if current_email.count() and current_email.input_value().lower() != email.lower():
                raise UserAction('Hộp thư hiện tại không khớp email đăng ký. Đã dừng để tránh lấy nhầm mã.')
            links = self.mail.locator('[data-qa="message"]')
            candidates = []
            for link in links.all():
                key = self.message_key(link)
                if key not in self.baseline and link.locator('[data-qa="message-subject"]').inner_text().strip() == 'NetEase Games Account Email Verification':
                    candidates.append(link)
            if len(candidates) > 1:
                raise UserAction('Có nhiều thư xác minh mới; cần kiểm tra để tránh nhập nhầm mã.')
            if candidates or self.message_open:
                if not self.message_open:
                    self.message_sender = candidates[0].locator('[data-qa="heading"] [title]').first.get_attribute('title') or ''
                    candidates[0].click()
                    self.mail.wait_for_load_state('domcontentloaded')
                    self.message_open = True
                    self.save_session()
                self.wait_for(lambda: self.mail.locator('[data-qa="message-page"] [data-qa="message-subject"]').is_visible(), 15, 'Không tải được nội dung thư xác minh.')
                text = self.mail.locator('[data-qa="message-page"]').inner_text()
                for frame in self.mail.frames[1:]:
                    try:
                        frame_text = frame.locator('body').inner_text(timeout=1000)
                        if re.search(r'verification\s+code', frame_text, re.I):
                            text += '\n' + frame_text
                    except Exception:
                        pass
                # Require a real sender address on an official domain, not only a display name.
                addresses = re.findall(r'[A-Za-z0-9._%+\-]+@([A-Za-z0-9.\-]+)', self.message_sender)
                trusted = ('neteasegames.com', 'netease.com', 'easebar.com')
                if not any(any(domain.lower() == host or domain.lower().endswith('.' + host) for host in trusted) for domain in addresses):
                    raise UserAction('Không đọc được địa chỉ người gửi NetEase để xác minh thư. Mở chi tiết người gửi trong Temp Mail rồi chọn Tiếp tục.')
                code = extract_code(text)
                self.report('THÔNG TIN', 'Đã đọc thư xác minh phù hợp; mã được giữ kín.', self.name, 'Xác minh')
                return code
            if time.monotonic() >= next_refresh:
                refresh = self.mail.get_by_role('button', name='refresh', exact=True)
                if refresh.is_visible():
                    self.check()
                    refresh.click()
                next_refresh = time.monotonic() + 5
            self.mail.wait_for_timeout(200)
        raise UserAction('Hết thời gian chờ thư (180 giây). Đã dừng cả đợt; không tự gửi lại mã.')

    def reconcile(self, row, password):
        """Verify the existing success screen, never register again."""
        self.start()
        self.name = row['username']
        self.network_error = None
        if not row['email']:
            raise UserAction('Tài khoản chưa có email gắn với tác vụ để đối chiếu.')
        saved_text = self.secret_store.read('session_' + self.name)
        if not saved_text:
            raise UserAction('Thiếu bằng chứng vùng từ phiên đăng ký; không thể tự xác nhận hoàn tất.')
        saved = json.loads(saved_text)
        if not saved.get('region_ok'):
            raise UserAction('Chưa có bằng chứng đã chọn Vietnam; không đánh dấu hoàn tất tự động.')
        # Prefer an existing, explicitly visible success state.
        if self.page and not self.page.is_closed() and self.page.locator('.register-success-container').is_visible():
            box = self.page.locator('.register-success-container')
            if box.locator('.username').inner_text().strip() == row['username'] and box.locator('.email').inner_text().strip().lower() == row['email'].lower():
                return 'Đối chiếu màn hình đăng ký thành công; username/email khớp, đã lưu bằng chứng Vietnam.'
        # Do not guess the account center profile DOM or interpret disappearance as success.
        raise UserAction('Chưa có màn hình thành công để tự đối chiếu. Giữ tài khoản ở diện cần kiểm tra; không đăng ký lại. Hãy đăng nhập và kiểm tra tài khoản, sau đó dùng Xác nhận đã đối chiếu trong ứng dụng.')

    def close(self):
        if self.context:
            try:
                self.save_session()
            except Exception:
                pass
        if self.browser:
            self.browser.close()
        if self.pw:
            self.pw.stop()
        self.pw = self.browser = self.context = self.page = self.mail = None


class DemoAdapter:
    def __init__(self, root, store, checkpoint, report, fail_at=None):
        self.store, self.checkpoint, self.report = store, checkpoint, report
        self.fail_at = fail_at

    def start(self):
        pass

    def run(self, row, password):
        self.checkpoint()
        name = row['username']
        self.store.update(name, email=f'{name}@example.invalid', status='registering', step='Mô phỏng')
        self.report('THÔNG TIN', 'MÔ PHỎNG: không truy cập dịch vụ hoặc tạo tài khoản thật.', name, 'Mô phỏng')
        for _ in range(4):
            self.checkpoint()
            time.sleep(.1)
        if row['sequence'] == self.fail_at:
            raise AppError('Lỗi mô phỏng để kiểm tra dừng cả đợt.')
        return 'MÔ PHỎNG — không phải tài khoản thật.'

    def reconcile(self, row, password):
        return self.run(row, password)

    def close(self):
        pass
