"""Exercise real Playwright selectors against a controlled UI, no real registrations."""
import json
from urllib.parse import urlparse

from netease_creator.browser import BrowserAdapter
from netease_creator.core import Store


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
 await fetch('/api/send-code');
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


def test_browser_form_mail_verification_and_success(tmp_path):
    state = {'mail_sent': False, 'creates': []}
    def route(request_route):
        request = request_route.request
        host = urlparse(request.url).hostname
        path = urlparse(request.url).path
        body = ''
        if host == 'account.wherewindsmeetgame.com':
            body = HOME
        elif host == 'passport.mpsdk.easebar.com':
            if path.endswith('/login'):
                body = LOGIN
            elif path.endswith('/register'):
                body = REGISTER
            elif path == '/api/send-code':
                state['mail_sent'] = True
                body = '{}'
            elif path == '/api/create':
                state['creates'].append(json.loads(request.post_data))
                body = '{}'
        elif host == 'temp-mail.io':
            if '/message/' in path:
                body = '<input id="email" value="fixture@example.invalid"><div data-qa="message-page"><h2 data-qa="message-subject">NetEase Games Account Email Verification</h2><p>NetEase Games</p><p>Your verification code is: *024817*</p></div>'
            else:
                body = '<input id="email" value="fixture@example.invalid"><button onclick="location.reload()">refresh</button>'
                if state['mail_sent']:
                    body += '<div data-qa="message" onclick="location.href=\'/en/message/one\'"><div data-qa="heading"><div title="NetEase Games &lt;test@neteasegames.com&gt;">NetEase Games</div></div><span data-qa="message-subject">NetEase Games Account Email Verification</span><div class="message__body">Your verification code is: *024817*</div></div>'
        request_route.fulfill(status=200, body=body, content_type='text/html')

    class FixtureAdapter(BrowserAdapter):
        def create_context(self, state=None):
            super().create_context(state)
            self.context.route('**/*', route)

    store = Store(tmp_path)
    batch = store.reserve(165, 1)
    adapter = FixtureAdapter(tmp_path, store, lambda: None, lambda *args: None, headless=True)
    try:
        evidence = adapter.run(store.rows(batch)[0], 'test-only-password')
        store.complete('botgolthan165', evidence)
        assert state['creates'] == [{'name': 'botgolthan165', 'code': '024817', 'email': 'fixture@example.invalid'}]
        # A resume after successful submit must not submit again.
        assert adapter.run(store.rows(batch)[0], 'test-only-password')
        assert len(state['creates']) == 1
        assert store.rows(batch)[0]['status'] == 'completed'
        assert 'test-only-password' not in store.path.read_text(encoding='utf-8')
    finally:
        adapter.close()
        store.close()
