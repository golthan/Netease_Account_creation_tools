import queue
import time

import pytest

from netease_creator import core
from netease_creator.browser import DemoAdapter, extract_code
from netease_creator.core import AppError, InstanceLock, LogBuffer, Secrets, Store, parse_range
from netease_creator.runner import Runner


def test_atomic_write_retries_windows_sharing_violation(tmp_path, monkeypatch):
    target = tmp_path / 'output.md'
    target.write_bytes(b'old')
    original = core.os.replace
    calls = []
    def replace(source, destination):
        calls.append(1)
        if len(calls) == 1:
            error = PermissionError('file busy')
            error.winerror = 32
            raise error
        original(source, destination)
    monkeypatch.setattr(core.os, 'replace', replace)
    core.atomic_write(target, b'new')
    assert target.read_bytes() == b'new'
    assert len(calls) == 2
    assert not list(tmp_path.glob('*.tmp'))


def test_exact_range_duplicate_and_non_monotonic_start(tmp_path):
    store = Store(tmp_path)
    batch = store.reserve('00165', '5')
    assert [r['username'] for r in store.rows(batch)] == [f'botgolthan{i}' for i in range(165, 170)]
    assert store.suggested_start() == 170
    with pytest.raises(AppError, match='trùng'):
        store.reserve(169, 2)
    assert store.rows(store.reserve(12, 2))[0]['username'] == 'botgolthan12'
    for start, count in [('', 1), (-1, 1), (1, 0), (1, 1.5), ('+3', 1)]:
        with pytest.raises(AppError):
            parse_range(start, count)
    store.close()


def test_completion_export_notes_and_external_edit_protection(tmp_path):
    store = Store(tmp_path)
    batch = store.reserve(165, 1)
    store.update('botgolthan165', email='a@example.invalid', status='registering')
    store.complete('botgolthan165', 'Test evidence')
    original = store.path.read_text(encoding='utf-8')
    assert original.count('| botgolthan165 |') == 1
    store.sync_markdown()
    assert store.path.read_text(encoding='utf-8') == original
    edited = original.replace(f'{batch} | WWM chưa xác nhận |', f'{batch} | ghi chú của tôi |')
    store.path.write_text(edited, encoding='utf-8')
    with pytest.raises(AppError, match='sửa ngoài'):
        store.sync_markdown()
    assert store.path.read_text(encoding='utf-8') == edited
    store.close()
    reopened = Store(tmp_path)
    assert 'ghi chú của tôi' in reopened.path.read_text(encoding='utf-8')
    assert reopened.rows()[0]['status'] == 'completed'
    reopened.close()


def test_conflicting_external_account_field_stops_on_reopen(tmp_path):
    store = Store(tmp_path)
    store.reserve(165, 1)
    store.update('botgolthan165', email='first@example.invalid')
    store.complete('botgolthan165', 'Test evidence')
    store.path.write_text(store.path.read_text(encoding='utf-8').replace('first@example.invalid', 'different@example.invalid'), encoding='utf-8')
    store.close()
    with pytest.raises(AppError, match='mâu thuẫn'):
        Store(tmp_path)


def test_write_failure_after_creation_recovers_without_duplicate(tmp_path, monkeypatch):
    store = Store(tmp_path)
    store.reserve(165, 1)
    store.update('botgolthan165', email='one@example.invalid')
    original_write = core.atomic_write
    def fail(path, data):
        if path.name == 'accounts.md':
            raise PermissionError('injected')
        original_write(path, data)
    monkeypatch.setattr(core, 'atomic_write', fail)
    with pytest.raises(PermissionError):
        store.complete('botgolthan165', 'Creation really confirmed')
    assert store.rows()[0]['status'] == 'completed'
    store.close()
    monkeypatch.setattr(core, 'atomic_write', original_write)
    reopened = Store(tmp_path)
    assert reopened.path.read_text(encoding='utf-8').count('| botgolthan165 |') == 1
    with pytest.raises(AppError):
        reopened.reserve(165, 1)
    reopened.close()


def test_import_existing_ledger_reserves_names(tmp_path):
    (tmp_path / 'accounts.md').write_text('# Tài khoản cũ\n\nbotgolthan200\nGhi chú giữ nguyên\n', encoding='utf-8')
    store = Store(tmp_path)
    assert store.suggested_start() == 201
    with pytest.raises(AppError):
        store.reserve(200, 1)
    assert 'Ghi chú giữ nguyên' in store.path.read_text(encoding='utf-8')
    store.close()


