"""Keep answer failures distinct from authoring work in standalone checks."""
import pytest

from sdd.editorial import READER_GOALS

from sdd.first_read import assess
from sdd.first_read_causes import summary


PAGE = "시작하기 전에 장치를 선택합니다.\n\n실패하면 제출하지 않습니다."
FIRST, SECOND = PAGE.split("\n\n")


def decision(cause, finding=1, quotes=None):
    return dict(cause=cause, finding=finding, question=1,
                quotes=[SECOND] if quotes is None else quotes, reason="제출 조건 확인")


def assess_page(decisions, impacts=("blocked_task",), citation=FIRST):
    item = dict(role="vendor", reader="new", questions=["언제 제출합니까?"], completion=[])
    findings = [dict(impact=impact, location="제출", reason="확인 필요") for impact in impacts]

    def read(system, data, schema):
        return dict(answers=[dict(answer="장치를 선택합니다.", quotes=[citation], obstacle="", reading="clear")])

    def judge(system, data, schema):
        return dict(assessment="최초 판정", goals={key: dict(status="met", quote="시작하기 전에", reason="과업 해결")
                         for key in READER_GOALS}, findings=findings)

    def check(system, data, schema):
        assert decisions is not None, "Do not recheck minor findings or citations alone"
        assert data["page"] == PAGE
        assert "related" not in data
        assert [f["finding"] for f in data["findings"]] == [
            i for i, impact in enumerate(impacts, 1) if impact != "wording"]
        return dict(decisions=decisions)

    return assess(item, PAGE, {"neighbor": {"headings": ["다른 장"]}}, read, judge, check)


@pytest.mark.parametrize("cause", ["answer_omission", "answer_error"])
def test_reader_failure_is_not_a_document_finding_or_an_automatic_pass(cause):
    result = assess_page([decision(cause, quotes=[FIRST, SECOND])])
    assert not result["passed"]
    assert result["verdict"]["assessment"] == "최초 판정"
    assert result["attributions"][0]["cause"] == cause
    assert summary({"a": result}) == dict(document=[], reader=["a"], uncertain=[], citation=[])


@pytest.mark.parametrize("cause", ["document_gap", "document_error"])
def test_mixed_findings_keep_original_indices_and_do_not_double_count_pages(cause):
    result = assess_page([decision("answer_omission", 4), decision(cause, 1), decision("answer_error", 3)],
                         ("blocked_task", "wording", "false_behavior", "missing_contract"))
    assert not result["passed"]
    assert [x["finding"] for x in result["attributions"]] == [1, 3, 4]
    assert summary({"a": result}) == dict(document=["a"], reader=["a"], uncertain=[], citation=[])


@pytest.mark.parametrize("quotes", [[], [" "], [SECOND, "다른 장"], [FIRST + " / " + SECOND]])
@pytest.mark.parametrize("cause", ["answer_omission", "document_gap"])
def test_unverified_attribution_is_never_actionable(cause, quotes):
    result = assess_page([decision(cause, quotes=quotes)])
    outcome, = result["attributions"]
    assert outcome["cause"] == "uncertain"
    assert outcome["proposed_cause"] == cause
    assert not outcome["evidence_verified"]
    assert summary({"a": result}) == dict(document=[], reader=[], uncertain=["a"], citation=[])


def test_uncertainty_and_citation_failures_remain_visible():
    result = assess_page([decision("uncertain")], citation="누락")
    assert summary({"a": result}) == dict(document=[], reader=[], uncertain=["a"], citation=["a"])
    assert not result["passed"]
    assert not assess_page(None, impacts=(), citation="조작")["passed"]
    assert assess_page(None, impacts=("wording",))["passed"]


@pytest.mark.parametrize("decisions", [
    [], [decision("answer_error", 2)], [decision("answer_error"), decision("answer_error")],
    [dict(decision("answer_error"), question=0)], [dict(decision("answer_error"), question=2)],
])
def test_unmatched_or_duplicate_decisions_fail_closed(decisions):
    with pytest.raises(ValueError):
        assess_page(decisions)
