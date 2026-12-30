from copy import deepcopy

import pytest

from sdd.design_study.concept_polish import polish


FIGURE = "```mermaid\nflowchart LR\n    A[반환] --> B[완료]\n```"
DETAIL = "## 완료 조건\n\n마지막 버퍼가 돌아와야 요청이 끝납니다.\n\n" + FIGURE
BRIDGE = "## 요청 제출\n\n요청을 먼저 제출합니다."
PAGES = {
    "index.md": "# 설계서\n\n안내\n",
    "chapter-02.md": "# 버퍼 관리\n\n## 버퍼 반환\n\n버퍼를 반환합니다.\n\n" + FIGURE + "\n",
    "chapter-01.md": "# 요청 처리\n\n## 반환 순서\n\n버퍼가 돌아오면 요청이 끝납니다.\n\n"
                     + FIGURE + "\n\n" + DETAIL + "\n\n" + BRIDGE + "\n",
}
PLAN = dict(chapters=[
    dict(path="chapter-02.html", title="버퍼 관리", ko="버퍼", en="Buffers",
         sections=[dict(id="2.1", heading="버퍼 반환")]),
    dict(path="chapter-01.html", title="요청 처리", ko="요청", en="Requests",
         sections=[dict(id="1.1", heading="반환 순서"), dict(id="1.2", heading="완료 조건"),
                   dict(id="1.3", heading="요청 제출")])], edits=[])
ORDER = dict(path="chapter-01.html", ids=["1.3", "1.2", "1.1"])
SUMMARY = dict(id="1.1", paragraphs=["버퍼마다 반환 시점이 다릅니다.", "마지막 반환을 확인합니다."],
               covered_by="1.2", reason="완료 조건 절의 그림과 설명이 겹칩니다.")
ISSUES = ["chapter-01.md에서 제출 설명이 늦고 반환 그림이 중복됩니다."]


def _run(orders, replacements):
    pages, plan = deepcopy((PAGES, PLAN))
    response = dict(orders=orders, replacements=replacements)
    result = polish(pages, plan, ISSUES, lambda *_: deepcopy(response))
    assert (pages, plan) == (PAGES, PLAN)
    assert result[2] == response
    return result[:2]


def test_reorder_and_summarize_by_original_id_preserves_other_content():
    pages, plan = _run([ORDER], [SUMMARY])
    expected = deepcopy(PLAN)
    expected["chapters"][1]["sections"].reverse()
    assert plan == expected
    assert list(pages) == list(PAGES)
    text = "\n\n".join(["# 요청 처리", BRIDGE, DETAIL, "## 반환 순서", *SUMMARY["paragraphs"]])
    assert pages == {**PAGES, "chapter-01.md": text + "\n"}


def test_replace_plain_bridge_without_reordering_or_removing_figures():
    text = "요청을 제출한 뒤 버퍼 반환을 기다립니다."
    change = dict(id="1.3", paragraphs=[text], covered_by="", reason="제출과 반환을 연결합니다.")
    pages, plan = _run([], [change])
    assert plan == PLAN
    assert pages == {**PAGES, "chapter-01.md": PAGES["chapter-01.md"].replace("요청을 먼저 제출합니다.", text)}


@pytest.mark.parametrize("orders", [
    [ORDER, ORDER], [dict(ORDER, path="index.html")], [dict(ORDER, ids=["1.1", "1.2"])],
    [dict(ORDER, ids=["1.1", "1.1", "1.3"])], [dict(ORDER, ids=["1.1", "2.1", "1.3"])],
    [dict(ORDER, title="요청 삭제")],
])
def test_reject_invalid_reordering(orders):
    with pytest.raises(ValueError):
        _run(orders, [SUMMARY])


