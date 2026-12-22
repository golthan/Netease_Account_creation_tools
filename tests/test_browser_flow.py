"""Exercise real Playwright selectors against a controlled UI, no real registrations."""
import json
from urllib.parse import urlparse

import pytest

from netease_creator import browser
from netease_creator.browser import BrowserAdapter
from netease_creator.core import Store, UserAction


HOME = '<img alt="nt_passport" onclick="window.open(\'https://passport.mpsdk.easebar.com/account/login\')" src="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'30\' height=\'30\'%3E%3C/svg%3E">'
LOGIN = '<a href="/account/register">Register</a>'
REGISTER = '''
<div id="form" class="area-select">
 <div class="basic-form-item">Country/Region<input value="Vietnam"></div>
 <input name="email"><input name="confirmEmail">
 <div class="extra-form-item">(*Required)<div class="check-box" onclick="this.classList.toggle('active')">Agree</div></div>
 <div class="resister-continue-button" onclick="next()">Continue</div>
</div>
<script>
let email;
async function next() {
 email=document.querySelector('[name=email]').value;
 const reply=await (await fetch('/api/send-code')).json();
 if(reply.slow){document.body.insertAdjacentHTML('beforeend','<div id="slow"><p>Slow connection. Please check your connection and try again.</p><div class="btn" onclick="this.parentNode.remove()">Confirm</div></div>');return;}
 document.getElementById('form').outerHTML=`<div class="check-code"><input name="code"><input name="nickname"><input name="hash_password" type="password"><input name="confirmPassword" type="password"><div class="resister-continue-button" onclick="finish()">Continue</div></div>`;
}
async function finish() {
 const name=document.querySelector('[name=nickname]').value;
 const code=document.querySelector('[name=code]').value;
 await fetch('/api/create', {method:'POST',body:JSON.stringify({name,code,email})});
 document.body.innerHTML=`<div class="register-success-container"><div class="username">${name}</div><div class="email">${email}</div></div>`;
}
</script>
'''


def make_adapter(tmp_path, dead=0, broken_homes=0, site='mailtemp.vn', dead_host='', slow=0):
    state = {'mail_sent': False, 'creates': [], 'mailboxes': 0, 'homes': 0, 'sends': 0}
    def route(request_route):
        request = request_route.request
        host = urlparse(request.url).hostname
        path = urlparse(request.url).path
        body = ''
        if host == 'account.wherewindsmeetgame.com':
            state['homes'] += 1
            body = HOME if state['homes'] > broken_homes else 'An unknown error occurred.'
        elif host == 'passport.mpsdk.easebar.com':
            if path.endswith('/login'):
                body = LOGIN
            elif path.endswith('/register'):
                body = REGISTER
            elif path == '/api/send-code':
                state['sends'] += 1
                state['mail_sent'] = state['sends'] > slow
                body = '{}' if state['mail_sent'] else '{"slow":1}'
            elif path == '/api/create':
                state['creates'].append(json.loads(request.post_data))
                body = '{}'
        elif host == 'mailtemp.vn':
            box = f'fixture{state["mailboxes"]}'
            body = (f'<section class="hero"><div class="address"><span class="local">{box}</span><span class="domain">@example.invalid</span></div></section>'
                    '<section class="inbox"><button aria-label="Làm mới hộp thư" onclick="location.reload()">refresh</button><div class="list">')
            if state['mail_sent'] and state['mailboxes'] > dead and host != dead_host:
                body += ('<div class="item" onclick="document.querySelector(\'.reader\').innerHTML=document.getElementById(\'msg\').innerHTML">'
                         '<span class="who">NetEase Games</span><span class="when">vừa xong</span><span class="subject">NetEase Games Account Email Verification</span>'
                         '<span class="code-cell">024817</span></div>')
            body += ('</div></section><section class="reader"></section>'
                     '<template id="msg"><header class="reader-head"><h2>NetEase Games Account Email Verification</h2>'
                     '<div class="meta"><span><b>NetEase Games</b> &lt;test@neteasegames.com&gt;</span></div></header>'
                     '<div class="reader-body"><pre>Your verification code is: *024817*</pre></div></template>')
        elif host == 'temp-mail.io':
            address = f'<input id="email" value="fixture{state["mailboxes"]}@example.invalid">'
            if '/message/' in path:
                body = address + '<div data-qa="message-page"><h2 data-qa="message-subject">NetEase Games Account Email Verification</h2><p>Your verification code is: *024817*</p></div>'
            else:
                body = address + '<button onclick="location.reload()">refresh</button>'
                if state['mail_sent'] and state['mailboxes'] > dead:
                    body += ('<div data-qa="message" onclick="location.href=\'/en/message/one\'"><div data-qa="heading"><div title="NetEase Games &lt;test@neteasegames.com&gt;">NetEase Games</div></div>'
                             '<span data-qa="message-subject">NetEase Games Account Email Verification</span><div class="message__body">Your verification code is: *024817*</div></div>')
        request_route.fulfill(status=200, body=body, content_type='text/html; charset=utf-8')

    class FixtureAdapter(BrowserAdapter):
        def create_context(self, state=None):
            super().create_context(state)
            mail['mailboxes'] += 1
            mail['mail_sent'] = False
            if broken_homes:
                self.context.set_default_timeout(1500)
            self.context.route('**/*', route)

    mail = state
    store = Store(tmp_path)
    batch = store.reserve(165, 1)
    adapter = FixtureAdapter(tmp_path, store, lambda: None, lambda *args: None, headless=True)
    adapter.mail_site = site
    return adapter, store, batch, state


