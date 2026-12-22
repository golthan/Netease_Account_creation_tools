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
        def drop_spare(self):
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


def test_delete_unfinished_and_completed_accounts(tmp_path):
    store = populated(tmp_path)
    old = store.rows()[0]['batch_id']
    store.set_batch(old, 'completed')
    store.change_wwm('botgolthan165', 'confirmed', note='ghi chú')
    store.record_game_id('botgolthan165', '12345', seen_loading=True)
    batch = store.reserve(168, 4)
    store.update('botgolthan168', email='168@example.invalid')
    store.complete('botgolthan168', 'fixture')
    store.update('botgolthan169', submitted=1)
    store.record_error('botgolthan169', 'x', 'x', 'needs_user')
    store.save_account_password('botgolthan169', 'fixture-secret')
    # Unfinished part of a batch: the finished account stays and the batch closes.
    assert store.delete_accounts(['botgolthan169', 'botgolthan170', 'botgolthan171']) == 3
    assert [r['username'] for r in store.rows(batch)] == ['botgolthan168'] and not store.unfinished()
    assert next(b for b in store.all_batches() if b['id'] == batch)['count'] == 1
    assert not store.account_password('botgolthan169')
    # A never-sent name is free again; one already sent to NetEase is not.
    store.reserve(170, 2)
    with pytest.raises(AppError, match='trùng'):
        store.reserve(169, 1)
    # Removing the first account of a batch must not hide the rest of it.
    store.delete_accounts(['botgolthan170'])
    assert len(store.unfinished()) == 1
    store.delete_accounts(['botgolthan165', 'botgolthan166', 'botgolthan167'])
    assert old not in {b['id'] for b in store.all_batches()}
    with pytest.raises(AppError):
        store.delete_accounts(['botgolthan165'])
    store.close()
    store = Store(tmp_path)
    assert [r['username'] for r in store.rows()] == ['botgolthan168', 'botgolthan171']
    assert 'botgolthan165' not in store.path.read_text(encoding='utf8')
    archives = [json.loads(ZipFile(p).read('manifest.json'))['reason'] for p in (tmp_path / 'backups').glob('*.zip')]
    assert archives == ['before-delete'] * 3
    store.close()


def test_delete_changes_nothing_when_ledger_was_edited(tmp_path):
    store = populated(tmp_path)
    store.path.write_text(store.path.read_text(encoding='utf8') + 'sửa tay', encoding='utf8')
    with pytest.raises(AppError):
        store.delete_accounts(['botgolthan165'])
    assert len(store.rows()) == 3
    store.close()


def test_handover_moves_unfinished_work_once_and_can_come_back(tmp_path):
    here, there = populated(tmp_path / 'a'), Store(tmp_path / 'b')
    here.change_wwm('botgolthan165', 'confirmed', note='a | b')
    done_batch = here.rows()[0]['batch_id']
    batch = here.reserve(168, 4)
    here.update('botgolthan168', email='sent@example.invalid', submitted=1, status='needs_user')
    here.update('botgolthan169', email='half@example.invalid', status='needs_user')
    file = tmp_path / 'work.json'
    assert here.hand_over({batch, done_batch}, file, include_done=True) == (3, 3, ['botgolthan168'])
    # The half-made account leaves without its mailbox; the submitted one stays for checking.
    assert 'half@example.invalid' not in file.read_text(encoding='utf8')
    assert [r['username'] for r in here.rows(batch)] == ['botgolthan168']
    assert here.suggested_start() == 172
    with pytest.raises(AppError, match='trùng'):
        here.reserve(170, 1)
    assert there.receive_handover(file) == (3, 3, 0)
    rows = there.rows(batch)
    assert [(r['username'], r['status'], r['email']) for r in rows] == [(f'botgolthan{i}', 'planned', None) for i in (169, 170, 171)]
    assert [b['id'] for b in there.unfinished()] == [batch]
    with pytest.raises(AppError, match='trùng'):
        there.reserve(168, 1)
    with pytest.raises(AppError, match='đã có trên máy này'):
        there.receive_handover(file)
    there.close()
    there = Store(tmp_path / 'b')
    first = there.managed_accounts()
    first = next(r for r in first if r['username'] == 'botgolthan165')
    assert first['state'] == 'confirmed' and first['email'] == '165@example.invalid' and first['note'] == 'a &#124; b'
    # Work can be returned to the first computer, joining the rest of its batch.
    there.complete('botgolthan169', 'fixture')
    back = tmp_path / 'back.json'
    assert there.hand_over({batch}, back, include_done=True) == (2, 1, [])
    assert here.receive_handover(back) == (2, 1, 0)
    assert [r['username'] for r in here.rows(batch)] == [f'botgolthan{i}' for i in range(168, 172)]
    assert next(b for b in here.all_batches() if b['id'] == batch)['count'] == 4
    here.close()
    there.close()


def test_handover_failure_keeps_the_work_here(tmp_path):
    store = Store(tmp_path)
    batch = store.reserve(165, 2)
    store.path.write_text(store.path.read_text(encoding='utf8') + 'sửa tay', encoding='utf8')
    file = tmp_path / 'work.json'
    with pytest.raises(AppError):
        store.hand_over({batch}, file)
    assert len(store.rows(batch)) == 2 and not file.exists()
    for bad in ('x', '[]', '{"format":"netease-handover-1","planned":[{"username":"a|1","sequence":1,"batch":"b"}],"completed":[],"reserved":[]}'):
        file.write_text(bad, encoding='utf8')
        with pytest.raises(AppError, match='không hợp lệ'):
            store.receive_handover(file)
    store.close()
