import json
import os

import pytest

from sdd.progress_watch import watch


def simulate(tmp_path, observe, *, gap=0, missing=False):
    activity = tmp_path / 'activity'
    alerts = tmp_path / 'alerts'
    if not missing:
        activity.touch()
        os.utime(activity, (303, 303))  # Already 697 s old at startup.
    now = 1000
    notifications = []

    def sleep(seconds):
        nonlocal now
        now += seconds + (gap if now == 1005 else 0)

    watch(activity, tmp_path / 'done', alerts, idle_seconds=3, interval=1,
          max_seconds=16 + gap, grace_seconds=5, confirm_seconds=2,
          observe=lambda: observe(now - 1000), clock=lambda: now, monotonic=lambda: now,
          sleep=sleep, notify=notifications.append, task_name='build', run_id='test-run')
    lines = alerts.read_text(encoding='utf-8').splitlines() if alerts.exists() else []
    events = [json.loads(line) for line in lines]
    assert all(e['run_id'] == 'test-run' and e['task'] == 'build' for e in events)
    return [(e['status'], e['at'] - 1000) for e in events], notifications


def test_old_log_requires_grace_and_confirmation_then_progress_rearms_once(tmp_path):
    events, messages = simulate(tmp_path, lambda t: {'alive': True, 'progress': t >= 9})
    assert events == [('suspected', 5), ('stalled', 7), ('resumed', 9),
                      ('suspected', 12), ('stalled', 14)]
    assert len(messages) == 2
    assert 'build' in messages[0] and '704초' in messages[0]


def test_sampling_gap_invalidates_pending_confirmation(tmp_path):
    events, messages = simulate(tmp_path, lambda t: {'alive': True}, gap=3600)
    assert events == [('suspected', 5), ('suspected', 3609), ('stalled', 3611)]
    assert len(messages) == 1


@pytest.mark.parametrize('sample, missing, expected', [
    (lambda t: {'alive': True, 'progress': t}, False, []),
    (lambda t: {'waiting': True}, False, [('waiting', 0)]),
    (lambda t: {'alive': None}, False, [('unknown', 3)]),
    (lambda t: {'alive': True}, True, [('unknown', 0)]),
    (lambda t: {'alive': False}, False, [('exited', 0)]),
    (lambda t: {'completed': True}, False, [('completed', 0)]),
])
def test_non_actionable_states_are_quiet(tmp_path, sample, missing, expected):
    assert simulate(tmp_path, sample, missing=missing) == (expected, [])


def test_explicit_failure_interrupts_wait(tmp_path):
    events, messages = simulate(tmp_path, lambda t: {'waiting': True, 'failed': t == 2})
    assert events == [('waiting', 0), ('failed', 2)]
    assert len(messages) == 1


def test_transient_observer_error_does_not_rearm_notification(tmp_path):
    def observe(t):
        if t == 9:
            raise PermissionError
        return {'alive': True}

    events, messages = simulate(tmp_path, observe)
    assert ('unknown', 9) in events
    assert len(messages) == 1
