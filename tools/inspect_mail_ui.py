import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(ROOT / '.browsers')
out = ROOT / '.inspection' / 'mail-assets'
out.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    def record(response):
        if '/_nuxt/' in response.url and response.url.endswith('.js') and response.status == 200:
            try:
                (out / response.url.rsplit('/', 1)[1]).write_bytes(response.body())
            except Exception:
                pass
    page.on('response', record)
    page.goto('https://temp-mail.io/en', wait_until='domcontentloaded')
    page.wait_for_timeout(6000)
    print('Email field populated:', bool(page.locator('#email').input_value()))
    for name in ('Bit_OzDW.js', 'C0DPV75q.js'):
        response = page.request.get('https://temp-mail.io/_nuxt/' + name)
        if response.ok:
            (out / name).write_bytes(response.body())
        print(name, response.status)
    print('JavaScript modules:', len(list(out.glob('*.js'))))
    browser.close()
