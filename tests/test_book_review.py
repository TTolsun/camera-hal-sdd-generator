import pytest

from sdd.design_study.book_review import audit


OUTLINE = dict(title="설계", premise="카메라는 언제 준비될까?", chapters=[
    dict(title="준비", goal="준비 조건", task="비공개 시험 A", requires=[]),
    dict(title="전송", goal="전송 조건", task="비공개 시험 B", requires=[1])])
MODEL = dict(purpose="요청 처리", gaps=[dict(question="실행 시간은?")])
ARTICLES = {2: "전송 결과", 1: "준비 과정\n" * 5000}
COVERAGE = [dict(chapter=1, finding="준비 조건을 설명함"), dict(chapter=2, finding="준비 후 전송함")]
ISSUE = dict(kind="duplicate", chapter=2, related=[1], reason="준비 과정을 반복", revision="첫 장으로 연결")


def test_complete_book_in_order_without_test_prompts():
    calls = []
    review = dict(coverage=COVERAGE, issues=[ISSUE, dict(ISSUE, kind="gap", related=[])], rationale="검토")

    def ask(system, payload, schema):
        calls.append(payload)
        assert schema["additionalProperties"] is False
        return review

    assert audit(OUTLINE, MODEL, ARTICLES, ask) == review
    payload, = calls
    assert "비공개" not in str(payload) and "task" in OUTLINE["chapters"][0]
    assert payload["architecture"] == MODEL
    assert payload["outline"]["chapters"][1]["requires"] == [1]
    assert payload["articles"] == [dict(chapter=i, body=ARTICLES[i]) for i in (1, 2)]


@pytest.mark.parametrize("articles", [{}, {1: "a"}, {1: "a", 2: " "}, {1: "a", 2: "b", 3: "c"},
                                      {True: "a", 2: "b"}, {1: "a", 2: 7}])
def test_invalid_book_not_sent(articles):
    with pytest.raises(ValueError):
        audit(OUTLINE, MODEL, articles, lambda *_: pytest.fail("incomplete book"))


@pytest.mark.parametrize("coverage", [[], COVERAGE[:1], COVERAGE * 2, [
    COVERAGE[0], dict(chapter=2.0, finding="확인")], [COVERAGE[0], dict(chapter=3, finding="확인")],
    [COVERAGE[0], dict(chapter=2, finding=" ")]])
def test_pass_requires_every_chapter_once(coverage):
    with pytest.raises(ValueError):
        audit(OUTLINE, MODEL, ARTICLES, lambda *_: dict(coverage=coverage, issues=[], rationale="전체 확인"))


@pytest.mark.parametrize("change", [
    dict(chapter=3), dict(chapter=2.0), dict(related=[1.0]), dict(related=[True]), dict(related=[1, 1]),
    dict(related=[3]), dict(related=[2]), dict(related=[]), dict(kind="contradiction", related=[]),
    dict(kind="typo"), dict(reason=" "), dict(revision="")])
def test_every_revision_has_grounded_chapter_ids_and_action(change):
    review = dict(coverage=COVERAGE, issues=[dict(ISSUE, **change)], rationale="검토")
    with pytest.raises(ValueError):
        audit(OUTLINE, MODEL, ARTICLES, lambda *_: review)


def test_budget_failure_propagates_without_shortening_or_retry():
    def ask(*_):
        nonlocal calls
        calls += 1
        raise RuntimeError("input limit")

    calls = 0
    with pytest.raises(RuntimeError, match="input limit"):
        audit(OUTLINE, MODEL, ARTICLES, ask)
    assert calls == 1
