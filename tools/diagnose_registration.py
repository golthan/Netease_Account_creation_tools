"""Inspect and fill public registration controls without submitting the form."""
import os
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from netease_creator.browser import BrowserAdapter
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(ROOT / '.browsers')
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(locale='en-US', viewport={'width': 1100, 'height': 820})
    context.set_default_timeout(8000)
    context.set_default_navigation_timeout(30000)
    page = context.new_page()
    page.goto('https://account.wherewindsmeetgame.com/page/account-management/wherewindsmeet/home', wait_until='domcontentloaded')
    with context.expect_page() as popup:
        page.get_by_alt_text('nt_passport', exact=True).click()
    page = popup.value
    page.get_by_text('Register', exact=True).click()
    page.locator('input[name="email"]').wait_for()
    try:
        adapter = BrowserAdapter(ROOT / '.inspection' / 'form-probe', None, lambda: None, lambda *args: print(*args, flush=True))
        adapter.page = page
        adapter.prepare_registration('diagnostic@example.invalid')
        print('Vietnam confirmed:', adapter.region_ok, flush=True)
        print('Form filled. No submission made.', flush=True)
    except Exception as exc:
        print(type(exc).__name__, str(exc), flush=True)
        print('Visible form:', page.locator('.register-page-container').inner_text(), flush=True)
        print('Fields:', page.locator('input').evaluate_all('(els)=>els.map(e=>({name:e.name,type:e.type,placeholder:e.placeholder,disabled:e.disabled,readonly:e.readOnly}))'), flush=True)
    finally:
        (ROOT / '.inspection' / 'diagnose-register.html').write_text(page.content(), encoding='utf-8')
        page.screenshot(path=str(ROOT / '.inspection' / 'diagnose-register.png'))
        browser.close()