def test_process_lock(tmp_path):
    lock = InstanceLock(tmp_path)
    with pytest.raises(AppError):
        InstanceLock(tmp_path)
    lock.close()
    InstanceLock(tmp_path).close()


def test_dpapi_and_logs(tmp_path):
    secrets = Secrets(tmp_path)
    secrets.write('password', 'test-secret-abc')
    assert secrets.read('password') == 'test-secret-abc'
    assert b'test-secret-abc' not in (tmp_path / '.state/password.bin').read_bytes()
    logs = LogBuffer(limit=3)
    logs.secrets.add('test-secret-abc')
    for _ in range(5):
        logs.append('LỖI', 'test-secret-abc otp=012345 token=private')
    assert logs.dropped == 2 and len(logs.rows) == 3
    assert all(not any(secret in line for secret in ['test-secret-abc', '012345', 'private']) for _, line in logs.rows)
    logs.clear()
    assert not logs.rows and logs.dropped == 0


def test_otp_leading_zero_and_ambiguity():
    assert extract_code('Your verification code is: *024817*') == '024817'
    assert extract_code('Verification code: 024817\nVerification code: 024817') == '024817'
    for text in ['Date 123456', 'Verification code: 1234567', 'Verification code: 123456\nVerification code: 654321']:
        with pytest.raises(AppError):
            extract_code(text)


def wait_runner(runner):
    until = time.monotonic() + 10
    while runner.active.is_set() and time.monotonic() < until:
        time.sleep(.02)
    assert not runner.active.is_set()


def test_error_stops_second_account_and_never_starts_third(tmp_path):
    store = Store(tmp_path, demo=True)
    batch = store.reserve(165, 3)
    events = queue.Queue()
    runner = Runner(store, events, lambda *args: DemoAdapter(*args, fail_at=166))
    runner.submit(batch, 'test-secret')
    wait_runner(runner)
    rows = store.rows(batch)
    assert [r['status'] for r in rows] == ['completed', 'needs_review', 'planned']
    assert rows[2]['email'] is None
    assert '| botgolthan165 |' in store.path.read_text(encoding='utf-8')
    assert '| botgolthan166 |' not in store.path.read_text(encoding='utf-8')
    runner.adapter.fail_at = None
    runner.submit(batch, 'test-secret')
    wait_runner(runner)
    assert all(r['status'] == 'completed' for r in store.rows(batch))
    assert store.path.read_text(encoding='utf-8').count('| botgolthan165 |') == 1
    runner.close()
    runner.thread.join(5)
    store.close()


def test_restart_marks_uncertain_account_and_preserves_target_range(tmp_path):
    store = Store(tmp_path)
    batch = store.reserve(165, 2)
    store.set_batch(batch, 'running')
    store.update('botgolthan165', status='registering', submitted=1, email='x@example.invalid')
    store.close()
    store = Store(tmp_path)
    assert store.rows(batch)[0]['status'] == 'needs_review'
    assert store.rows(batch)[1]['status'] == 'planned'
    assert store.unfinished()[0]['status'] == 'stopped'
    store.close()


def test_rows_pasted_into_the_ledger_join_the_wwm_list(tmp_path):
    store = Store(tmp_path)
    store.close()
    text = store.path.read_text(encoding='utf-8').replace('<!-- NETEASE-ACCOUNTS:END -->',
        '| botgolthan228 | a@x.com | Vietnam | 2026-12-18 21:12:35 | b4b5817847 | WWM chưa xác nhận |\n'
        '| botgolthan229 | b@x.com | Vietnam | 2026-12-18 21:12:56 | b4b5817847 | WWM đã xác nhận |\n'
        '<!-- NETEASE-ACCOUNTS:END -->')
    store.path.write_text(text, encoding='utf-8')
    for _ in range(2):  # adopted once, then read back from the database without conflicts
        store = Store(tmp_path)
        rows = {r['username']: r for r in store.managed_accounts()}
        assert rows['botgolthan228']['state'] == 'pending' and rows['botgolthan229']['state'] == 'confirmed'
        assert store.path.read_text(encoding='utf-8').count('botgolthan228') == 1
        assert '2026-12-18 21:12:35' in store.path.read_text(encoding='utf-8')
        store.close()