@pytest.mark.parametrize("change", [
    dict(covered_by=""), dict(covered_by="1.1"), dict(covered_by="1.3"), dict(covered_by="2.1"),
    dict(covered_by="9.9"), dict(id="9.9"), dict(reason=" "), dict(heading="새 제목"),
    dict(paragraphs=[]), dict(paragraphs=[" "]), dict(paragraphs=["첫째", "둘째", "셋째"]),
    dict(paragraphs=["## 다른 절"]), dict(paragraphs=["문단\n\n다른 문단"]),
])
def test_require_a_retained_figure_and_only_plain_summary_paragraphs(change):
    with pytest.raises(ValueError):
        _run([ORDER], [dict(SUMMARY, **change)])


@pytest.mark.parametrize("other", [SUMMARY, dict(SUMMARY, id="1.2", covered_by="1.1")])
def test_reject_duplicate_targets_and_mutual_coverage(other):
    with pytest.raises(ValueError):
        _run([], [SUMMARY, other])


@pytest.mark.parametrize("extra", ["### Exception\n\nOnly if 5 devices.", "|name|state|", "- Preserve this"])
def test_summary_cannot_remove_nested_material(extra):
    pages = deepcopy(PAGES)
    pages["chapter-01.md"] += "\n" + extra + "\n"
    changes = dict(orders=[], replacements=[dict(SUMMARY, id="1.3", covered_by="")])
    with pytest.raises(ValueError):
        polish(pages, PLAN, ISSUES, lambda *_: changes)


def test_fix_boundary_keeps_figure_and_other_paragraphs():
    update = dict(id="1.2", position="first", text="요청과 버퍼의 완료는 다릅니다.")
    changes = dict(orders=[], replacements=[], boundaries=[update])
    new, _, _ = polish(PAGES, PLAN, ISSUES, lambda *_: changes, boundaries=True)
    assert new["chapter-01.md"] == PAGES["chapter-01.md"].replace(
        "마지막 버퍼가 돌아와야 요청이 끝납니다.", update["text"])
    update["position"] = "last"
    with pytest.raises(ValueError):
        polish(PAGES, PLAN, ISSUES, lambda *_: changes, boundaries=True)


@pytest.mark.parametrize("term", ["-EAGAIN", "20ms", "-0.25%", "releaseFence", "close()", "0x2a"])
def test_boundary_cannot_erase_unique_technical_detail(term):
    pages = dict(PAGES)
    pages["chapter-01.md"] = pages["chapter-01.md"].replace("먼저 제출합니다.", f"제출한 뒤 {term} 확인.")
    update = dict(id="1.3", position="first", text="요청을 제출하면 끝납니다.")
    changes = dict(orders=[], replacements=[], boundaries=[update])
    with pytest.raises(ValueError, match="수치와 식별자"):
        polish(pages, PLAN, ISSUES, lambda *_: changes, boundaries=True)


def test_duplicate_exception_must_survive_in_final_coverage_target():
    pages = dict(PAGES)
    pages["chapter-01.md"] = pages["chapter-01.md"].replace("끝납니다.", "끝납니다. 단 -EIO는 제외합니다.")
    changes = dict(orders=[], replacements=[SUMMARY], boundaries=[])
    new, _, _ = polish(pages, PLAN, ISSUES, lambda *_: changes, boundaries=True)
    assert new["chapter-01.md"].count("-EIO") == 1
    changes["boundaries"].append(dict(id="1.2", position="first", text="반환하면 끝납니다."))
    with pytest.raises(ValueError, match="수치와 식별자"):
        polish(pages, PLAN, ISSUES, lambda *_: changes, boundaries=True)


def test_polish_protects_standalone_conditions_and_leaves_legacy_prompt_intact():
    from sdd.editorial import READING_FLOW

    def ask(system, data, schema):
        assert (READING_FLOW in system) == (not legacy)
        return dict(orders=[], replacements=[])

    for legacy in (False, True):
        pages, _, _ = polish(PAGES, PLAN, ISSUES, ask, legacy_opening=legacy)
        assert pages == PAGES
