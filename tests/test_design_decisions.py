import pytest

from sdd.design_study.decisions import analyze_decisions


SOURCES = {"a.cpp": "// Wait until released\nif (busy)  return;\n…\nsubmit();"}
GAP = dict(question="언제 다시 제출하나?", reason="반환 경로 미확인", terms=["submit"])
ALTERNATIVE = dict(condition="독립 저장소가 있으면", alternative="복사본을 제출한다",
                   tradeoff="원본을 기다리지 않아도 되지만 복사본을 유지해야 한다")


def _decision(**changes):
    return {**dict(constraint="버퍼 사용 중", choice="재제출 보류", basis="inferred",
                   alternatives=[ALTERNATIVE], evidence=[dict(file="a.cpp", quote="if (busy) return;")]),
            **changes}


def _run(decisions, gaps):
    def ask(system, payload, schema):
        assert set(payload) == {"sources", "brief", "knowledge"}
        assert payload["brief"] == {"chapter": 1, "assigned": ["재사용"]}
        assert payload["sources"] == SOURCES
        assert schema["additionalProperties"] is False
        return dict(decisions=decisions, gaps=gaps)

    return analyze_decisions(SOURCES, {"problem": "보류"},
                             dict(chapter=1, assigned=["재사용"], tasks=["비공개"], original="기존 글"), ask)


def test_research_sees_revision_request_but_not_other_manuscripts():
    def ask(system, data, schema):
        assert data["brief"] == {"requests": ["제출 조건을 확인하세요."]}
        return dict(decisions=[], gaps=[GAP])

    brief = dict(requests=[dict(revision="제출 조건을 확인하세요.", reason="검토 자료")],
                 related=[dict(article="다른 장의 본문")])
    assert analyze_decisions(SOURCES, {}, brief, ask)["gaps"] == [GAP]


def test_preserve_exact_source_for_inference_and_optional_alternative():
    result = _run([_decision()], [GAP])
    item, = result["decisions"]
    assert item["basis"] == "inferred" and item["alternatives"] == [ALTERNATIVE]
    assert item["evidence"][0]["quote"] == "if (busy)  return;"
    assert result["gaps"] == [GAP]


def test_explicit_rationale_needs_no_hypothetical_option():
    item = _decision(basis="documented", evidence=[dict(file="a.cpp", quote="// Wait until released")],
                     alternatives=[])
    assert _run([item], []) == dict(decisions=[item], gaps=[])


def test_no_forced_decision_or_gap():
    assert _run([], [GAP]) == dict(decisions=[], gaps=[GAP])
    assert _run([], []) == dict(decisions=[], gaps=[])


@pytest.mark.parametrize("changes", [
    dict(basis="historical"), dict(choice=" "), dict(constraint=""), dict(evidence=[]),
    dict(evidence=[dict(file="missing.h", quote="submit();")]),
    dict(evidence=[dict(file="a.cpp", quote="return; submit();")]),
    dict(evidence=[dict(file="a.cpp", quote="release();")]),
    dict(alternatives=[dict(ALTERNATIVE, condition="")]),
    dict(alternatives=[dict(ALTERNATIVE, tradeoff="")]),
])
def test_invalid_choice_rejected(changes):
    with pytest.raises(ValueError):
        _run([_decision(**changes)], [])


@pytest.mark.parametrize("gaps", [[GAP, GAP], [dict(GAP, terms=[])], [dict(GAP, terms=["x", "x"])],
                                   [dict(GAP, reason="")]])
def test_require_one_actionable_question_at_most(gaps):
    with pytest.raises(ValueError):
        _run([], gaps)


def test_missing_source_prevents_call():
    with pytest.raises(ValueError, match="소스"):
        analyze_decisions({}, {}, {}, lambda *_: pytest.fail("no evidence"))
