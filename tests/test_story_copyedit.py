import pytest

from sdd.design_study.story_copyedit import copyedit


FIRST = "그림은 요청이 등록되는 과정을 보여 줍니다."
SECOND = "다음 그림은 요청이 제출되는 과정을 보여 줍니다."
FIXED = ("**그림은 강조 표시입니다.**\n\n"
         "```mermaid\nflowchart LR\n\n  A[그림은 등록] --> B[제출]\n```\n\n"
         "~~~text\n그림은 코드 안에도 있습니다.\n~~~\n\n"
         "| 단계 | 설명 |\n| --- | --- |\n| 등록 | 그림은 등록 순서입니다. |\n\n"
         "- 그림은 목록에 있습니다.")
PAGE = (f"# 요청\n\n## 등록\n\n{FIRST}\n\n{FIXED}\n\n등록이 끝났습니다.\n\n"
        f"## 제출\n\n{SECOND}\n")


def _edit(line, text):
    return dict(id=str(PAGE.splitlines().index(line)), text=text)


def test_copyedit_edits_one_line_without_touching_fixed_content():
    feedback = ["등록과 제출의 차이를 설명하세요."]
    replacement = "등록한 요청을 실행 중에만 제출합니다."

    def ask(system, payload, schema):
        candidates = {str(i): line for i, line in enumerate(PAGE.splitlines()) if line in (FIRST, SECOND)}
        assert payload == dict(article=PAGE, candidates=candidates, feedback=feedback)
        return dict(changes=[_edit(SECOND, replacement)])

    assert copyedit(PAGE, feedback, ask) == PAGE.replace(SECOND, replacement)


def test_redundant_lead_can_be_removed_without_removing_the_figure():
    result = copyedit(PAGE, [], lambda *_: dict(changes=[_edit(FIRST, "")]))
    assert FIRST not in result and FIXED in result and SECOND in result
    assert "등록이 끝났습니다." in result


@pytest.mark.parametrize("count", [0, 1])
def test_only_repeated_prose_triggers_a_call(count):
    page = PAGE.replace(SECOND, "제출합니다.")
    if not count:
        page = page.replace(FIRST, "등록합니다.")
    assert copyedit(page, [], lambda *_: pytest.fail("unexpected CLI call")) == page


@pytest.mark.parametrize("changes", [
    [],
    [_edit(FIRST, "등록합니다."), _edit(FIRST, "등록했습니다.")],
    [_edit(FIRST, "이 그림은 등록을 설명합니다.")],
    [_edit(SECOND, "## 새 제목")],
    [_edit(SECOND, "제출합니다.\n\n## 새 절")],
    [_edit(SECOND, "<b>제출</b>")],
    [_edit(SECOND, "")],  # The only paragraph in the second section.
    [_edit(FIRST, "등록합니다."), _edit("그림은 코드 안에도 있습니다.", "코드를 바꿉니다.")],
])
def test_invalid_or_incomplete_edits_are_rejected(changes):
    with pytest.raises(ValueError):
        copyedit(PAGE, [], lambda *_: dict(changes=changes))


def test_polish_checks_modified_chapter_against_approved_text(monkeypatch, tmp_path):
    from types import SimpleNamespace as NS
    from sdd.design_study import replan
    from sdd.design_study.story_copyedit import polish

    seen = []

    def archived(agent, directory, verify):
        def ask(system, payload, schema):
            seen.append((agent, verify))
            if agent == "author":
                assert payload["article"] == PAGE
                if len(seen) == 3:
                    assert payload["feedback"] == ["범위"]
                return dict(changes=[_edit(FIRST, "조건을 확인합니다.")])
            assert payload["original"] == PAGE and "조건을 확인합니다." in payload["edited"]
            return dict(issues=["범위"] if len(seen) == 2 else [], rationale="대조")
        return ask

    monkeypatch.setattr(replan, "archived", archived)
    result = polish(NS(stories=tmp_path, verify=True), NS(agent="author"), NS(agent="reviewer"), "a.md", PAGE)
    assert result == PAGE.replace(FIRST, "조건을 확인합니다.")
    assert seen == [("author", True), ("reviewer", True)] * 2
