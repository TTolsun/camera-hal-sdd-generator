from copy import deepcopy

import pytest

from sdd.design_study.editor import brief_for, plan_edition


OUTLINE = dict(title="출력", premise="두 번째가 먼저 끝난다면?", chapters=[
    dict(title="대기", goal="순서 확인", task="비공개 시험 A", concepts=[2], requires=[]),
    dict(title="반환", goal="반환 조건", task="비공개 시험 B", concepts=[1, 3], requires=[1])])
MODEL = dict(purpose="처리 순서", gaps=[dict(question="처리 시간은?")], notes="비공개")
PRINCIPLES = [dict(id=i, name=f"원리 {i}", evidence="비공개") for i in range(1, 4)]
PLAN = dict(opening="뒤 요청이 먼저 완료됨", throughline="두 요청 추적", payoff="반환 시점 예측",
            chapters=[dict(chapter=1, focus=2, role="대기 조건", scene="두 건 제출", bridge="완료 이후", format="사례 추적"),
                      dict(chapter=2, focus=3, role="반환 조건", scene="순서 역전", bridge="처음 예상과 비교", format="시간 순서")])


def test_editor_receives_no_test_or_raw_evidence():
    def ask(system, data, schema):
        assert "비공개" not in str(data)
        assert data["outline"]["chapters"][1]["requires"] == [1]
        assert data["principles"][2]["name"] == "원리 3"
        assert data["architecture"]["gaps"] == MODEL["gaps"]
        return PLAN

    edition = plan_edition(OUTLINE, MODEL, PRINCIPLES, ask)
    first, last = brief_for(edition, 1), brief_for(edition, 2)
    assert first["first"] and not first["last"] and last["last"] and not last["first"]
    assert first["throughline"] == last["throughline"] == PLAN["throughline"]
    assert first["payoff"] == last["payoff"] == PLAN["payoff"]
    assert first["role"] not in str(last) and last["scene"] not in str(first)


@pytest.mark.parametrize("update", [
    {"chapter": 1}, {"chapter": 2.0}, {"focus": 2}, {"focus": 1.0},
    {"format": "사례 추적"}, {"role": "대기 조건?"}, {"bridge": "  "}, {"scene": ""}, {"task": "답"}])
def test_bad_editorial_scope_rejected(update):
    edition = deepcopy(PLAN)
    edition["chapters"][1].update(update)
    with pytest.raises(ValueError):
        plan_edition(OUTLINE, MODEL, PRINCIPLES, lambda *_: edition)


def test_one_chapter_combines_opening_and_payoff_but_fails_for_longer_outline():
    single = dict(PLAN, chapters=PLAN["chapters"][:1])
    outline = dict(OUTLINE, chapters=OUTLINE["chapters"][:1])
    brief = brief_for(plan_edition(outline, MODEL, PRINCIPLES, lambda *_: single), 1)
    assert brief["first"] and brief["last"]
    with pytest.raises(ValueError):
        plan_edition(OUTLINE, MODEL, PRINCIPLES, lambda *_: single)


@pytest.mark.parametrize("i", [0, 3, True, 1.0, -1])
def test_brief_requires_a_valid_number(i):
    with pytest.raises(ValueError):
        brief_for(PLAN, i)
