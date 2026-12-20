"""Offline metrics must never dispatch a CLI or manufacture a chapter verdict."""
from pathlib import Path
import runpy

import pytest

from sdd.design_study import revision_review

bench = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/editorial_replay.py"))


def test_projection_stops_before_grading_and_keeps_inputs_fixed(monkeypatch):
    def forbidden(*args):
        raise AssertionError("Live call during offline sizing")
    monkeypatch.setattr(revision_review, "invoke", forbidden)
    data = dict(sources={"src/queue.cpp": "return 1;"},
                answers={"task_1": dict(task="누가 기다리나요?", solved=True, role="caller",
                                        answer="호출자", basis="본문")})
    short = bench["measure"]("호출자가 기다립니다.", data, "짧게")
    long = bench["measure"]("호출자가 기다립니다.", data, "조건을 빠뜨리지 마세요.")
    assert revision_review.invoke is forbidden
    assert short["payload_sha256"] == long["payload_sha256"]
    assert short["chars"]["draft"] < long["chars"]["draft"]
    assert all(short["chars"][k] == long["chars"][k] > 0 for k in ("reader", "technical", "design"))
    assert "passed" not in short
    assert bench["measure"]("다른 글", data, "짧게")["payload_sha256"] != short["payload_sha256"]


def test_cannot_double_count_a_shared_archive(tmp_path):
    with pytest.raises(ValueError, match="Duplicate"):
        bench["report"]({"one": {"root": tmp_path}, "two": {"root": tmp_path}}, "")
