import pytest

from sdd.design_study.camera_writing import CAMERA_WRITING
from sdd.design_study.story_review import review_chapter


FIRST = "## Problem\n\nA.\n\n"
SECOND = "## Choice\n\nB.\n\n```text\n## Not a section\n```\n"
ORIGINAL = "# Chapter\n\n" + FIRST + SECOND
REVISED = "# Chapter\n\nIntro\n\n" + SECOND + FIRST


def verdict():
    return dict(sections=[dict(heading="Choice", visual="shown", reason="Sequence"),
                          dict(heading="Problem", visual="omitted", reason="One condition")],
                issues=[], rationale="Both outcomes explained")


def test_review_uses_verified_original_and_new_order():
    def ask(system, payload, schema):
        assert CAMERA_WRITING in system
        assert payload == dict(original=ORIGINAL, rewritten=REVISED, context={"role": "app"},
                               headings=["Choice", "Problem"])
        return verdict()

    assert review_chapter(ORIGINAL, REVISED, {"role": "app"}, ask) == []


@pytest.mark.parametrize("visual", ["missing", "uncertain"])
def test_unresolved_visual_prevents_approval(visual):
    result = verdict()
    result["sections"][1].update(visual=visual, reason="Missing branch")
    result["issues"].append("New guarantee")
    assert review_chapter(ORIGINAL, REVISED, {}, lambda *_: result) == [
        "New guarantee", "Problem 그림 검토 필요. Missing branch"]


@pytest.mark.parametrize("change", [{"reason": " "}, {"heading": "Problem"}, {"visual": "unknown"}])
def test_missing_or_duplicate_section_verdict_fails_closed(change):
    result = verdict()
    result["sections"][0].update(change)
    with pytest.raises(ValueError):
        review_chapter(ORIGINAL, REVISED, {}, lambda *_: result)


@pytest.mark.parametrize("bad", ["# Chapter\n", "# Chapter\n" + FIRST])
def test_missing_section_rejected_before_call(bad):
    with pytest.raises(ValueError):
        review_chapter(ORIGINAL, bad, {}, None)


def test_overview_includes_intro_diagram_and_table_section():
    page = "# Map\n\nIntro\n\n```mermaid\nflowchart TB\n A-->B\n```\n\n## Problem\n\n| A |\n|---|\n| B |"

    def ask(system, payload, schema):
        assert payload["headings"] == ["Map", "Problem"]
        result = verdict()
        result["sections"][0]["heading"] = "Map"
        return result

    assert review_chapter(page, page.replace("Intro", "Rewritten"), {}, ask) == []


@pytest.mark.parametrize("term,live,accepted", [
    ("Preview를 확인합니다.", True, True),
    ("PreviewView를 확인합니다.", True, False),
    ("화면에 표시할 영상입니다.", True, False),
    ("문서 미리보기입니다.", False, True),
])
def test_camera_preference_depends_on_scope_and_preserves_identifier(term, live, accepted):
    result = dict(verdict(), live_preview=live)

    def ask(system, payload, schema):
        assert "live_preview" in schema["required"]
        return result

    issues = review_chapter(ORIGINAL + "미리보기", REVISED + term, {}, ask)
    assert (not issues) == accepted
