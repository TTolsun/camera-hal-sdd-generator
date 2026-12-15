import pytest

from sdd.design_study.origin_analysis import analyze


HISTORY = "history/" + "1" * 40
DESIGN = "design/docs/ownership.rst"
SOURCES = {"queue.cpp": "if (busy)  return;\n…\nenqueue();"}
RECORDS = {HISTORY: "Sharing led to races. Reject copying due to memory cost.",
           DESIGN: "Wait for release to prevent races. Sharing saved memory."}
EMPTY = dict(problem=[], options=[], choice=[], current=[], limits=[])


def _evidence(file, quote):
    return [dict(file=file, quote=quote)]


def _decision():
    return dict(
        problem=[dict(claim="공유 시 경합", evidence=_evidence(HISTORY, "Sharing led to races"))],
        options=[
            dict(kind="rejected", option="복사", tradeoff="메모리 부담",
                 evidence=_evidence(HISTORY, "Reject copying due to memory cost")),
            dict(kind="existing", option="공유", tradeoff="메모리 절약",
                 evidence=_evidence(DESIGN, "Sharing saved memory")),
            dict(kind="hypothetical", option="사용 중이어도 제출한다면", tradeoff="사용 중인 자원을 넘기게 됨",
                 evidence=_evidence("queue.cpp", "if (busy) return;")),
        ],
        choice=[dict(claim="경합 방지를 위해 반환 대기",
                     evidence=_evidence(DESIGN, "Wait for release to prevent races"))],
        current=[dict(claim="사용 중이면 중단", evidence=_evidence("queue.cpp", "if (busy) return;"))],
        limits=[dict(claim="사용 중 제출 불가", evidence=_evidence("queue.cpp", "if (busy) return;"))],
    )


def _run(decision):
    def ask(system, data, schema):
        assert data == dict(sources=SOURCES, records=RECORDS, scope=dict(chapter=1, goal="경합"))
        return decision
    return analyze(SOURCES, RECORDS, dict(chapter=1, goal="경합", task="비공개"), ask)


def test_separate_decision_records_from_current_code():
    result = _run(_decision())
    assert [option["kind"] for option in result["options"]] == ["rejected", "existing", "hypothetical"]
    for item in [*result["current"], *result["limits"], result["options"][2]]:
        assert item["evidence"] == _evidence("queue.cpp", "if (busy)  return;")
    assert _run(dict(_decision(), options=[], limits=[]))["options"] == []


def test_no_supported_decision():
    assert _run(EMPTY) == EMPTY
    for sources, records in (({}, RECORDS), (SOURCES, {})):
        assert analyze(sources, records, {}, lambda *_: pytest.fail()) == EMPTY


@pytest.mark.parametrize("section", ["problem", "choice", "options", "limits"])
def test_history_statistics_are_not_commit_evidence(section):
    summary = "src/a file.cpp +100 -20\nqueue.cpp +2 -1"
    records = {**RECORDS, HISTORY: summary + "\n\n" + RECORDS[HISTORY]}
    assert analyze(SOURCES, records, {}, lambda *_: _decision())["problem"] == _decision()["problem"]
    for quote in ("src/a file.cpp +100 -20", "queue.cpp", "queue.cpp +2 -1 Sharing led"):
        decision = _decision()
        decision[section][0]["evidence"] = _evidence(HISTORY, quote)
        with pytest.raises(ValueError, match="인용"):
            analyze(SOURCES, records, {}, lambda *_: decision)


@pytest.mark.parametrize("section", ["problem", "choice", "current"])
def test_incomplete_decision(section):
    decision = _decision()
    decision[section] = []
    with pytest.raises(ValueError):
        _run(decision)


@pytest.mark.parametrize("section,index,evidence", [
    ("problem", 0, _evidence("queue.cpp", "enqueue();")),
    ("choice", 0, _evidence(HISTORY, "Wait for release")),
    ("current", 0, _evidence(DESIGN, "Sharing saved memory")),
    ("current", 0, _evidence("queue.cpp", "return; enqueue();")),
    ("options", 0, _evidence("queue.cpp", "enqueue();")),
    ("options", 1, _evidence("queue.cpp", "enqueue();")),
    ("options", 2, _evidence(DESIGN, "unrecorded constraint")),
    ("limits", 0, _evidence("unknown", "enqueue();")),
    ("limits", 0, []),
])
def test_reject_wrong_or_missing_evidence(section, index, evidence):
    decision = _decision()
    decision[section][index]["evidence"] = evidence
    with pytest.raises(ValueError):
        _run(decision)


@pytest.mark.parametrize("records", [{"notes": "draft"}, {"design/": "text"}, {HISTORY: " "}])
def test_require_named_record(records):
    with pytest.raises(ValueError):
        analyze(SOURCES, records, {}, lambda *_: pytest.fail())
