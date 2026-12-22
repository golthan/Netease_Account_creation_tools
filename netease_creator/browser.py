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
MAIL_WAIT = 180
MAX_MAILBOXES = 3
MAX_PAGE_OPENS = 6
MAX_NETWORK_RETRIES = 6
RETRY_PAUSE = 3  # seconds, multiplied by the attempt number
MAX_SLOW_POPUPS = 5
SPARE_LOAD = 15  # seconds a prepared form may take before the normal path is used
SPARE_LIFE = 180  # seconds a prepared mailbox stays usable


class MailboxError(UserAction):
    """The mailbox is unusable before final submission, so another one may be tried."""


class MailTempVN:
    url = 'https://mailtemp.vn/'
    hosts = ('mailtemp.vn',)
    items = '.inbox .list .item'

    @staticmethod
    def address(page):
        # The address is rendered as <span class=local> + <span class=domain>.
        loc = page.locator('.hero .address:not(.loading)')
        return re.sub(r'\s+', '', loc.inner_text()).lower() if loc.count() else ''

    @staticmethod
    def key_parts(item):
        return [item.locator(sel).first.inner_text() if item.locator(sel).count() else '' for sel in ('.who', '.subject', '.code-cell')]

    @staticmethod
    def subject(item):
        return item.locator('.subject').inner_text().strip()

    @staticmethod
    def open(page, item, wait):
        """Open a message; return (sender text, message text)."""
        item.click()
        head = page.locator('.reader .reader-head')
        wait(lambda: head.locator('h2').is_visible() and not page.locator('.reader .reader-body .empty').count())
        return head.locator('.meta').first.inner_text(), page.locator('.reader').inner_text()

    @staticmethod
    def refresh(page):
        return page.locator('.inbox button[aria-label="Làm mới hộp thư"]')


class TempMailIO:
    url = 'https://temp-mail.io/en'
    hosts = ('temp-mail.io',)
    items = '[data-qa="message"]'

    @staticmethod
    def address(page):
        loc = page.locator('#email')
        return loc.input_value().strip().lower() if loc.count() else ''

    @staticmethod
    def sender(item):
        return item.locator('[data-qa="heading"] [title]').first.get_attribute('title') or ''

    @classmethod
    def key_parts(cls, item):
        return [cls.sender(item), item.locator('[data-qa="message-subject"]').inner_text(), item.locator('.message__body').inner_text()]

    @staticmethod
    def subject(item):
        return item.locator('[data-qa="message-subject"]').inner_text().strip()

    @classmethod
    def open(cls, page, item, wait):
        # The sender address is only shown in the list; opening a message navigates away from it.
        sender = cls.sender(item)
        item.click()
        page.wait_for_load_state('domcontentloaded')
        wait(lambda: page.locator('[data-qa="message-page"] [data-qa="message-subject"]').is_visible())
        return sender, page.locator('[data-qa="message-page"]').inner_text()

    @staticmethod
    def refresh(page):
        return page.get_by_role('button', name='refresh', exact=True)


