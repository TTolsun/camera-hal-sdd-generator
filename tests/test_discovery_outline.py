import pytest

from sdd.design_study.outline import markdown, plan


CONCEPTS = [dict(name=name, principle="처리 단계 분리", example="중단", limit="기기 미확인",
                 files=["private.cpp"]) for name in ("접수", "완료", "성능")]


@pytest.fixture
def outline():
    return dict(title="한 요청의 여정", premise="알림이 왔는데 왜 화면은 그대로일까요?", chapters=[
        dict(title="접수하면 촬영이 끝날까?", goal="접수와 처리가 갈라지는 지점을 봅니다.",
             task="요청 두 개가 겹치면?", concepts=[1], requires=[], transition="처리 결과로 이동"),
        dict(title="알림은 무엇을 보장할까?", goal="결과를 사용할 조건을 살펴봅니다.",
             task="재설정 직후라면?", concepts=[2], requires=[1], transition="결론 정리"),
    ], deferred=[dict(concept=3, reason="측정 자료 없음")])


def test_editorial_notes_and_evidence_stay_private(outline):
    calls = []

    def ask(system, payload, schema):
        calls.append(payload)
        assert "private.cpp" not in str(payload)
        assert schema["additionalProperties"] is False
        return outline

    article = markdown(plan(CONCEPTS, ask))
    assert len(calls) == 1
    assert [c["name"] for c in calls[0]["concepts"]] == ["접수", "완료", "성능"]
    assert article.startswith("# 한 요청의 여정\n\n알림이 왔는데")
    assert article.index("1장. 접수") < article.index("2장. 알림")
    for chapter in outline["chapters"]:
        assert chapter["goal"] in article
        assert chapter["task"] not in article and chapter["transition"] not in article
    assert "측정 자료 없음" not in article


def test_mixed_language_premise_requires_revision_even_after_positive_review(outline):
    from sdd.design_study.project import _review
    outline["premise"] = "모듈in alustuksen 단계는 왜 필요할까요?"
    result = _review(outline, CONCEPTS, lambda *_: {"issues": [], "rationale": "통과"})
    assert result["issues"]


@pytest.mark.parametrize("change", [
    {"concepts": []}, {"concepts": [1]}, {"concepts": [2, 3]}, {"concepts": [4]},
    {"requires": [2]}, {"requires": [1, 1]}, {"requires": [0]}, {"requires": [1.0]},
    {"task": "요청 두개가 겹치면?"}, {"goal": "접수와 처리가 갈라지는 지점을 봅니다."},
    {"task": "중단?"}, {"task": "알림은 무엇을 보장할까?"},
    {"transition": " "}, {"title": "근거\n## 삽입"}, {"extra": "누출"},
])
def test_invalid_chapter_rejected(outline, change):
    outline["chapters"][1].update(change)
    with pytest.raises(ValueError):
        plan(CONCEPTS, lambda *_: outline)


def test_missing_deferred_concept_and_empty_inputs(outline):
    outline["deferred"].clear()
    with pytest.raises(ValueError, match="개념"):
        plan(CONCEPTS, lambda *_: outline)
    with pytest.raises(ValueError):
        plan([], lambda *_: pytest.fail("empty inputs"))
