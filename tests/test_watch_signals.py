import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from sdd import watch_owner
from sdd.cli import main
from sdd.watch_signals import TurnObserver, observer


def event(kind, turn):
    return json.dumps(dict(type='event_msg', payload=dict(type=kind, turn_id=turn))) + '\n'


def test_only_matching_turn_ends_watch(tmp_path):
    path = tmp_path/'log'
    path.write_text(event('task_started', 'old') + event('task_complete', 'old') +
                    event('task_started', 'new') + event('task_complete', 'old') +
                    'invalid\n' + event('task_complete', 'new').rstrip(), encoding='utf8')
    observe = TurnObserver(path)
    assert observe() == {}
    with path.open('a') as f:
        f.write('\n')
    assert observe()['completed']


@pytest.mark.parametrize('kind', ['truncate', 'next', 'abort'])
def test_end_without_claiming_success(tmp_path, kind):
    path = tmp_path/'log'
    path.write_text(event('task_started', 'a'))
    observe = TurnObserver(path)
    assert observe() == {}
    with path.open('w' if kind == 'truncate' else 'a') as f:
        if kind == 'next':
            f.write(event('task_started', 'b'))
        elif kind == 'abort':
            f.write(event('turn_aborted', 'a'))
    assert observe()['alive'] is False


def test_owner_exit_survives_missing_log_and_markers_take_priority(tmp_path, monkeypatch):
    args = SimpleNamespace(progress_file=[tmp_path/'out'], waiting_file=tmp_path/'waiting',
                           failed_file=tmp_path/'failed', pid=42, codex_thread='thread',
                           stop_file=tmp_path/'stop', alerts=tmp_path/'alerts')
    path = tmp_path/'activity'
    path.touch()
    owner = Mock(return_value=dict(alive=True, progress=1))
    monkeypatch.setattr(watch_owner, 'ProcessObserver', lambda pid: owner)
    sample = observer(args, path)
    initial = sample()['progress']
    args.progress_file[0].touch()
    assert sample()['progress'] != initial
    owner.return_value = dict(alive=None, progress=None)
    assert sample()['progress'] is None
    args.waiting_file.touch()
    assert sample()['waiting']
    path.unlink()
    owner.return_value = dict(alive=False)
    assert sample()['alive'] is False
    args.failed_file.touch()
    assert sample()['failed']


def test_cli_handles_failure_and_rejects_overlapping_paths(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('HOME', str(tmp_path))
    args = ['watch-progress', '--activity', 'log', '--stop-file', 'stop', '--alerts', 'alerts',
            '--task-name', 'verify', '--failed-file', 'failed']
    assert main(args + ['--progress-file', './alerts']) == 1
    (tmp_path/'failed').touch()
    assert main(args) == 0
    record = json.loads((tmp_path/'alerts').read_text(encoding='utf8'))
    assert record['status'] == 'failed' and record['task'] == 'verify'
    assert record['run_id']


def test_desktop_notification_passes_message_as_data(monkeypatch):
    import subprocess
    from sdd.progress_watch import desktop_alert

    launch = Mock()
    monkeypatch.setenv('SystemRoot', 'Windows')
    monkeypatch.setattr(subprocess, 'Popen', launch)
    monkeypatch.setattr(subprocess, 'CREATE_NO_WINDOW', 123, raising=False)
    message = "검토 $env:PATH 'test'"
    desktop_alert(message)
    args, kwargs = launch.call_args
    assert message not in str(args)
    assert kwargs['env']['SDD_ALERT'] == message
    assert kwargs['creationflags'] == 123
    assert 'ShowBalloonTip' in args[0][-1]
    assert 'MessageBox' not in args[0][-1]
