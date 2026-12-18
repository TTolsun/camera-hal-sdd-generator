import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import psutil
import pytest

from sdd.watch_owner import ProcessObserver, single_watcher


def test_crash_releases_lease(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    activity = tmp_path/'events'
    code = """import os, sys
sys.path.insert(0, sys.argv[1])
from sdd.watch_owner import single_watcher
with single_watcher(sys.argv[2]):
    print('ready', flush=True)
    sys.stdin.read()
    os._exit(1)
"""
    src = Path(__file__).resolve().parents[1]/'src'
    with subprocess.Popen([sys.executable, '-c', code, str(src), str(activity)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as watcher:
        assert watcher.stdout.readline().strip() == b'ready'
        with pytest.raises(RuntimeError, match='이미 실행'):
            with single_watcher(activity):
                pytest.fail('duplicate watcher')
        watcher.stdin.close()
        assert watcher.wait(timeout=10) == 1
    with single_watcher(activity) as key:
        assert key


def test_lock_uses_absolute_activity_across_worktrees(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.chdir(tmp_path)
    other = tmp_path/'other'
    other.mkdir()
    with single_watcher('progress') as key:
        monkeypatch.chdir(other)
        with pytest.raises(RuntimeError, match='이미 실행'):
            with single_watcher('../progress'):
                pytest.fail('duplicate lock')
        with single_watcher('progress') as other_key:
            assert other_key != key
    with single_watcher('../progress') as next_key:
        assert next_key == key


@pytest.mark.parametrize('pid', [0, -1, 2**32, pytest.param(os.getpid(), id='self')])
def test_reject_invalid_owner(pid):
    with pytest.raises(ValueError):
        ProcessObserver(pid)


def test_observe_child_and_exit():
    code = """import subprocess, sys
with subprocess.Popen([sys.executable, '-c', 'import sys;sys.stdin.read()'], stdin=subprocess.PIPE) as p:
    print(p.pid, flush=True)
    sys.stdin.read()
    p.stdin.close()
sys.exit(7)
"""
    with subprocess.Popen([sys.executable, '-c', code], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as owner:
        child_pid = int(owner.stdout.readline())
        observe = ProcessObserver(owner.pid)
        state = observe()
        owner.stdin.close()
        assert owner.wait(timeout=10) == 7
        assert state['alive']
        assert {sample[0] for sample in state['progress']} >= {owner.pid, child_pid}
        exited = observe()
        assert exited['alive'] is False
        if os.name == 'nt':
            assert exited['failed'] and '7' in exited['detail']


def test_reused_pid_and_inaccessible_owner(monkeypatch):
    with subprocess.Popen([sys.executable, '-c', 'import sys;sys.stdin.read()'],
                          stdin=subprocess.PIPE) as owner:
        observe = ProcessObserver(owner.pid)
        process = Mock(side_effect=psutil.AccessDenied(owner.pid))
        monkeypatch.setattr(psutil, 'Process', process)
        assert observe()['alive'] is None
        process.side_effect = None
        process.return_value.create_time.return_value = observe.started + 1
        assert '재사용' in observe()['detail']
        assert observe()['alive'] is False
        assert owner.poll() is None


def test_monitoring_ancestor_excludes_notification_helper(monkeypatch):
    watcher = psutil.Process()
    helper = Mock(pid=987654321)
    with subprocess.Popen([sys.executable, '-c', 'import sys;sys.stdin.read()'],
                          stdin=subprocess.PIPE) as owner:
        def children(process, recursive=False):
            assert recursive
            if process.pid == owner.pid:
                return [watcher, helper]
            assert process.pid == watcher.pid
            return [helper]

        monkeypatch.setattr(psutil.Process, 'children', children)
        sample = ProcessObserver(owner.pid)()
        assert [row[0] for row in sample['progress']] == [owner.pid]
        helper.cpu_times.assert_not_called()
