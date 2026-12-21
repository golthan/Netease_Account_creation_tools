from PIL import Image
from netease_creator import game_windows as game


def test_reject_other_screen():
    assert not game.matches(Image.new('RGB', (1286, 730), 'black'))
    assert not game.matches(Image.new('RGB', (1286, 730), 'white'))


def test_manual_copy(monkeypatch):
    from unittest.mock import Mock
    root, status = Mock(), Mock()
    root.winfo_id.return_value = 1
    write = Mock(return_value=42)
    monkeypatch.setattr(game, 'clipboard', write)
    clip = game.ManualClipboard(root, status)
    clip.copy('name')
    write.assert_called_once_with(1, 'name')
    root.after.assert_not_called()
    clip.copy('dummy', secret=True)
    root.after.assert_called_once_with(20000, clip.expire)
    clip.expire()
    write.assert_called_with(1, expected=42)
    clip.copy('dummy', secret=True)
    clip.copy('other')
    root.after_cancel.assert_called_once()
    clip.cancel()
    write.assert_called_with(1, 'other')
    clip.copy('dummy', secret=True)
    write.side_effect = ValueError()
    clip.expire()
    assert clip.sequence is None
    write.reset_mock()
    clip.copy('', secret=True)
    write.assert_not_called()


def test_elevation_check_reads_this_process_and_refuses_unknown_ones():
    import os
    from netease_creator import game_windows as game
    assert game.elevated() == game.elevated(os.getpid())
    assert game.elevated(0) is True  # unreadable: assume clicks would be blocked
