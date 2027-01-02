"""Evidence classification on synthetic, page-local examples."""
import pytest

from sdd.editorial import READER_GOALS

from sdd.first_read import assess
from sdd.first_read_quotes import PageQuotes, summary, supported


@pytest.mark.parametrize("source, quote, kind", [
    ("어댑터는 열기 요청을 받습니다.", "어댑터가 열기 요청을 받습니다.", "particle"),
    ("장치가 연결됩니다.", "장치는 연결됩니다.", "particle"),
    ("전원은 켜져 있습니다.", "전원이 켜져 있습니다.", "particle"),
    ("앱이 요청을 제출합니다.", "앱은 요청을 제출합니다.", "particle"),
    ("등록이  끝나면\n알립니다.", "등록은 끝나면 알립니다.", "particle"),
    ("wait for  \r\n   completion", "wait for completion", "layout"),
    ("wait for completion", "wait\nfor completion", "layout"),
    ("`run()`을\n호출합니다.", "`run()`을 호출합니다.", "layout"),
    ("A duplicate is neither  \n> stored nor announced.", "A duplicate is neither stored nor announced.", "layout"),
])
def test_match_recovers_contiguous_source_offsets(source, quote, kind):
    prefix = "앞 문단\n\n> "
    page = prefix + source + "\n\n다음 문단"
    check = PageQuotes(page).match(quote)
    assert check == dict(kind=kind, start=len(prefix), end=len(prefix) + len(source), source=source)
    assert supported([check])
    assert PageQuotes(page + "\n" + quote).match(quote)["kind"] == "exact"


@pytest.mark.parametrize("source, quote", [
    ("장치가 앱을 엽니다", "장치를 앱이 엽니다"),
    ("장치만 필요합니다", "장치는 필요합니다"),
    ("장치도 필요합니다", "장치가 필요합니다"),
    ("버퍼를 반환합니다", "버퍼가 반환합니다"),
    ("어댑터는 열기 전에 검사합니다", "어댑터가 검사합니다"),
    ("어댑터는 확인하지 않습니다", "어댑터가 확인합니다"),
    ("제출하지 않습니다", "제출하지않습니다"),
    ("등록할 때", "登録할 때"),
    ("입력은 10개", "입력이 11개"),
    ("`-EINVAL` 반환", "`-EACCES` 반환"),
    ("`a  b`", "`a b`"),
    ("`a b`", "a  b"),
    ("`장치는 확인`", "`장치가 확인`"),
    ("```text\n장치는 확인\n```", "장치가 확인"),
    ("```c\nx = a\n> b;\n```", "a b;"),
    ("value\n> threshold", "value threshold"),
    ("다른장치는 작동", "장치가 작동"),
    ("장치는 작동", "장치가"),
    ("장치는 정상, 전원은 꺼짐", "장치가 정상, 전원이 꺼짐"),
    ("정상\n추가 조건\n시작", "정상 시작"),
    ("정상 후 제출", "정상 … 제출"),
])
def test_unsupported_changes_fail_closed(source, quote):
    assert PageQuotes(source).match(quote) == {"kind": "unmatched"}


@pytest.mark.parametrize("quotes, failed", [
    (["장치가 준비", "이후 제출"], False), (["장치가 준비", "없음"], True),
    (["장치가 준비", "  "], True), ([], True),
])
def test_gate_checks_every_quote_and_keeps_raw_answer(quotes, failed):
    page = "장치는 준비\n이후 제출"
    item = dict(role="team", reader="독자", questions=["언제?"], completion=[])
    row = dict(answer="준비 후", quotes=quotes, obstacle="", reading="clear")
    result = assess(item, page, {"other": "없음"}, lambda *_: dict(answers=[row]),
                    lambda *_: dict(assessment="확인", goals={key: dict(status="met", quote="장치는", reason="과업 해결")
                         for key in READER_GOALS}, findings=[]), None)
    assert result["passed"] is not failed
    assert result["unsupported_answers"] == ([1] if failed else [])
    assert "quote_checks" not in row
    assert result["answers"][0]["quotes"] == quotes
    assert summary({"one": result})["particle"] == (["one"] if quotes else [])


def test_reviewer_uses_same_rule_and_does_not_override_blocking_verdict():
    page = "장치는 연결\n후 제출"
    item = dict(role="vendor", reader="독자", questions=["언제?"], completion=[])
    row = dict(answer="바로 제출", quotes=["장치는 연결"], obstacle="", reading="clear")
    issue = dict(impact="blocked_task", location="도입", reason="선행 조건 누락", flow="other")
    decision = dict(finding=1, question=1, cause="answer_omission", reason="연결이 필요",
                    quotes=["장치가 연결 후 제출", "연결 후 제출"])
    result = assess(item, page, {}, lambda *_: dict(answers=[row]),
                    lambda *_: dict(assessment="확인", goals={key: dict(status="met", quote="장치는", reason="과업 해결")
                         for key in READER_GOALS}, findings=[issue]),
                    lambda *_: dict(decisions=[decision]))
    assert not result["passed"]
    attribution, = result["attributions"]
    assert attribution["cause"] == "answer_omission" and attribution["evidence_verified"]
    assert [x["kind"] for x in attribution["quote_checks"]] == ["particle", "layout"]
    assert summary({"one": result}) == dict(particle=["one"], layout=["one"], missing=[], unmatched=[])
