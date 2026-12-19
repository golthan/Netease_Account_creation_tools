import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize('scenario', [
    'test_game_queue_advances_after_save_only',
    'test_gui_demo_mode_stop_resume_filter_clear',
    'test_wwm_mini_restore_and_demo_password_isolation',
])
def test_gui_in_separate_process(tmp_path, scenario):
    # Each application gets its own Tcl interpreter and callback lifecycle.
    script = Path(__file__).with_name('gui_scenarios.py')
    result = subprocess.run([sys.executable, str(script), scenario, str(tmp_path)],
                            cwd=script.parents[1], capture_output=True, text=True,
                            encoding='utf8', errors='replace', timeout=60,
                            env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    assert result.returncode == 0, result.stdout + result.stderr
