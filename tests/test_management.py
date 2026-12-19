import csv
import io
import json
import queue
import sqlite3
from pathlib import Path
from zipfile import ZipFile

import pytest

from netease_creator.core import AppError, Store
from netease_creator.storage import backup, validate_backup, apply_restore, finish_restore, preferences


def populated(root):
    store = Store(root)
    store.reserve(165, 3)
    for i in range(165, 168):
        store.update(f'botgolthan{i}', email=f'{i}@example.invalid')
        store.complete(f'botgolthan{i}', 'test fixture')
    return store


def test_confirm_skip_error_undo_and_notes_survive_restart(tmp_path):
    store = populated(tmp_path)
    store.confirm_wwm('botgolthan165')
    store.change_wwm('botgolthan166', 'skipped', note='Đợi kiểm tra | ghi chú')
    store.change_wwm('botgolthan167', 'error')
    store.undo_wwm()
    assert [r['state'] for r in store.managed_accounts()] == ['confirmed', 'skipped', 'pending']
    assert len(store.activities()) == 3
    assert store.activities()[0]['undone']
    store.close()
    store = Store(tmp_path)
    assert [bool(r['confirmed_at']) for r in store.game_accounts()] == [True, False, False]
    assert 'ghi chú' in store.managed_accounts()[1]['note']
    store.undo_wwm('botgolthan165')
    store.close()
    store = Store(tmp_path)
    assert not store.game_accounts()[0]['confirmed_at']
    assert store.path.read_text(encoding='utf8').count('WWM chưa xác nhận') == 2
    store.close()


def test_undo_legacy_confirmation_without_reimporting(tmp_path):
    store = populated(tmp_path)
    store.record_game_id('botgolthan165', '12345', seen_loading=True)
    store.change_wwm('botgolthan165', 'pending')
    assert not store.game_accounts()[0]['confirmed_at']
    store.undo_wwm()
    assert store.game_accounts()[0]['confirmed_at']
    store.change_wwm('botgolthan165', 'pending')
    store.close()
    store = Store(tmp_path)
    assert store.game_accounts()[0]['game_id'] == '12345'
    assert not store.game_accounts()[0]['confirmed_at']
    assert 'Đã xác nhận màn hình' not in store.path.read_text(encoding='utf8')
    store.close()


def test_external_edit_rolls_back_management(tmp_path):
    store = populated(tmp_path)
    store.path.write_bytes(store.path.read_bytes()+b'changed')
    with pytest.raises(AppError):
        store.change_wwm('botgolthan165', 'skipped')
    assert not store.activities()
    assert store.managed_accounts()[0]['state'] == 'pending'
    store.close()


def test_external_notes_are_adopted_and_exported_as_text(tmp_path):
    store=populated(tmp_path)
    store.change_wwm('botgolthan165','confirmed',note='Original')
    store.close()
    path=tmp_path/'accounts.md'
    path.write_text(path.read_text(encoding='utf8').replace('Original','Sửa &amp; giữ &#124; ghi chú'),encoding='utf8')
    store=Store(tmp_path)
    assert 'Sửa &amp; giữ &#124; ghi chú' in store.managed_accounts()[0]['note']
    assert store.game_accounts()[0]['confirmed_at']
    store.export_csv(tmp_path/'test.csv')
    data=list(csv.reader(io.StringIO((tmp_path/'test.csv').read_text(encoding='utf-8-sig'))))
    assert data[1][-1]=='Sửa & giữ | ghi chú'
    store.undo_wwm()
    assert store.managed_accounts()[0]['note']=='Original'
    store.close()


def test_backup_restore_and_interruption_replay(tmp_path):
    store = populated(tmp_path)
    store.confirm_wwm('botgolthan165')
    (tmp_path/'.state/password.bin').write_bytes(b'encrypted-fixture')
    archive = backup(store)
    store.change_wwm('botgolthan166','error')
    (tmp_path/'.state/extra.bin').write_bytes(b'new-session-fixture')
    stage = tmp_path/'.state'/('restore-'+'a'*32)
    validate_backup(archive, stage)
    store.close()
    # Simulate an interrupted restoration using its durable request.
    (tmp_path/'.state/restore-pending.json').write_text(json.dumps({'stage':stage.name}))
    finish_restore(tmp_path)
    assert not (tmp_path/'.state/restore-pending.json').exists()
    assert not (tmp_path/'.state/extra.bin').exists()
    assert (tmp_path/'.state/password.bin').read_bytes() == b'encrypted-fixture'
    store = Store(tmp_path)
    assert [r['state'] for r in store.managed_accounts()] == ['confirmed','pending','pending']
    assert store.db.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
    store.close()
    # Repeating the same snapshot is safe.
    apply_restore(tmp_path, stage)
    store=Store(tmp_path)
    assert len(store.rows())==3
    store.close()


def test_corrupt_or_foreign_backup_does_not_modify_live_data(tmp_path):
    store=populated(tmp_path)
    original=store.path.read_bytes()
    bad=tmp_path/'bad.zip'
    with ZipFile(bad,'w') as z:
        z.writestr('../accounts.md','wrong')
    with pytest.raises(AppError):
        validate_backup(bad,tmp_path/'stage')
    assert store.path.read_bytes()==original
    assert len(store.rows())==3
    store.close()


def test_backup_retention_and_export(tmp_path):
    store=populated(tmp_path)
    store.change_wwm('botgolthan165','error',note='=HYPERLINK("example")')
    for i in range(11):
        backup(store)
    assert len(list((tmp_path/'backups').glob('backup-*.zip')))==10
    path=tmp_path/'export.csv'
    store.export_csv(path)
    text=path.read_text(encoding='utf-8-sig')
    data=list(csv.reader(io.StringIO(text)))
    assert len(data)==4
    assert data[1][-1].startswith("'=")
    assert 'Gặp lỗi' in text
    store.close()


def test_preferences_reject_invalid_geometry(tmp_path):
    (tmp_path/'.state').mkdir()
    (tmp_path/'.state/preferences.json').write_text('{"geometry":"invalid","tab":900}')
    values=preferences(tmp_path)
    assert values['geometry']=='1180x900'
    assert values['tab']==3


def test_upcoming_accounts_follow_current_selection():
    from types import SimpleNamespace
    from netease_creator.management_ui import ManagementUI
    app=SimpleNamespace(current_name=SimpleNamespace(get=lambda:'name3'))
    rows=[{'username':f'name{i}','state':'pending' if i!=4 else 'skipped'} for i in range(1,6)]
    assert ManagementUI.upcoming_text(app,rows)=='Tiếp theo  •  name5  →  name1  →  name2'


def test_pause_finishes_current_and_stop_interrupts(tmp_path):
    import threading
    from netease_creator.runner import Runner
    store=Store(tmp_path,demo=True)
    batch=store.reserve(165,2)
    started, proceed = threading.Event(),threading.Event()
    class Adapter:
        def __init__(self,*args):
            pass
        def start(self):
            pass
        def run(self,row,password):
            started.set()
            assert proceed.wait(3)
            return 'fixture'
        def close(self):
            pass
    events=queue.Queue()
    runner=Runner(store,events,Adapter)
    runner.submit(batch,'dummy')
    assert started.wait(3)
    runner.pause()
    proceed.set()
    event=None
    while not event or event[0]!='idle':
        event=events.get(timeout=5)
    assert [r['status'] for r in store.rows(batch)]==['completed','planned']
    runner.close()
    runner.thread.join(3)
    store.close()
