import pytest

from netease_creator.browser import BrowserAdapter
from netease_creator.core import UserAction


FORM = '''
<div class="area-select">
 <div class="basic-form-item">Country/Region
  <input id="country" value="" onfocus="if(window.ready)openOptions()">
  <div id="options" class="scroll-wrapper close" style="display:none">
   <button onclick="chooseVietnam()">Vietnam</button>
  </div>
 </div>
 <input name="email"><input name="confirmEmail">
 <div class="extra-form-item">(*Required)<div class="check-box" onclick="this.classList.add('active')">Agree</div></div>
 <button onclick="window.submitted=true">Continue</button>
</div>
<script>
window.ready=false; window.submitted=false; window.openCount=0;
function openOptions() {
 window.openCount++;
 document.getElementById('country').value='';
 document.getElementById('options').className='scroll-wrapper open';
 document.getElementById('options').style.display='block';
}
function chooseVietnam() {
 document.getElementById('country').value='Vietnam';
 document.getElementById('options').className='scroll-wrapper close';
 document.getElementById('options').style.display='none';
}
setTimeout(()=>{
 window.ready=true;
 document.getElementById('country').value='INITIAL_REGION';
 if(OPEN_ON_READY) document.getElementById('country').focus();
},350);
</script>
'''


@pytest.mark.parametrize('initial,already_open', [('Vietnam', False), ('Thailand', False), ('Vietnam', True)])
def test_country_load_race_and_dropdown_selection(tmp_path, initial, already_open):
    logs = []
    adapter = BrowserAdapter(tmp_path, None, lambda: None, lambda *args: logs.append(args), headless=True)
    adapter.start()
    try:
        adapter.page = adapter.browser.new_page()
        adapter.page.set_content(FORM.replace('INITIAL_REGION', initial).replace('OPEN_ON_READY', str(already_open).lower()))
        adapter.prepare_registration('fixture@example.invalid')
        assert adapter.region_ok
        assert adapter.page.locator('#country').input_value() == 'Vietnam'
        assert not adapter.page.locator('.scroll-wrapper.open').is_visible()
        assert adapter.page.locator('[name=email]').input_value() == 'fixture@example.invalid'
        assert adapter.page.locator('[name=confirmEmail]').input_value() == 'fixture@example.invalid'
        assert 'active' in adapter.page.locator('.check-box').get_attribute('class')
        assert not adapter.page.evaluate('window.submitted')
        if initial == 'Vietnam' and not already_open:
            assert adapter.page.evaluate('window.openCount') == 0
        assert len(logs) == 4
    finally:
        adapter.close()


def test_timeout_identifies_email_control_without_logging_value(tmp_path):
    logs = []
    adapter = BrowserAdapter(tmp_path, None, lambda: None, lambda *args: logs.append(args), headless=True)
    adapter.start()
    try:
        adapter.page = adapter.browser.new_page()
        adapter.page.set_default_timeout(100)
        adapter.page.set_content('<div class="area-select"><div class="basic-form-item">Country/Region<input value="Vietnam"></div></div>')
        with pytest.raises(UserAction, match='điền địa chỉ email') as exc:
            adapter.prepare_registration('private@example.invalid')
        assert 'private@example.invalid' not in str(exc.value)
        assert 'private@example.invalid' not in str(logs)
    finally:
        adapter.close()
