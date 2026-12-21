"""A chapter must explain its purpose even when the reader solves the detailed task."""
from copy import deepcopy

import pytest

from sdd.design_study import author, compact, evaluation, revision_checks
from sdd.design_study.concept_polish import polish
from sdd.design_study.concept_titles import arrange


def sample():
    return dict(plan="내부 메모", title="출력 버퍼의 수명",
                opening="저장 작업이 끝날 때까지 호출자는 버퍼를 유지합니다.",
                sections=[dict(heading="완료 통지", lead="작업자가 저장 결과를 알립니다.",
                               explanation="취소하면 -ECANCELED를 반환합니다.", findings=[1, 2],
                               nodes=["작업자", "호출자"], visual_reason="책임",
                               edges=[dict(start=1, end=2, label="결과 통지")])])


def test_opening_is_required_for_writing_but_archived_text_is_stable():
    draft = sample()
    opening = draft.pop("opening")
    old = author.markdown(draft)
    assert old.startswith("# 출력 버퍼의 수명\n\n## 완료 통지")
    with pytest.raises(author.DraftError, match="도입"):
        author.write({"findings": [{}, {}]}, "수명", lambda *a: draft)
    assert author.markdown(dict(draft, opening=opening)) == old.replace("## 완료", opening+"\n\n## 완료")
    for bad in (" ", draft["title"], draft["sections"][0]["lead"], "도입\n## 주입"):
        with pytest.raises(ValueError):
            author.markdown(dict(draft, opening=bad))


def test_delta_cannot_silently_lose_findings():
    draft = sample()
    knowledge = dict(findings=[{}, {}])
    row = dict(draft["sections"][0], findings=[1])
    patch = dict(title=draft["title"], opening="작업자가 버퍼를 읽습니다.", changes=[dict(number=1, section=row)])
    with pytest.raises(author.DraftError, match="근거 번호"):
        compact.repair(draft, knowledge, "수명", "도입 수정", lambda *a: patch, "", 12)
    patch["changes"] = []
    revised = compact.repair(draft, knowledge, "수명", "도입 수정", lambda *a: patch, "", 12)
    assert revised["sections"] == draft["sections"] and revised["opening"] != draft["opening"]
    old = dict(draft, opening="실패하면 5초 후에 다시 시도합니다.")
    assert revision_checks.contract(old, revised)["1"] == [1, old["opening"]]


@pytest.mark.parametrize("oriented", [False, True])
def test_orientation_is_separate_from_solving_the_task(oriented):
    def ask(system, data, schema):
        if "task" in data:
            assert set(data) == {"task", "article"} and "oriented" in schema["required"]
            return dict(role="신입", solved=True, answer="-ECANCELED", basis="완료 통지 절",
                        oriented=oriented, orientation="버퍼를 유지하는 주체")
        assert data["prior_article"] == "이전 예외" and "현재 소스" in system
        return dict(task_1=dict(file="queue.c", outcome="pass", resolved=True, reason="일치", revision=""))

    result = evaluation.evaluate(author.markdown(sample()), {"queue.c": "return -ECANCELED;"}, ["취소 결과"], ask,
                                 prior_article="이전 예외")
    assert result["passed"] is oriented
    if not oriented:
        assert "장 도입" in result["feedback"] and "sequence" in result["feedback"]


def test_volume_keeps_opening_outside_movable_sections():
    draft = sample()
    draft["sections"].append(dict(draft["sections"][0], heading="취소 처리", lead="저장을 취소합니다."))
    page = "chapter-01.md"
    pages = {"index.md": "# 안내", page: author.markdown(draft)}
    nav = dict(pages=[dict(path="index.html", group="start"), dict(path="chapter-01.html", group="dev")])
    plan = dict(chapters=[dict(path="chapter-01.html", title=draft["title"], ko="버퍼 수명",
                               en="Buffer lifetime", sections=[dict(id="1.2", heading="취소 처리"),
                                                               dict(id="1.1", heading="완료 통지")])], edits=[])

    def order(system, data, schema):
        assert data["chapters"][0]["opening"] == draft["opening"]
        return deepcopy(plan)

    revised, _, _ = arrange(pages, nav, order)
    final, _, _ = polish(revised, plan, [], lambda *a: dict(orders=[], replacements=[]))
    assert final[page].count(draft["opening"]) == 1
    assert final[page].index(draft["opening"]) < final[page].index("## 취소") < final[page].index("## 완료")
    assert "-ECANCELED" in final[page]
