import pytest
from PIL import Image, ImageOps

from netease_creator.core import AppError
from netease_creator.game_login import LoginFlow, REFERENCES, detect
from netease_creator.game_templates import TEMPLATES


def screen(*names, size=(1600, 900)):
    """A flat client capture with the named template patches drawn where the game shows them."""
    img = Image.new('L', (1600, 900), 128)
    for name in names:
        box = TEMPLATES[name][0]
        img.paste(REFERENCES[name].resize((box[2] - box[0], box[3] - box[1])), box[:2])
    return img.resize(size)


@pytest.mark.parametrize('names, expected', [
    ((), None),
    (('saved_login',), 'saved_login'),
    (('login_form', 'menu'), 'login_form'),  # the menu stays visible behind dialogs
    (('privacy', 'menu'), 'privacy'),
    (('menu', 'start_word'), 'menu'),
    (('menu',), 'resume'),  # no Start word on the button
    (('setup',), 'setup'),
    (('setup', 'next'), 'setup_next'),
    (('loading',), 'loading'),
])
def test_detect_screens(names, expected):
    assert detect(screen(*names)) == expected
    # Other 16:9 window sizes are scaled to the recorded 1600x900 client.
    assert detect(screen(*names, size=(1920, 1080))) == expected


def test_flow_follows_the_recorded_login():
    flow = LoginFlow()
    assert flow.step('saved_login', 0) == 'switch'
    assert flow.step('login_form', 2) == 'login'
    assert flow.step('login_form', 5) is None  # still submitting
    assert flow.step('menu', 8) is None  # the privacy dialog may still appear
    assert flow.step('privacy', 9) == 'agree'
    assert flow.step('menu', 11) is None
    assert flow.step('menu', 12) == 'start'
    assert flow.step('menu', 14) is None  # Start is still fading: do not press it again at once
    assert [flow.step(s, 20 + i) for i, s in enumerate(['setup', 'setup_next'] * 4)] == ['option', 'next'] * 4
    assert flow.step('setup_next', 30) is None  # Enter Jianghu is fading out: never click it twice
    assert flow.step('loading', 40) == 'done'


def test_flow_waits_for_the_privacy_dialog_after_login():
    flow = LoginFlow()
    assert flow.step('login_form', 0) == 'login'
    assert flow.step('menu', 3) is None
    assert flow.step('menu', 14.5) is None  # it opens ~11 s after the menu returns
    assert flow.step('menu', 15) == 'start'


def test_flow_never_clicks_a_mode_screen_twice_while_it_changes():
    flow = LoginFlow()
    assert flow.step('login_form', 0) == 'login'
    assert flow.step('setup', 20) == 'option'
    assert flow.step('setup', 20.5) is None
    assert flow.step('setup_next', 20.8) == 'next'
    assert flow.step('setup_next', 21.3) is None  # fading out
    assert flow.step('setup', 21.6) == 'option'
    assert flow.step('setup', 23.2) == 'option'  # the click was lost: try again
    assert flow.nexts == 1


def test_detect_resume_when_the_menu_button_is_not_start():
    img = screen('menu', 'start_word')
    assert detect(img) == 'menu'
    img.paste(ImageOps.invert(REFERENCES['start_word']), TEMPLATES['start_word'][0][:2])  # another word in that place
    assert detect(img) == 'resume'


def test_flow_closes_an_account_that_shows_resume():
    flow = LoginFlow()
    assert flow.step('login_form', 0) == 'login'
    assert flow.step('resume', 3) is None
    assert flow.step('menu', 5) is None  # Start flickered back: not sure yet
    assert flow.step('resume', 6) is None
    assert flow.step('resume', 15) is None
    assert flow.step('resume', 16) == 'resumed'


def test_flow_never_starts_an_account_it_did_not_log_in():
    flow = LoginFlow()
    assert flow.step('menu', 0) is None
    with pytest.raises(AppError, match='chưa qua bước đăng nhập'):
        flow.step('menu', 21)


def test_flow_stops_when_login_keeps_failing():
    flow = LoginFlow()
    assert flow.step('login_form', 0) == 'login'
    assert flow.step('login_form', 16) == 'login'
    with pytest.raises(AppError, match='Đăng nhập không thành công'):
        flow.step('login_form', 32)
