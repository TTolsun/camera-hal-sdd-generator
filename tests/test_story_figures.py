import pytest

from sdd.design_study.story_figures import repair_figures


OLD = '```mermaid\nflowchart TB\n  v1["센서"]\n  v2["링크"]\n  v1 -->|"참조"| v2\n```'
NEW = OLD.replace("링크", "엔티티")
PAGE = f"# 개요\n\n{OLD}\n\n## 센서\n\n센서는 엔티티를 참조합니다.\n\n{OLD}\n\n## 링크\n\n{OLD}\n"
ISSUE = "센서 그림 검토 필요. 링크와 엔티티를 구별하세요."
FIGURE = dict(heading="센서", nodes=["센서", "엔티티"], edges=[dict(start=1, end=2, label="참조")])


def test_changes_only_flagged_diagram_even_with_identical_others():
    def ask(system, payload, schema):
        assert list(payload["targets"]) == ["센서"]
        assert "센서는 엔티티를 참조합니다." in payload["targets"]["센서"]["section"]
        return dict(figures=[FIGURE])

    result = repair_figures(PAGE, ["본문 보완", ISSUE], 2, ask)
    assert result == PAGE.replace(OLD + "\n\n## 링크", NEW + "\n\n## 링크")
    assert repair_figures(PAGE, ["본문 보완"], 2, None) == PAGE


def test_repair_preamble_and_section_in_reverse_response_order():
    result = repair_figures(PAGE, [ISSUE, "개요 그림 검토 필요. 관계 오류"], 2,
                            lambda *_: dict(figures=[FIGURE, dict(FIGURE, heading="개요")]))
    assert result == PAGE.replace(OLD, NEW, 2)


@pytest.mark.parametrize("page", [
    PAGE.replace(OLD, ""),
    PAGE.replace("## 센서", "## 없는 절"),
    PAGE.replace("## 링크", "## 센서"),
    PAGE.replace("flowchart TB", "sequenceDiagram"),
    PAGE.replace(OLD, OLD + "\n\n" + OLD),
])
def test_rejects_missing_or_ambiguous_original_before_asking(page):
    with pytest.raises(ValueError):
        repair_figures(page, [ISSUE], 2, None)


@pytest.mark.parametrize("change", [
    dict(heading="링크"),
    dict(nodes=["센서", "링크"]),
    dict(nodes=["센서", "엔티티", "링크"]),
    dict(nodes=["센서", "<script>"]),
    dict(edges=[dict(start=1, end=3, label="참조")]),
])
def test_rejects_unreviewed_unchanged_over_limit_and_unsafe_diagrams(change):
    with pytest.raises(ValueError):
        repair_figures(PAGE, [ISSUE], 2, lambda *_: dict(figures=[dict(FIGURE, **change)]))
