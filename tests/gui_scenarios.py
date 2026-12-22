import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import time
import tkinter as tk
import gc
import pytest

from netease_creator.browser import DemoAdapter
from netease_creator.ui import Application


def pump(root, condition, seconds=10):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        root.update()
        time.sleep(.02)
    root.update()
    assert condition()


def test_game_queue_advances_after_save_only(tmp_path, monkeypatch):
    from tkinter import ttk
    root = tk.Tk()
    root.withdraw()
    app = Application(root, tmp_path, smoke=True)
    for prefix, start in [('first', 300), ('second', 1)]:
        app.store.reserve(start, 1, prefix)
        app.store.complete(prefix + str(start), 'fixture')
    app.tabs.select(app.game_tab)
    root.update()
    def widgets(parent):
        for child in parent.winfo_children():
            yield child
            yield from widgets(child)
    def widget(kind):
        return next(w for w in widgets(app.game_tab) if type(w) is kind)
    assert app.current_choice.get() == 'first300'
    assert not any(type(w) is ttk.Checkbutton for w in widgets(app.game_tab))
    from unittest.mock import Mock
    clip = Mock()
    monkeypatch.setattr(app, 'clip', clip)
    monkeypatch.setattr('netease_creator.game_windows.game_running', lambda: True)
    app.password.set('dummy')
    buttons = {w['text']: w for w in widgets(app.game_tab) if isinstance(w, ttk.Button)}
    buttons['Mở launcher và bấm Enter Game'].invoke()
    assert not clip.mock_calls
    buttons['Sao chép tài khoản'].invoke()
    clip.copy.assert_called_once_with('first300')
    clip.reset_mock()
    choice = app.current_choice
    choice.current(1)
    choice.event_generate('<<ComboboxSelected>>')
    root.update()
    clip.cancel.assert_called()
    clip.copy.assert_not_called()
    buttons['Sao chép tài khoản'].invoke()
    clip.copy.assert_called_once_with('second1')
    clip.reset_mock()
    buttons['Sao chép mật khẩu'].invoke()
    clip.copy.assert_called_once_with('dummy', secret=True)
    choice.current(0)
    clip.reset_mock()
    save = next(w for w in widgets(app.game_tab) if isinstance(w, ttk.Button) and 'Chuyển tiếp' in w['text'])
    save.invoke()
    clip.cancel.assert_called()
    clip.copy.assert_not_called()
    assert app.current_choice.get() == 'second1'
    assert app.wwm_tree.item('first300','values')[1] == 'Đã xác nhận'
    assert app.store.game_accounts()[0]['game_id'] is None
    app.store.reserve(20, 1, 'first')
    app.store.complete('first20', 'fixture')
    app.render_wwm()
    assert app.wwm_tree.get_children() == ('first20', 'first300', 'second1')
    app.note_text.insert('1.0', 'đang gõ')
    next(w for w in widgets(app.game_tab) if isinstance(w, ttk.Button) and 'Sắp xếp' in w['text']).invoke()
    assert app.wwm_tree.get_children() == app.current_choice['values'] == ('second1', 'first20', 'first300')
    assert app.current_name.get() == 'second1' and 'đang gõ' in app.note_text.get('1.0', 'end')
    app.save_ui_settings()
    from netease_creator.storage import preferences
    assert preferences(tmp_path)['sort_by_number'] is True
    app.close()
    app.runner.thread.join(3)
    app.poll()


