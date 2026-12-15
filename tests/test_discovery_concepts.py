import pytest

from sdd.design_study.concepts import discover


WINDOWS = {"jobs.cc": "if (ready)\n\tenqueue(job);\n…\nrun(job);",
           "stop.cc": "if (stopping) cancel(job);"}


def _answer():
    return {"concepts": [
        dict(name="작업 대기", principle="준비된 작업을 큐에 넣는다.",
             example="준비되지 않은 작업은 이 큐에 넣지 않는다.", limit="다른 제출 경로는 알 수 없다.",
             evidence=[dict(file="jobs.cc", quote=" if (ready)   enqueue(job); ")]),
        dict(name="작업 취소", principle="종료 중 작업을 취소한다.",
             example="종료 상태에서 취소를 호출한다.", limit="취소와 실행의 순서는 알 수 없다.",
             evidence=[dict(file="jobs.cc", quote="run(job);"),
                       dict(file="stop.cc", quote="if (stopping) cancel(job);"),
                       dict(file="stop.cc", quote="cancel(job);")]),
    ]}


def test_one_discovery_preserves_original_source_and_derives_files():
    calls = []

    def ask(system, payload, schema):
        calls.append(payload)
        assert schema["additionalProperties"] is False
        return _answer()

    queue, stop = discover(WINDOWS, ask)
    assert calls == [{"windows": WINDOWS}]
    assert queue["files"] == ["jobs.cc"]
    assert queue["evidence"] == [{"file": "jobs.cc", "quote": "if (ready)\n\tenqueue(job);"}]
    assert stop["files"] == ["jobs.cc", "stop.cc"]
    assert len(stop["evidence"]) == 3


@pytest.mark.parametrize("quote", [
    "", "  ", ";", "start(job);", "queue(job);", "if (rea dy)", "if(ready)",
    "enqueue(job); run(job);", "enqueue(job);\n…\nrun(job);", "cancel(job);",
])
def test_no_invented_or_spliced_evidence(quote):
    answer = _answer()
    answer["concepts"][0]["evidence"][0]["quote"] = quote
    with pytest.raises(ValueError):
        discover(WINDOWS, lambda *_: answer)


@pytest.mark.parametrize("change", [
    lambda rows: rows.pop(),
    lambda rows: rows.extend(dict(rows[0], name=str(i)) for i in range(4)),
    lambda rows: rows[0].update(evidence=[]),
    lambda rows: rows[0].update(limit=" "),
    lambda rows: rows[0].update(name="작업   취소"),
    lambda rows: rows[0]["evidence"][0].update(file="unknown.cc"),
    lambda rows: rows[0].update(files=["unknown.cc"]),
])
def test_rejects_invalid_concepts(change):
    answer = _answer()
    change(answer["concepts"])
    with pytest.raises(ValueError):
        discover(WINDOWS, lambda *_: answer)


@pytest.mark.parametrize("windows", [{}, {"": "run();"}, {"jobs.cc": " "}])
def test_missing_input_skips_cli(windows):
    with pytest.raises(ValueError):
        discover(windows, lambda *_: pytest.fail("no usable sources"))
