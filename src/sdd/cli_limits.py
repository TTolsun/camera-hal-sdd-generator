"""Detect provider limits in CLI diagnostics, including intermediate retry warnings."""
import json
import re
import os
import signal
import subprocess
import sys
import time
from queue import Empty, Queue
from threading import Thread


_LIMIT = re.compile(
    r'\b(?:http(?:[_ -]?status(?:[_ -]?code)?)?|status(?:[_ -]?code)?|code)'
    r'(?:/\d(?:\.\d)?)?["\s:=_-]+429\b|\b429\s+too\s+many\b|too many requests|'
    r'(?:rate|usage|session)[ _-]?limit(?:ed|[ _-](?:reached|exceeded))?\b|'
    r'(?:insufficient_quota|quota[ _-](?:exceeded|exhausted|reached)|out of quota)\b|hit your .*limit|사용(?:량)?\s*한도', re.I)


def limited(line):
    """Ignore normal structured assistant content and token counts."""
    try:
        event = json.loads(line)
    except ValueError:
        event = None
    if isinstance(event, dict):
        if event.get("type") in ("item.completed", "item.started", "item.updated"):
            if (event.get("item") or {}).get("type") in ("agent_message", "reasoning"):
                return False
        if event.get("type") == "turn.completed" and not event.get("error"):
            return False
    return bool(_LIMIT.search(line))


def check_session(root):
    """Catch an interrupted write before starting another sequential call."""
    marker = root / "limit"
    if marker.exists():
        raise RuntimeError("usage-limit")
    for log in root.glob("*/events.jsonl"):
        with log.open(encoding="utf8", errors="replace") as stream:
            if any(diagnostic(line) for line in stream):
                marker.write_text(log.parent.name, encoding="utf8")
                raise RuntimeError("usage-limit")


def diagnostic(line):
    """Only structured diagnostics or explicit warning lines on a content channel."""
    try:
        event = json.loads(line)
    except ValueError:
        return bool(re.search(r"\bhttp_status_code\s*=\s*429\b", line, re.I))
    if not isinstance(event, dict):
        return False
    kind = str(event.get("type", "")).lower()
    return (bool(event.get("error")) or any(k in event for k in ("status_code", "http_status_code"))
            or kind in ("error", "warning", "retry", "turn.failed", "response.failed")) and limited(line)


def launch(argv, **kwargs):
    """Do not let a Windows CLI spawn descendants before it belongs to our job."""
    if os.name != "nt":
        return subprocess.Popen(argv, start_new_session=True, **kwargs)
    # Popen closes the initial thread handle. Instead of suspending that thread,
    # gate a minimal launcher on a single byte before passing the same pipes on.
    gate = ("import os,sys,subprocess\n"
            "if os.read(0,1)!=b'!': sys.exit(1)\n"
            "sys.exit(subprocess.call(sys.argv[1:]))")
    proc = subprocess.Popen([sys.executable, "-I", "-S", "-c", gate, *argv],
                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, **kwargs)
    try:
        _assign_job(proc)
        proc.stdin.write("!" if proc.text_mode else b"!")
        proc.stdin.flush()
    except BaseException:
        terminate(proc)
        release_tree(proc)
        raise
    return proc


def _assign_job(process):
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateJobObjectW(None, None)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if not kernel.AssignProcessToJobObject(handle, int(process._handle)):
        error = ctypes.get_last_error()
        kernel.CloseHandle(handle)
        raise ctypes.WinError(error)
    process._sdd_job = kernel, handle


def release_tree(process):
    if job := getattr(process, "_sdd_job", None):
        kernel, handle = job
        kernel.CloseHandle(handle)
        del process._sdd_job


def terminate(process):
    """Kill a dedicated process group when available, never the caller's group."""
    if job := getattr(process, "_sdd_job", None):
        kernel, handle = job
        kernel.TerminateJobObject(handle, 1)
    elif os.name == "nt" and process.poll() is None:
        try:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           capture_output=True, timeout=5, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
    elif os.name != "nt":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.kill()
    process.wait(timeout=5)


def stream(process, timeout, prompt=None):
    """Concurrent pipe reads with a single deadline, including final pipe closure."""
    deadline = time.monotonic() + timeout
    events = Queue()

    def read(name, pipe):
        try:
            with pipe:
                for line in pipe:
                    events.put((name, line))
        except Exception as exc:
            events.put((name, exc))
        finally:
            events.put((name, None))

    def send():
        try:
            with process.stdin:
                process.stdin.write(prompt)
        except BrokenPipeError:
            pass
        except Exception as exc:
            events.put(("stdin", exc))

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise subprocess.TimeoutExpired(process.args, timeout)
        return seconds

    pipes = {n: getattr(process, n) for n in ("stdout", "stderr") if getattr(process, n) is not None}
    for name, pipe in pipes.items():
        Thread(target=read, args=(name, pipe), daemon=True).start()
    if prompt is not None:
        Thread(target=send, daemon=True).start()
    while pipes:
        try:
            name, value = events.get(timeout=remaining())
        except Empty:
            raise subprocess.TimeoutExpired(process.args, timeout) from None
        if value is None:
            del pipes[name]
        elif isinstance(value, Exception):
            raise value
        else:
            yield name, value
    process.wait(timeout=remaining())


def monitor(process, log, marker, *, timeout=600, prompt=None):
    """Supervise a sequential JSON CLI, retaining stderr provenance in its log."""
    try:
        for name, line in stream(process, timeout, prompt):
            text = line.decode("utf8", errors="replace")
            if name == "stderr":
                line = (json.dumps(dict(type="warning", message=text)) + "\n").encode()
            log.write(line)
            log.flush()
            if (limited if name == "stderr" else diagnostic)(text):
                marker.write_text(str(log.name), encoding="utf8")
                terminate(process)
                break
    except BaseException:
        terminate(process)
        raise
    finally:
        release_tree(process)
    return process.returncode
