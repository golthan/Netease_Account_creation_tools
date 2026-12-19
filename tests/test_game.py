import pytest
from netease_creator.core import Store, AppError


def test_id_survives_restart_and_preserves_notes(tmp_path):
    store = Store(tmp_path)
    store.reserve(165, 2)
    for n in ('165', '166'):
        store.update('botgolthan'+n, email=n+'@example.invalid')
        store.complete('botgolthan'+n, 'fixture')
    store.close()
    path = tmp_path / 'accounts.md'
    path.write_text(path.read_text(encoding='utf-8').replace(' | WWM chưa xác nhận |', ' | Ghi chú cũ |'), encoding='utf-8')
    store = Store(tmp_path)
    store.record_game_id('botgolthan165', '00123456')
    with pytest.raises(AppError):
        store.record_game_id('botgolthan166', '00123456')
    store.close()
    store = Store(tmp_path)
    assert store.game_accounts()[0]['game_id'] == '00123456'
    assert store.game_accounts()[0]['confirmed_at'] is None
    store.record_game_id('botgolthan165', '00123456', seen_loading=True)
    store.close()
    store = Store(tmp_path)
    assert store.game_accounts()[0]['confirmed_at']
    assert not store.game_accounts()[1]['confirmed_at']
    assert path.read_text(encoding='utf-8').count('sau Enter Jianghu') == 1
    assert path.read_text(encoding='utf-8').count('WWM chưa xác nhận') == 1
    assert path.read_text(encoding='utf-8').count('Ghi chú cũ · WWM ID 00123456') == 1
    store.close()


def test_demo_does_not_launch_game(tmp_path):
    from netease_creator.ui import Application
    from types import SimpleNamespace
    Application.launch_game(SimpleNamespace(store=SimpleNamespace(demo=True)))


def test_upgrade_and_custom_prefix(tmp_path):
    store = Store(tmp_path)
    store.db.execute('DROP TABLE accounts')
    schema = "CREATE TABLE accounts (username TEXT PRIMARY KEY, sequence INTEGER UNIQUE NOT NULL, batch_id TEXT NOT NULL REFERENCES batches(id), email TEXT UNIQUE, status TEXT NOT NULL, step TEXT NOT NULL DEFAULT '', created_at TEXT, updated_at TEXT NOT NULL, error TEXT NOT NULL DEFAULT '', evidence TEXT NOT NULL DEFAULT '', submitted INTEGER NOT NULL DEFAULT 0)"
    store.db.execute(schema)
    old = store.reserve(165, 2)
    store.complete('botgolthan165', 'fixture')
    store.record_game_id('botgolthan165', '012345', seen_loading=True)
    store.close()
    store = Store(tmp_path)
    batch = store.reserve(165, 2, 'Test_2')
    assert store.rows(old)[1]['status'] == 'planned'
    assert store.rows(batch)[0]['username'] == 'Test_2165'
    assert store.game_accounts()[0]['confirmed_at']
    assert store.suggested_start('Test_2') == 167
    with pytest.raises(AppError):
        store.reserve(165, 1, 'test_2')
    with pytest.raises(AppError):
        store.reserve(165, 1, '../')
    store.complete('Test_2165', 'fixture')
    store.close()
    store = Store(tmp_path)
    assert store.path.read_text(encoding='utf8').count('| Test_2165 |') == 1
    store.close()


def test_manual_import_and_restart(tmp_path):
    store = Store(tmp_path)
    store.reserve(207, 2)
    for n in (207, 208):
        store.complete(f'botgolthan{n}', 'fixture')
    store.close()
    path = tmp_path / 'accounts.md'
    path.write_text(path.read_text(encoding='utf8').replace('WWM chưa xác nhận',
                    'Ghi chú · WWM đã xác nhận · WWM chưa xác nhận', 1), encoding='utf8')
    store = Store(tmp_path)
    assert [bool(r['confirmed_at']) for r in store.game_accounts()] == [True, False]
    assert path.read_text(encoding='utf8').count('WWM chưa xác nhận') == 1
    old = path.read_bytes()
    path.write_bytes(old+b' ')
    with pytest.raises(AppError):
        store.confirm_wwm('botgolthan208')
    assert not store.game_accounts()[1]['confirmed_at']
    path.write_bytes(old)
    store.confirm_wwm('botgolthan208')
    store.close()
    store = Store(tmp_path)
    assert all(r['confirmed_at'] and not r['game_id'] for r in store.game_accounts())
    assert 'Ghi chú · WWM đã xác nhận' in path.read_text(encoding='utf8')
    assert path.read_text(encoding='utf8').count('WWM đã xác nhận') == 2
    store.close()