def test_gui_demo_mode_stop_resume_filter_clear(tmp_path):
    root = tk.Tk()
    root.withdraw()
    app = Application(root, tmp_path, smoke=True)
    app.tabs.select(app.game_tab)
    root.update()

    assert app.game_tab.winfo_children()
    app.tabs.select(app.registration_tab)
    app.prefix.set('newname')
    assert 'newname165' in app.range_label['text']
    app.prefix.set('botgolthan')
    app.mode.set(True)
    app.change_mode()
    pump(root, lambda: not app.mode_changing)
    assert app.store.root == tmp_path / '.demo'
    app.runner.adapter_factory = lambda *args: DemoAdapter(*args, fail_at=166)
    app.start.set('165')
    app.count.set('3')
    app.begin()
    assert str(app.inputs[0]['state']) == 'disabled'
    pump(root, lambda: not app.runner.active.is_set() and bool(app.error_label['text']))
    assert [r['status'] for r in app.store.rows(app.batch)] == ['completed', 'needs_review', 'planned']
    app.filter.set('Thông tin')
    app.render_logs()
    assert '[LỖI]' not in app.log_text.get('1.0', 'end')
    assert app.error_label['text']
    app.table.selection_set('botgolthan167')
    app.delete_selected()
    assert app.table.get_children() == ('botgolthan165', 'botgolthan166')
    app.runner.adapter.fail_at = None
    app.resume()
    pump(root, lambda: not app.runner.active.is_set() and str(app.buttons['Bắt đầu']['state']) == 'normal')
    assert len(app.table.get_children()) == 2
    assert all(r['status'] == 'completed' for r in app.store.rows(app.batch))
    app.batch = app.store.reserve(170, 2)
    app.delete_unfinished()
    assert not app.batch and not app.table.get_children() and app.start.get() == '167'
    before = app.store.path.read_bytes()
    app.clear_logs()
    assert not app.logs.rows
    assert app.store.path.read_bytes() == before
    assert '| botgolthan165 |' not in (tmp_path / 'accounts.md').read_text(encoding='utf-8')
    app.close()
    end = time.monotonic() + 5
    while app.runner.thread.is_alive() and time.monotonic() < end:
        root.update()
        time.sleep(.02)
    root.update()


def test_wwm_mini_restore_and_demo_password_isolation(tmp_path):
    from netease_creator.core import Secrets
    from netease_creator.storage import backup
    root = tk.Tk()
    root.withdraw()
    app = Application(root, tmp_path, smoke=True)
    app.settings['auto_backup'] = False
    app.store.reserve(165, 2)
    for name in ('botgolthan165', 'botgolthan166'):
        app.store.complete(name, 'fixture')
    Secrets(tmp_path).write('password', 'real-fixture-secret')
    app.tabs.select(app.game_tab)
    root.update()
    assert app.current_name.get() == 'botgolthan165'
    # Same-second fixture batches have no order, so close the finished one as the runner would.
    app.store.set_batch(app.store.unfinished()[0]['id'], 'completed')
    work = app.store.reserve(170, 2)
    app.tabs.select(app.overview_tab)
    app.hand_over_work((work,), tmp_path / 'work.json')
    assert work not in {b['id'] for b in app.store.all_batches()} and app.start.get() == '172'
    app.receive_work(tmp_path / 'work.json')
    assert app.batch == work and len(app.table.get_children()) == 2
    app.store.delete_accounts(['botgolthan170', 'botgolthan171'])
    app.tabs.select(app.game_tab)
    root.update()
    archive = backup(app.store)
    app.open_mini()
    app.wwm_change('skipped')
    assert app.current_name.get() == 'botgolthan166'
    app.undo_current()
    assert app.current_name.get() == 'botgolthan165'
    app.search.set('166')
    app.render_wwm()
    assert app.wwm_tree.get_children() == ('botgolthan166',)
    app.wwm_change('confirmed')
    app.restore_backup(archive)
    pump(root, lambda: not app.mode_changing)
    assert all(not r['confirmed_at'] for r in app.store.game_accounts())
    assert not app.mini
    app.mode.set(True)
    app.change_mode()
    pump(root, lambda: not app.mode_changing)
    assert not app.password.get()
    app.password.set('demo-fixture-secret')
    app.prepare()
    assert Secrets(tmp_path).read('password') == 'real-fixture-secret'
    assert Secrets(tmp_path / '.demo').read('password') == 'demo-fixture-secret'
    app.close()
    app.runner.thread.join(3)
    app.poll()


if __name__ == '__main__':
    scenario, directory = sys.argv[1], Path(sys.argv[2])
    fn = globals()[scenario]
    with pytest.MonkeyPatch.context() as patch:
        if 'monkeypatch' in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
            fn(directory, patch)
        else:
            fn(directory)