@pytest.mark.parametrize('site', ['mailtemp.vn', 'temp-mail.io'])
def test_browser_form_mail_verification_and_success(tmp_path, site):
    adapter, store, batch, state = make_adapter(tmp_path, site=site)
    try:
        evidence = adapter.run(store.rows(batch)[0], 'test-only-password')
        store.complete('botgolthan165', evidence)
        assert state['creates'] == [{'name': 'botgolthan165', 'code': '024817', 'email': 'fixture1@example.invalid'}]
        # A resume after successful submit must not submit again.
        assert adapter.run(store.rows(batch)[0], 'test-only-password')
        assert len(state['creates']) == 1
        assert store.rows(batch)[0]['status'] == 'completed'
        assert 'test-only-password' not in store.path.read_text(encoding='utf-8')
    finally:
        adapter.close()
        store.close()


def test_dead_mailbox_is_replaced_for_the_same_username(tmp_path, monkeypatch):
    monkeypatch.setattr(browser, 'MAIL_WAIT', 1)
    adapter, store, batch, state = make_adapter(tmp_path, dead=1)
    try:
        # The fixture only shows new mail after the page refreshes, so reload it on every poll.
        original = adapter.mailbox_address
        def reload_then_read():
            if adapter.stage == 'waiting_code':
                adapter.mail.reload()
            return original()
        adapter.mailbox_address = reload_then_read
        assert adapter.run(store.rows(batch)[0], 'test-only-password')
        assert state['creates'] == [{'name': 'botgolthan165', 'code': '024817', 'email': 'fixture2@example.invalid'}]
        assert store.rows(batch)[0]['email'] == 'fixture2@example.invalid'
    finally:
        adapter.close()
        store.close()


def test_mailbox_attempts_are_limited_and_resume_after_restart_uses_a_new_one(tmp_path, monkeypatch):
    monkeypatch.setattr(browser, 'MAIL_WAIT', 1)
    adapter, store, batch, state = make_adapter(tmp_path, dead=99)
    try:
        with pytest.raises(UserAction, match='Đã thử 3 hộp thư'):
            adapter.run(store.rows(batch)[0], 'test-only-password')
        assert state['mailboxes'] == 4 and not state['creates']
        adapter.close()
        store.record_error('botgolthan165', 'Email', 'x', 'needs_user')
        with pytest.raises(UserAction):
            adapter.run(store.rows(batch)[0], 'test-only-password')
        assert store.rows(batch)[0]['email'] == 'fixture7@example.invalid'
        # Once the final submission is recorded, never hand out another mailbox.
        adapter.close()
        store.update('botgolthan165', submitted=1)
        used = state['mailboxes']
        with pytest.raises(UserAction, match='không tự gửi lại'):
            adapter.run(store.rows(batch)[0], 'test-only-password')
        assert state['mailboxes'] == used + 1 and not state['creates']
        assert store.rows(batch)[0]['email'] == 'fixture7@example.invalid'
    finally:
        adapter.close()
        store.close()


@pytest.mark.parametrize('broken_homes', [2, 99])
def test_failed_netease_page_is_reopened_with_the_same_mailbox(tmp_path, broken_homes):
    adapter, store, batch, state = make_adapter(tmp_path, broken_homes=broken_homes)
    try:
        if broken_homes == 2:
            assert adapter.run(store.rows(batch)[0], 'test-only-password')
            assert state['homes'] == 3 and len(state['creates']) == 1
        else:
            with pytest.raises(UserAction, match='Kiểm tra mạng'):
                adapter.run(store.rows(batch)[0], 'test-only-password')
            assert state['homes'] == browser.MAX_PAGE_OPENS and not state['creates']
            assert adapter.context.pages == [adapter.mail]
        assert state['mailboxes'] == 1
    finally:
        adapter.close()
        store.close()


def test_switching_mail_site_on_resume_takes_a_new_mailbox_from_that_site(tmp_path, monkeypatch):
    monkeypatch.setattr(browser, 'MAIL_WAIT', 1)
    monkeypatch.setattr(browser, 'MAX_MAILBOXES', 1)
    adapter, store, batch, state = make_adapter(tmp_path, dead_host='mailtemp.vn')
    try:
        with pytest.raises(UserAction):
            adapter.run(store.rows(batch)[0], 'test-only-password')
        monkeypatch.setattr(browser, 'MAIL_WAIT', 30)
        adapter.mail_site = 'temp-mail.io'
        assert adapter.run(store.rows(batch)[0], 'test-only-password')
        assert adapter.provider is browser.TempMailIO
        assert state['creates'] == [{'name': 'botgolthan165', 'code': '024817', 'email': f'fixture{state["mailboxes"]}@example.invalid'}]
    finally:
        adapter.close()
        store.close()


def test_slow_connection_popup_is_confirmed_and_the_form_continues(tmp_path):
    adapter, store, batch, state = make_adapter(tmp_path, slow=2)
    try:
        assert adapter.run(store.rows(batch)[0], 'test-only-password')
        assert state['sends'] == 3 and len(state['creates']) == 1 and state['mailboxes'] == 1
    finally:
        adapter.close()
        store.close()


def test_deleted_then_recreated_name_starts_from_a_new_mailbox(tmp_path, monkeypatch):
    monkeypatch.setattr(browser, 'MAX_SLOW_POPUPS', 0)
    adapter, store, batch, state = make_adapter(tmp_path, slow=1)
    try:
        with pytest.raises(UserAction, match='Slow connection'):
            adapter.run(store.rows(batch)[0], 'test-only-password')
        store.delete_accounts(['botgolthan165'])
        batch = store.reserve(165, 1)
        assert adapter.run(store.rows(batch)[0], 'test-only-password')
        assert state['creates'] == [{'name': 'botgolthan165', 'code': '024817', 'email': 'fixture2@example.invalid'}]
    finally:
        adapter.close()
        store.close()
