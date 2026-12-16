import pytest

from sdd.design_study.camera_writing import CAMERA_WRITING
from sdd.design_study.story_chapter import rewrite_chapter


FIGURE = "```mermaid\nflowchart LR\n\n  A[등록] --> B[제출]\n```"
TABLE = "| 단계 | 조건 |\n| --- | --- |\n| 제출 | 실행 중 |"
FIRST = "## 요청 제출\n\n요청을 제출합니다.\n\n" + FIGURE + "\n\n실행 중이어야 합니다."
SECOND = "## 요청 등록\n\n요청을 등록합니다."
PAGE = f"# 요청 처리\n\n{FIRST}\n\n{SECOND}\n"


def _section(key, *slots):
    return dict(id=key, slots=[[text] for text in slots])


def test_rewrite_moves_whole_sections_and_preserves_figures():
    def ask(system, payload, schema):
        assert CAMERA_WRITING in system
        assert payload["context"] == {"feedback": "등록을 먼저 설명하세요."}
        assert payload["sections"]["1"]["blocks"][1] == {"fixed": FIGURE}
        return dict(sections=[_section("2", "먼저 요청을 등록합니다."),
                              _section("1", "등록만으로 제출되지는 않습니다.", "실행 중에만 제출합니다.")])

    result = rewrite_chapter(PAGE, {"feedback": "등록을 먼저 설명하세요."}, ask)
    assert result == ("# 요청 처리\n\n## 요청 등록\n\n먼저 요청을 등록합니다.\n\n"
                      f"## 요청 제출\n\n등록만으로 제출되지는 않습니다.\n\n{FIGURE}\n\n실행 중에만 제출합니다.\n")


def test_rewrite_index_keeps_structural_blocks():
    code = "~~~\n## 제목처럼 보이는 코드\n~~~"
    page = f"# 개요\n\npipes_ 벡터를 지웁니다.\n\n{code}\n\n## 조건\n\n{TABLE}\n\n### 목록\n\n- 등록\n- 제출\n"
    response = [_section("intro", "pipes_ 벡터를 제거합니다."), _section("1")]
    assert rewrite_chapter(page, {}, lambda *_: dict(sections=response)) == page.replace("지웁니다", "제거합니다")
    with pytest.raises(ValueError):
        rewrite_chapter(page, {}, lambda *_: dict(sections=response[::-1]))


@pytest.mark.parametrize("bad", [
    _section("1", "다른 절과 같은 번호입니다."),
    _section("2", "요청을 등록합니다."),
    _section("2", "요청을등록합니다."),
    _section("2", "## 새 절"),
    _section("2", "<b>등록</b>"),
    _section("2", "하나", "둘"),
    _section("2"),
])
def test_rejects_incomplete_rewrite_or_structure_change(bad):
    with pytest.raises(ValueError):
        rewrite_chapter(PAGE, {}, lambda *_: dict(sections=[_section("1", "변경합니다.", "제출합니다."), bad]))


def test_enforce_selected_reading_order():
    response = [_section("1", "도입", "결론"), _section("2", "원인")]
    with pytest.raises(ValueError, match="편집 순서"):
        rewrite_chapter(PAGE, {"reading_order": {"order": [2, 1]}}, lambda *_: dict(sections=response))


def test_bounded_repair_maps_required_prose_keys_around_fixed_diagrams():
    def ask(system, payload, schema):
        assert list(payload["keys_in_reading_order"]) == ["2", "1"]
        return dict(section_2_block_1=["등록을 요청합니다."], section_1_block_1=["제출을 시작합니다."],
                    section_1_block_3=["실행 중인지 확인합니다."])

    result = rewrite_chapter(PAGE, {"reading_order": {"order": [2, 1]}, "repair": True}, ask)
    assert result.index("등록을 요청") < result.index("제출을 시작") < result.index(FIGURE) < result.index("실행 중인지")