MAIL_SITES = {'mailtemp.vn': MailTempVN, 'temp-mail.io': TempMailIO}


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
        self.slow_popups = 0
        self.region_ok = False
        self.baseline = set()
        self.mail_site = 'mailtemp.vn'  # set by the runner from the UI choice
        self.provider = MailTempVN
        self.spare = None  # mailbox and empty form opened ahead for the next account
        self.expect_next = False  # set by the runner while more accounts follow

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

    def response(self, response, context=None):
        host = urlparse(response.url).hostname or ''
        relevant = host == 'passport.mpsdk.easebar.com' or any(host == h or host.endswith('.' + h) for site in MAIL_SITES.values() for h in site.hosts)
        if relevant and response.request.resource_type in ('xhr', 'fetch', 'document') and response.status in (403, 429, 500, 502, 503, 504):
            if self.spare and self.spare['context'] is context:
                self.spare['failed'] = True  # must not interrupt the account being registered now
                return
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
            self.dismiss_slow_popup()
            errors = self.page.locator('.toast-text:visible, .The-input-component.error .hint:visible, .error-hint:visible')
            for error in errors.all():
                text = error.inner_text().strip()
                if text:
                    # Deliberately expose categories, not a raw server message.
                    if re.search(r'already|exist|taken|not available', text, re.I):
                        # The username is only typed after the code arrives, so here it can only be the email.
                        if self.stage in ('form_ready', 'email_submitted'):
                            raise MailboxError('NetEase không chấp nhận email hiện tại.')
                        raise UserAction('Email hoặc username đã được sử dụng / không khả dụng. Đã dừng cả đợt.')
                    if re.search(r'code|verification', text, re.I):
                        raise UserAction('Dịch vụ báo lỗi xác minh. Hãy xem thông báo trong trình duyệt; không tự gửi lại mã.')
                    raise UserAction('Biểu mẫu đang báo lỗi. Hãy kiểm tra thông báo trong trình duyệt rồi xử lý trước khi tiếp tục.')

    def dismiss_slow_popup(self):
        # NetEase sometimes shows "Slow connection" for no real reason; Confirm closes it and the form keeps working.
        slow = self.page.get_by_text(re.compile('Slow connection', re.I))
        if not (slow.count() and slow.first.is_visible()):
            return
        self.slow_popups += 1
        if self.slow_popups > MAX_SLOW_POPUPS:
            raise UserAction(f'NetEase báo "Slow connection" {MAX_SLOW_POPUPS} lần với tài khoản này. Kiểm tra mạng rồi chọn Tiếp tục.')
        self.page.get_by_text('Confirm', exact=True).last.click()
        self.report('CẢNH BÁO', 'NetEase báo "Slow connection". Đã bấm Confirm và làm tiếp.', self.name, 'Slow connection')

    def wait_for(self, condition, seconds, message, error=UserAction):
        deadline = time.monotonic() + seconds
        while True:
            self.check()
            result = condition()
            if result:
                return result
            if time.monotonic() >= deadline:
                raise error(message)
            target = self.page or self.mail
            if target and not target.is_closed():
                target.wait_for_timeout(200)
            else:
                time.sleep(.2)

    def pause(self, seconds):
        """Wait while still honouring Stop."""
        end = time.monotonic() + seconds
        self.wait_for(lambda: time.monotonic() >= end, seconds + 60, '')

    def save_session(self):
        if self.context:
            payload = {'state': self.context.storage_state(), 'stage': self.stage,
                       'mail_url': self.mail.url if self.mail else self.provider.url,
                       'page_url': self.page.url if self.page else '',
                       'region_ok': self.region_ok, 'baseline': sorted(self.baseline)}
            self.secret_store.write('session_' + self.name, json.dumps(payload))

    def advance(self, stage, status, label, **fields):
        self.stage = stage
        self.store.update(self.name, status=status, step=label, error='', **fields)
        self.save_session()
        self.report('THÔNG TIN', label, self.name, stage)

    def create_context(self, state=None):
        if self.context:
            self.context.close()
        self.context = self.new_context(state)
        self.page = self.mail = None

    def new_context(self, state=None):
        context = self.browser.new_context(locale='en-US', storage_state=state, viewport={'width': 1100, 'height': 820})
        context.set_default_timeout(8000)
        context.set_default_navigation_timeout(25000)
        context.on('response', lambda response: self.response(response, context))
        return context

    def prepare_next(self):
        """Open the next mailbox and empty form a step at a time while the current account waits. Never fills or sends anything."""
        from playwright.sync_api import Error as BrowserError
        if (self.spare['failed'] or self.spare['ready']) if self.spare else not self.expect_next:
            return
        try:
            if not self.spare:
                self.spare = {'context': None, 'site': self.mail_site, 'born': time.monotonic(), 'clicked': False, 'registered': False, 'ready': False, 'failed': False}
                context = self.spare['context'] = self.new_context()
                for url in (MAIL_SITES[self.mail_site].url, ACCOUNT_URL):
                    # Unlike goto, this does not hold up the current account while the page loads.
                    context.new_page().evaluate('url => { location.href = url }', url)
                return
            spare, pages = self.spare, self.spare['context'].pages
            if len(pages) == 2 and not spare['clicked']:
                icon = pages[1].get_by_alt_text('nt_passport', exact=True)
                if icon.is_visible():
                    spare['clicked'] = True
                    icon.click(timeout=1000, no_wait_after=True)
            elif len(pages) == 3 and not spare['registered']:
                register = pages[2].get_by_text('Register', exact=True)
                if register.is_visible():
                    spare['registered'] = True
                    register.click(timeout=1000, no_wait_after=True)
            elif len(pages) == 3:
                spare['ready'] = pages[2].locator('input[name="email"]').is_visible() and '@' in MAIL_SITES[spare['site']].address(pages[0])
        except BrowserError:
            pass  # still loading; a spare that never gets ready is dropped by take_spare

    def take_spare(self):
        """Use the prepared mailbox and form for this account. False means open them the normal way."""
        from playwright.sync_api import Error as BrowserError
        spare = self.spare
        if not spare or not spare['context'] or spare['site'] != self.mail_site:
            self.drop_spare()
            return False
        while not spare['ready'] and not spare['failed'] and time.monotonic() - spare['born'] < SPARE_LOAD:
            self.check()
            self.prepare_next()
            try:
                # Waiting on the page itself is what lets Playwright notice the popup.
                spare['context'].pages[0].wait_for_timeout(100)
            except (BrowserError, IndexError):
                spare['failed'] = True  # its window was closed
        pages = spare['context'].pages
        if not spare['ready'] or spare['failed'] or len(pages) != 3 or time.monotonic() - spare['born'] > SPARE_LIFE:
            self.drop_spare()
            return False
        self.spare = None
        self.context.close()
        self.context, self.mail, self.page = spare['context'], pages[0], pages[2]
        return True

    def drop_spare(self):
        spare, self.spare = self.spare, None
        if spare and spare['context']:
            try:
                spare['context'].close()
            except Exception:
                pass  # the browser is already gone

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

    def open_registration(self):
        """Open the NetEase form; nothing has been sent yet, so a failed page load is safe to repeat."""
        from playwright.sync_api import Error as BrowserError, TimeoutError as BrowserTimeout
        for attempt in range(1, MAX_PAGE_OPENS + 1):
            self.check()
            try:
                self.page = self.context.new_page()
                self.page.goto(ACCOUNT_URL, wait_until='domcontentloaded')
                with self.context.expect_page(timeout=15000) as popup:
                    self.page.get_by_alt_text('nt_passport', exact=True).click()
                self.page = popup.value
                self.page.wait_for_load_state('domcontentloaded')
                self.check()
                self.page.get_by_text('Register', exact=True).click()
                self.wait_for(lambda: self.page.locator('input[name="email"]').is_visible(), 20, 'Form did not load', BrowserTimeout)
                return
            except BrowserError:
                self.page = None
                for tab in self.context.pages:
                    if tab != self.mail:
                        tab.close()
            if attempt < MAX_PAGE_OPENS:
                self.report('CẢNH BÁO', f'Trang NetEase không tải được. Mở lại tab mới (lần {attempt + 1}/{MAX_PAGE_OPENS}).', self.name, 'Mở lại trang')
                self.pause(RETRY_PAUSE * attempt)
        raise UserAction(f'Đã mở trang NetEase {MAX_PAGE_OPENS} lần nhưng không tải được form đăng ký. Kiểm tra mạng rồi chọn Tiếp tục.')

    def reset_mailbox(self):
        # The site is fixed per mailbox, so a mailbox in use keeps being read from its own site.
        self.provider = MAIL_SITES[self.mail_site]
        self.create_context()
        self.stage = 'new'
        self.region_ok = False
        self.baseline = set()

    def run(self, row, password):
        from playwright.sync_api import Error as BrowserError
        attempt = drops = 0
        while True:
            try:
                return self.register(row, password)
            except BrowserError as exc:
                closed = not self.browser or not self.browser.is_connected() or any(p and p.is_closed() for p in (self.page, self.mail))
                # Once the registration was sent, or if the window was closed, only the user may continue.
                if row['submitted'] or self.stage in ('final_submitted', 'verified') or closed:
                    raise
                drops += 1
                code = re.search(r'net::\w+', str(exc))
                reason = 'Mất kết nối tới trang web' + (f' ({code.group()})' if code else '') + '.'
                self.reset_mailbox()
                if drops > MAX_NETWORK_RETRIES:
                    raise UserAction(f'{reason} Đã thử lại {MAX_NETWORK_RETRIES} lần. Kiểm tra mạng rồi chọn Tiếp tục.') from None
                self.report('CẢNH BÁO', f'{reason} Tự thử lại với mail mới (lần {drops}/{MAX_NETWORK_RETRIES}).', row['username'], 'Thử lại')
                self.pause(RETRY_PAUSE * drops)
            except MailboxError as exc:
                attempt += 1
                # Leave a clean state even on the last attempt, so a resume starts with a new mailbox.
                self.reset_mailbox()
                if attempt == MAX_MAILBOXES:
                    raise UserAction(f'{exc} Đã thử {MAX_MAILBOXES} hộp thư nên dừng cả đợt. Chọn Tiếp tục để thử với mail mới.') from None
                self.report('CẢNH BÁO', f'{exc} Bỏ mail này, lấy mail mới (lần {attempt + 1}/{MAX_MAILBOXES}).', row['username'], 'Đổi mail')

    def register(self, row, password):
        self.start()
        name = row['username']
        mail_closed = self.mail and self.mail.is_closed() and not row['submitted']
        site_changed = self.provider is not MAIL_SITES[self.mail_site] and not row['submitted']
        # The account was deleted and reserved again: the open form belongs to the old attempt.
        recreated = self.stage != 'new' and not row['email']
        if self.name != name or recreated or not self.context or (self.page and self.page.is_closed()) or mail_closed or site_changed:
            self.name = name
            self.network_error = None
            self.slow_popups = 0
            session = self.secret_store.read('session_' + name)
            if not row['submitted']:
                # Nothing was registered and a reloaded form has lost its code field: start over with a new mailbox.
                self.reset_mailbox()
            elif session:
                saved = json.loads(session)
                self.create_context(saved['state'])
                self.stage, self.region_ok = saved['stage'], saved['region_ok']
                self.baseline = set(saved['baseline'])
                self.mail = self.context.new_page()
                self.mail.goto(saved['mail_url'], wait_until='domcontentloaded')
                self.page = self.context.new_page()
                if saved['page_url']:
                    self.page.goto(saved['page_url'], wait_until='domcontentloaded')
                # A page reload cannot safely recreate the React success state.
                raise UserAction('Phiên trước đã gửi yêu cầu đăng ký. Đã mở lại phiên để kiểm tra; không tự gửi lại. Dùng Đối chiếu tài khoản để xác minh bằng đăng nhập.')
            else:
                raise UserAction('Không có phiên trình duyệt để khôi phục tài khoản này. Cần đối chiếu; không cấp email mới hoặc đăng ký lại.')
        else:
            # Explicit user resume permits observing the service again, never replaying a submit.
            self.network_error = None

        if self.stage == 'new':
            self.report('THÔNG TIN', 'Đang lấy hộp thư mới.', name, 'Email')
            if not self.take_spare():
                self.mail = self.context.new_page()
                self.mail.goto(self.provider.url, wait_until='domcontentloaded')
            def read_email():
                value = self.mailbox_address()
                return value if re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value) else None
            email = self.wait_for(read_email, 40, f'Không lấy được địa chỉ email từ {self.mail_site}.', MailboxError)
            if any(r['email'] == email and r['username'] != name for r in self.store.rows()):
                raise AppError('Trang mail trả về email đã được sử dụng trong danh sách. Đã dừng.')
            self.baseline = {self.message_key(item) for item in self.mail.locator(self.provider.items).all()}
            self.advance('email_ready', 'email_ready', 'Đã lấy email và lưu phiên.', email=email)

        email = next(r for r in self.store.rows(row['batch_id']) if r['username'] == name)['email']
        if self.stage == 'email_ready':
            if not (self.page and self.page.locator('input[name="email"]').is_visible()):
                self.open_registration()
            self.advance('form_ready', 'registering', 'Đã mở form đăng ký.')

        if self.stage == 'form_ready':
            self.prepare_registration(email)
            self.advance('email_submitted', 'waiting_email', 'Đang gửi yêu cầu mã xác minh.')
            self.page.locator('.area-select .resister-continue-button').click()

        if self.stage == 'email_submitted':
            seen, retry_at = self.slow_popups, None
            def code_ready():
                nonlocal seen, retry_at
                self.prepare_next()
                if self.page.locator('input[name="code"]').is_visible():
                    return True
                if self.slow_popups != seen:
                    seen, retry_at = self.slow_popups, time.monotonic() + 3
                # The popup cancelled the request: press Continue again if the form is still there.
                button = self.page.locator('.area-select .resister-continue-button')
                if retry_at and time.monotonic() >= retry_at and button.is_visible():
                    retry_at = None
                    button.click()
                return False
            self.wait_for(code_ready, 60, 'Chưa xác nhận được yêu cầu mã. Kiểm tra trình duyệt; chương trình không tự gửi lại.')
            self.advance('waiting_code', 'waiting_email', f'Đang chờ thư xác minh (tối đa {MAIL_WAIT} giây).')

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
            self.wait_for(lambda: self.prepare_next() or self.page.locator('.register-success-container').is_visible(), 30, 'Chưa xác định được kết quả sau khi gửi đăng ký. Không gửi lại; hãy kiểm tra trang hiện tại hoặc Đối chiếu tài khoản.')
            box = self.page.locator('.register-success-container')
            if box.locator('.username').inner_text().strip() != name or box.locator('.email').inner_text().strip().lower() != email.lower() or not self.region_ok:
                raise AppError('Thông tin trên màn hình thành công không khớp username/email/vùng đã yêu cầu.')
            self.stage = 'verified'
            self.save_session()
            return 'Màn hình NetEase register-success-container xác nhận username/email; Vietnam đã được đọc lại trước khi gửi form.'
        if self.stage == 'verified':
            return 'Đã xác nhận màn hình đăng ký thành công trong phiên hiện tại; đồng bộ lại file kết quả.'
        raise UserAction('Trạng thái trình duyệt cần đối chiếu trước khi tiếp tục.')

    def mailbox_address(self):
        return self.provider.address(self.mail)

    def message_key(self, item):
        # Stable across relative timestamp changes; never persist the OTP itself.
        return hashlib.sha256('\n'.join(self.provider.key_parts(item)).encode()).hexdigest()

    def read_verification(self, email):
        deadline = time.monotonic() + MAIL_WAIT
        next_refresh = time.monotonic() + 5
        while time.monotonic() < deadline:
            self.check()
            self.prepare_next()
            current = self.mailbox_address()
            if current and current != email.lower():
                raise MailboxError('Hộp thư hiện tại không khớp email đăng ký.')
            candidates = [item for item in self.mail.locator(self.provider.items).all()
                          if self.message_key(item) not in self.baseline
                          and self.provider.subject(item) == 'NetEase Games Account Email Verification']
            if len(candidates) > 1:
                raise UserAction('Có nhiều thư xác minh mới; cần kiểm tra để tránh nhập nhầm mã.')
            if candidates:
                sender, text = self.provider.open(self.mail, candidates[0], lambda ready: self.wait_for(ready, 15, 'Không tải được nội dung thư xác minh.'))
                for frame in self.mail.frames[1:]:
                    try:
                        frame_text = frame.locator('body').inner_text(timeout=1000)
                        if re.search(r'verification\s+code', frame_text, re.I):
                            text += '\n' + frame_text
                    except Exception:
                        pass
                # Require a real sender address on an official domain, not only a display name.
                addresses = re.findall(r'[A-Za-z0-9._%+\-]+@([A-Za-z0-9.\-]+)', sender)
                trusted = ('neteasegames.com', 'netease.com', 'easebar.com')
                if not any(any(domain.lower() == host or domain.lower().endswith('.' + host) for host in trusted) for domain in addresses):
                    raise UserAction('Không đọc được địa chỉ người gửi NetEase để xác minh thư. Kiểm tra thư trong trang mail rồi chọn Tiếp tục.')
                code = extract_code(text)
                self.report('THÔNG TIN', 'Đã đọc thư xác minh phù hợp; mã được giữ kín.', self.name, 'Xác minh')
                return code
            if time.monotonic() >= next_refresh:
                refresh = self.provider.refresh(self.mail)
                if refresh.is_visible() and refresh.is_enabled():
                    self.check()
                    refresh.click()
                next_refresh = time.monotonic() + 5
            self.mail.wait_for_timeout(200)
        raise MailboxError(f'Hết thời gian chờ thư ({MAIL_WAIT} giây).')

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

    def drop_spare(self):
        pass

    def close(self):
        pass
