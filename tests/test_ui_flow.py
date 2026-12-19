import time
import tkinter as tk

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
    app.tabs.select(1)
    root.update()
    def widgets(parent):
        for child in parent.winfo_children():
            yield child
            yield from widgets(child)
    def widget(kind):
        return next(w for w in widgets(app.game_tab) if type(w) is kind)
    assert widget(ttk.Combobox).get() == 'first300'
    assert not any(type(w) in (ttk.Entry, ttk.Checkbutton) for w in widgets(app.game_tab))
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
    choice = widget(ttk.Combobox)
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
    assert widget(ttk.Combobox).get() == 'second1'
    assert widget(tk.Listbox).get(0) == 'first300'
    assert app.store.game_accounts()[0]['game_id'] is None
    app.close()
    app.runner.thread.join(3)
    app.poll()


def test_gui_demo_mode_stop_resume_filter_clear(tmp_path):
    root = tk.Tk()
    root.withdraw()
    app = Application(root, tmp_path, smoke=True)
    app.tabs.select(1)
    root.update()
    assert app.game_tab.winfo_children()
    app.tabs.select(0)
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
    app.runner.adapter.fail_at = None
    app.resume()
    pump(root, lambda: not app.runner.active.is_set() and str(app.buttons['Bắt đầu']['state']) == 'normal')
    assert len(app.table.get_children()) == 3
    assert all(r['status'] == 'completed' for r in app.store.rows(app.batch))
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
