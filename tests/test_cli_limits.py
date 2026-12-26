import sys
import subprocess

import pytest

from sdd.cli_limits import check_session, limited, monitor


@pytest.mark.parametrize("line", [
    'WARN retrying response stream delay=6s http_status_code=429',
    '{"status_code":429}', 'HTTP/2 429', 'HTTP 429', '429 Too Many Requests',
    '{"error":{"code":"usage_limit_reached"}}', "quota exceeded", "rate limit",
])
def test_limit(line):
    assert limited(line)


def test_response_content():
    from sdd.cli_agent import failed_status
    from sdd.cli_limits import diagnostic

    assert failed_status("quota remaining: 100 requests") == "cli-failure"
    assert not diagnostic("Warning: rate limit exceeded")
    assert diagnostic('{"type":"warning","message":"HTTP 429"}')
    assert not limited('{"type":"item.completed","item":{"type":"agent_message","text":"HTTP 429"}}')
    assert not limited('{"type":"turn.completed","usage":{"output_tokens":429}}')
    assert not limited("http_status_code=4299")
    assert not limited("quota remaining: 100 requests")


def test_structured_stdout_retry_warning(tmp_path):
    from sdd.cli_agent import run
    code = """import time
print('{"type":"error","message":"HTTP 429"}', flush=True)
time.sleep(3)
print('retried')
"""
    result = run([sys.executable, "-c", code], cwd=tmp_path, prompt="", timeout=10, event_stream=True)
    assert result.returncode and "retried" not in result.stdout
    answer = "print('http_status_code=429'); print('done')"
    result = run([sys.executable, "-c", answer], cwd=tmp_path, prompt="", timeout=10)
    assert result.returncode == 0 and "done" in result.stdout


def test_silent_process_has_a_deadline(tmp_path):
    with (tmp_path / "events.jsonl").open("wb") as log:
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"],
                              stdout=subprocess.PIPE) as proc:
            with pytest.raises(subprocess.TimeoutExpired):
                monitor(proc, log, tmp_path / "limit", timeout=0.3)
            assert proc.poll() is not None


def test_orphan_pipe_does_not_block_forever(tmp_path):
    from sdd.cli_agent import run

    code = ("import subprocess,sys,time; time.sleep(.15); "
            "subprocess.Popen([sys.executable,'-c','import time; time.sleep(8)'],"
            "stderr=sys.stderr, stdout=subprocess.DEVNULL)")
    with pytest.raises(RuntimeError, match="초과"):
        run([sys.executable, "-c", code], cwd=tmp_path, prompt="", timeout=1)


def test_diagnostic_stops_common_cli(tmp_path):
    from sdd.cli_agent import failed_status, run

    code = ("import sys,time; print('WARN http_status_code=429',file=sys.stderr,flush=True);"
            "time.sleep(3); print('retried')")
    result = run([sys.executable, "-c", code], cwd=tmp_path, prompt="", timeout=10)
    assert result.returncode and "retried" not in result.stdout
    assert failed_status(result.stderr) == "usage-limit"


def test_stop_before_retry_and_recover_lost_marker(tmp_path):
    folder = tmp_path / "one"
    folder.mkdir()
    marker = tmp_path / "limit"
    check_session(tmp_path)
    with (folder / "events.jsonl").open("wb") as log:
        code = "import time;print('http_status_code=429',flush=True);time.sleep(3);print('retry')"
        with subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE) as p:
            assert monitor(p, log, marker) != 0
    assert marker.is_file()
    with pytest.raises(RuntimeError, match="usage-limit"):
        check_session(tmp_path)
    marker.unlink()
    with pytest.raises(RuntimeError, match="usage-limit"):
        check_session(tmp_path)
    assert marker.exists()
