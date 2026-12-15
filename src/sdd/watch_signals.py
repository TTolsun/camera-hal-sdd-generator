"""Read only lifecycle fields from the local Codex rollout. Never copy chat text."""
import json
import os
from pathlib import Path


class TurnObserver:
    def __init__(self, path):
        self.path = Path(path)
        self.position = 0
        self.bound = False
        self.identity = None
        self.turn = None
        self.result = {}

    def __call__(self):
        with self.path.open('rb') as stream:
            stat = os.fstat(stream.fileno())
            if self.identity != stat.st_ino or stat.st_size < self.position:
                if self.identity is not None:
                    self.result = dict(alive=False, detail='기록이 교체되어 이전 감시를 종료합니다.')
                    return self.result
                self.identity = stat.st_ino
            stream.seek(self.position)
            for line in stream:
                if not line.endswith(b'\n'):
                    return {}
                self.position += len(line)
                if b'event_msg' not in line:
                    continue
                try:
                    row = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(row, dict) or row.get('type') != 'event_msg':
                    continue
                event = row.get('payload')
                if not isinstance(event, dict) or not event.get('turn_id'):
                    continue
                kind = event.get('type')
                if kind == 'task_started':
                    if self.turn and self.turn != event['turn_id'] and self.bound:
                        return self.result or dict(alive=False, detail='다음 요청이 시작되어 이전 감시를 종료합니다.')
                    self.turn = event['turn_id']
                    self.result = {}
                elif event['turn_id'] == self.turn:
                    if kind == 'task_complete':
                        self.result = dict(completed=True, detail='Codex 요청이 완료됐습니다.')
                    elif kind == 'turn_aborted':
                        self.result = dict(alive=False, detail='Codex 요청이 중단됐습니다.')
        self.bound = True
        return self.result


def observer(args, activity):
    from .watch_owner import ProcessObserver

    outputs = [Path(path).resolve() for path in args.progress_file]
    waiting = Path(args.waiting_file).resolve() if args.waiting_file else None
    failed = Path(args.failed_file).resolve() if args.failed_file else None
    paths = [Path(path).resolve() for path in (activity, args.stop_file, args.alerts)]
    paths.extend(p for p in (waiting, failed, *outputs) if p is not None)
    if len(set(paths)) != len(paths):
        raise ValueError('진행 파일, 표식, 알림 파일은 서로 다른 경로를 지정하세요.')
    process = ProcessObserver(args.pid) if args.pid is not None else None
    turn = TurnObserver(activity) if args.codex_thread else None

    def sample():
        if failed and failed.exists():
            return dict(failed=True, detail='실패 표식이 생성됐습니다.')
        state = process() if process else {}
        if state.get('failed') or state.get('alive') is False:
            return state
        if turn and (terminal := turn()):
            return terminal
        if waiting and waiting.exists():
            return dict(waiting=True, detail='입력 또는 외부 응답을 기다립니다.')
        changes = []
        for path in outputs:
            try:
                stat = path.stat()
            except FileNotFoundError:
                changes.append(None)
            else:
                changes.append((stat.st_ino, stat.st_mtime_ns, stat.st_size))
        if changes and (process is None or state.get('alive')):
            state['progress'] = (state.get('progress'), tuple(changes))
        return state

    return sample
