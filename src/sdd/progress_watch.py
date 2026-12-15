"""Watch one run from a process independent of the producer."""
import json
import os
from pathlib import Path
import sys
import time
from uuid import UUID


def desktop_alert(message):
    """Let a short-lived hidden helper own the tray icon, even on watcher exit."""
    import subprocess

    script = """
    $ErrorActionPreference = 'Stop'
    Add-Type -AssemblyName System.Windows.Forms
    $icon = New-Object System.Windows.Forms.NotifyIcon
    try {
        $icon.Icon = [System.Drawing.SystemIcons]::Warning
        $icon.Visible = $true
        $icon.ShowBalloonTip(8000, 'SDD 진행 기록', $env:SDD_ALERT, 'Warning')
        Start-Sleep -Seconds 10
    } finally { $icon.Dispose() }
    """
    shell = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    try:
        subprocess.Popen([str(shell), '-NoProfile', '-NonInteractive', '-WindowStyle',
                          'Hidden', '-Command', script], env=dict(os.environ, SDD_ALERT=message),
                         creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL)
    except OSError as exc:
        print(f'Windows 알림을 시작하지 못했습니다. {exc}', file=sys.stderr)


def _record(alerts, event, notify):
    with alerts.open('a', encoding='utf-8') as log:
        log.write(json.dumps(event, ensure_ascii=False) + '\n')
        log.flush()
        os.fsync(log.fileno())
    message = f"{event['task']} [{event['status']}] {event['reason']}"
    if event['last_activity_at'] is not None:
        stamp = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(event['last_activity_at']))
        message += f" 마지막 기록 {stamp} ({event['idle_seconds']:.0f}초 전)."
    else:
        message += ' 마지막 기록 시각을 알 수 없습니다.'
    print(message, file=sys.stderr, flush=True)
    if notify is not None:
        notify(message + ' 실행 로그와 작업 상태를 확인하세요.')


def watch(activity, stop_file, alerts, *, idle_seconds, interval, max_seconds,
          clock=time.time, monotonic=time.monotonic, sleep=time.sleep, notify=None,
          observe=None, grace_seconds=None, confirm_seconds=None, task_name=None, run_id=None):
    """Poll for changes. Only positive evidence of progress rearms a stall alert."""
    from math import isfinite
    from uuid import uuid4

    run_id = run_id or uuid4().hex

    # Preserve the original Python callback contract for existing direct callers.
    # The CLI always supplies an observer, including for unowned files.
    legacy = observe is None and grace_seconds is None and confirm_seconds is None
    grace = idle_seconds if grace_seconds is None else grace_seconds
    confirm = interval if confirm_seconds is None else confirm_seconds
    if not all(isfinite(n) and n > 0 for n in (idle_seconds, interval, max_seconds, confirm)):
        raise ValueError('Watch intervals and duration must be positive')
    if not isfinite(grace) or grace < 0:
        raise ValueError('Watch grace period must be non-negative')
    activity, stop_file, alerts = (Path(path).resolve() for path in (activity, stop_file, alerts))
    if len({activity, stop_file, alerts}) != 3:
        raise ValueError('The activity, stop marker and alert log must be different files')
    alerts.parent.mkdir(parents=True, exist_ok=True)
    start = last_poll = last_change = monotonic()
    deadline = start + max_seconds
    last_wall = clock()
    last_seen = None
    previous = progress = suspected = None
    status = 'running'
    alerted = False
    first = True
    while (tick := monotonic()) < deadline:
        if stop_file.exists():
            return
        now = clock()
        try:
            stat = activity.stat()
            signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        except OSError:
            signature = None
        try:
            sample = observe() if observe else {}
        except OSError:
            sample = {'detail': '작업 상태를 읽을 수 없습니다.'}
        token = sample.get('progress')
        changed = ((signature is not None and signature != previous) or
                   (token is not None and token != progress))
        if signature is not None:
            previous = signature
        if token is not None:
            progress = token

        # Suspend may advance wall time alone or both clocks. Never credit a
        # sampling gap as continuous evidence of inactivity.
        gap = max(tick - last_poll, now - last_wall) > 2 * interval
        last_poll, last_wall = tick, now
        if changed:
            last_change = tick
            if not first:
                last_seen = now
            elif signature is not None and stat.st_mtime >= 0:
                last_seen = min(now, stat.st_mtime)
            alerted = False
        first = False
        if gap or sample.get('waiting'):
            last_change = tick
            suspected = None
        idle = tick - last_change
        reason = sample.get('detail') or ''
        alert = False
        if stop_file.exists():
            return
        if sample.get('failed'):
            state = 'failed'
            reason = reason or '작업이 비정상 종료됐습니다.'
            alert = True
        elif sample.get('completed'):
            state = 'completed'
            reason = reason or '작업이 완료됐습니다.'
        elif sample.get('alive') is False:
            state = 'exited'
            reason = reason or '작업 종료를 확인했습니다.'
        elif sample.get('waiting'):
            state = 'waiting'
            reason = reason or '작업이 대기 중입니다.'
        elif not legacy and (signature is None or
                             (sample.get('alive') is None and idle >= idle_seconds)):
            state = 'unknown'
            reason = '진행 기록 또는 작업 상태를 확인할 수 없습니다. ' + reason
        elif idle < idle_seconds or tick - start < grace:
            state = 'running'
        elif not legacy and (suspected is None or tick - suspected < confirm):
            state = 'suspected'
            reason = '진행 기록이 멈춰 다시 확인합니다. ' + reason
            if suspected is None:
                suspected = tick
        else:
            state = 'stalled'
            reason = '진행 기록이 계속 갱신되지 않습니다. ' + reason
            alert = not alerted
            alerted = True
        if state not in ('suspected', 'stalled'):
            suspected = None
        if state != status:
            status = state
            if state != 'running' or changed:
                if state == 'running':
                    state, reason = 'resumed', '진행 기록 갱신을 확인했습니다.'
                event = dict(run_id=run_id, status=state, at=now, activity=activity.name,
                             last_activity_at=last_seen,
                             idle_seconds=round(max(0, now - last_seen), 1) if last_seen is not None else None,
                             activity_exists=signature is not None, task=task_name or activity.name,
                             reason=reason.strip())
                _record(alerts, event, notify if alert else None)
        if state in ('failed', 'exited', 'completed'):
            return
        sleep(min(interval, max(0, deadline - monotonic())))


def command(args):
    if args.desktop and os.name != 'nt':
        raise ValueError('--desktop requires an interactive Windows session')
    activity = args.activity if args.activity else codex_activity(args.codex_thread)
    from .watch_owner import single_watcher
    from .watch_signals import observer

    with single_watcher(activity):
        watch(activity, args.stop_file, args.alerts, idle_seconds=args.idle_seconds,
              interval=args.interval, max_seconds=args.max_seconds,
              observe=observer(args, activity), task_name=args.task_name,
              grace_seconds=args.grace_seconds, confirm_seconds=args.confirm_seconds,
              notify=desktop_alert if args.desktop else None)
    return 0


def codex_activity(thread):
    thread_id = str(UUID(thread))
    root = Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')/'sessions'
    matches = list(root.glob(f'*/*/*/rollout-*-{thread_id}.jsonl'))
    if len(matches) != 1:
        raise ValueError('Could not identify one active Codex session log; pass --activity explicitly')
    return matches[0]
