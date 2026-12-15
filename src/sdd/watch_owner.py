"""Single watcher per activity, independent of cwd, stop marker and alert log."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import weakref

import psutil

from .locking import locked


@contextmanager
def single_watcher(activity):
    path = os.path.normcase(str(Path(activity).resolve()))
    key = sha256(os.fsencode(path)).hexdigest()
    if os.name != 'nt':
        with locked(Path.home()/'.sdd'/'watch-locks'/f'{key}.lock', '같은 작업의 진행 감시 프로그램'):
            yield key
        return

    # TEMP can be different in each Windows sandbox. Use the session namespace.
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    ctypes.set_last_error(0)
    handle = kernel.CreateMutexW(None, False, rf'Local\SDD-Watch-{key}')
    if not handle:
        raise RuntimeError(f'감시 잠금을 만들 수 없습니다 ({ctypes.get_last_error()})')
    try:
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            raise RuntimeError(f'같은 작업의 진행 감시 프로그램이 이미 실행 중입니다 ({activity}).')
        yield key
    finally:
        kernel.CloseHandle(handle)


class ProcessObserver:
    """Bind once. Never signal, reap or follow a replacement PID."""

    def __init__(self, pid):
        if not 0 < pid <= 2**31 - 1 or pid == os.getpid():
            raise ValueError('감시 프로그램과 다른 작업의 유효한 PID를 지정하세요.')
        self.pid = pid
        self.handle = None
        self.started = None
        self.exited = False
        try:
            if os.name == 'nt':
                import _winapi
                # Keep a query-only handle so the exit code survives between polls.
                self.handle = _winapi.OpenProcess(_winapi.SYNCHRONIZE | 0x1000, False, pid)
                weakref.finalize(self, _winapi.CloseHandle, self.handle)
            self.started = psutil.Process(pid).create_time()
        except psutil.NoSuchProcess:
            self.exited = True
        except (psutil.AccessDenied, OSError) as exc:
            self.exited = getattr(exc, 'winerror', None) == 87  # invalid PID

    def _exit_status(self):
        if self.handle is not None:
            import _winapi
            if _winapi.WaitForSingleObject(self.handle, 0) == 0:
                code = _winapi.GetExitCodeProcess(self.handle)
                return dict(alive=False, failed=code != 0, progress=None,
                            detail=f'PID {self.pid} 종료 코드 {code}')
        if self.exited:
            return dict(alive=False, progress=None, detail=f'PID {self.pid} 종료')
        return None

    def __call__(self):
        label = f'PID {self.pid}'
        unknown = dict(alive=None, progress=None, detail=f'{label} 상태 확인 불가')
        try:
            if result := self._exit_status():
                return result
            if self.started is None:
                # Never bind to a PID first seen without a verifiable identity.
                if not psutil.pid_exists(self.pid):
                    self.exited = True
                    return self._exit_status()
                return unknown
            owner = psutil.Process(self.pid)
            if owner.create_time() != self.started:
                self.exited = True
                return dict(alive=False, progress=None, detail=f'{label} 재사용 감지')
            if owner.status() in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                self.exited = True
                return dict(alive=False, progress=None, detail=f'{label} 종료')

            # CPU and child changes are corroborating activity, not proof of success.
            samples = []
            children = owner.children(recursive=True)
            ignored = {os.getpid()}
            if any(child.pid in ignored for child in children):
                # A desktop helper launched by this watcher must not rearm alerts.
                ignored.update(child.pid for child in psutil.Process().children(recursive=True))
            for process in [owner, *children]:
                if process.pid in ignored:
                    continue
                try:
                    times = process.cpu_times()
                    samples.append((process.pid, process.create_time(), times.user + times.system))
                except psutil.NoSuchProcess:
                    if process is owner:
                        raise
            return dict(alive=True, progress=tuple(sorted(samples)),
                        detail=f'{label} 및 하위 프로세스 {len(samples) - 1}개 CPU 시간')
        except psutil.NoSuchProcess:
            self.exited = True
            return self._exit_status()
        except (psutil.AccessDenied, OSError):
            return unknown
