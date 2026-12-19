"""Read public registration UI without submitting an account."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(ROOT / '.browsers')
out = ROOT / '.inspection'
out.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(locale='en-US')
    page = context.new_page()
    page.goto('https://account.wherewindsmeetgame.com/page/account-management/wherewindsmeet/home', wait_until='domcontentloaded')
    page.wait_for_timeout(4000)
    (out / 'home.html').write_text(page.content(), encoding='utf-8')
    print('HOME', page.locator('body').inner_text()[:6000])
    print('LINKS', page.locator('a,button').evaluate_all('(els)=>els.map(e=>({text:e.innerText,href:e.href,cls:e.className}))'))
    page.screenshot(path=str(out / 'home.png'))
    try:
        with context.expect_page(timeout=12000) as popup:
            page.get_by_alt_text('nt_passport', exact=True).click(timeout=10000)
        login = popup.value
        login.wait_for_load_state('domcontentloaded')
        login.wait_for_timeout(2000)
        print('LOGIN', login.url, login.locator('body').inner_text()[:5000])
        (out / 'login.html').write_text(login.content(), encoding='utf-8')
        login.get_by_text('Register', exact=True).click()
        login.wait_for_timeout(2000)
        print('REGISTER', login.url, login.locator('body').inner_text()[:6000])
        print('INPUTS', login.locator('input,select,button').evaluate_all('(els)=>els.map(e=>({tag:e.tagName,type:e.type,name:e.name,id:e.id,placeholder:e.placeholder,text:e.innerText}))'))
        (out / 'register.html').write_text(login.content(), encoding='utf-8')
        login.screenshot(path=str(out / 'register.png'))
    except Exception as exc:
        print('INSPECT ERROR', type(exc).__name__, str(exc)[:500])
    mail = context.new_page()
    mail.goto('https://temp-mail.io/en', wait_until='domcontentloaded')
    mail.wait_for_timeout(4000)
    print('MAIL', mail.locator('body').inner_text()[:6000])
    print('MAIL INPUTS', mail.locator('input,button').evaluate_all('(els)=>els.map(e=>({tag:e.tagName,type:e.type,id:e.id,placeholder:e.placeholder,text:e.innerText}))'))
    (out / 'mail.html').write_text(mail.content(), encoding='utf-8')
    mail.screenshot(path=str(out / 'mail.png'))
    browser.close()
