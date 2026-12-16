import json

import pytest

from sdd.design_study.volume_judge import judge


ONE, TWO = "chapter-01.md", "chapter-02.md"
STORY = "## Case\n\nA confirmed failure.\n"
BEFORE = {"index.md": "# Intro", ONE: "# Old\n\n## Why\n\nBefore.\n\n" + STORY, TWO: "# Second\n\n## H\n\nBody."}
AFTER = {"index.md": BEFORE["index.md"], TWO: BEFORE[TWO],
         ONE: "# New\n\n## Consequence\n\nA confirmed failure.\n\n## Why\n\nRevised."}
NAV = dict(pages=[dict(path=name[:-3] + ".html") for name in AFTER])
CASES = [dict(question="Why?", owner=ONE, story=STORY)]


@pytest.mark.parametrize("issues", [[], ["chapter-01.md missing prerequisite"]])
def test_final_reading_order_and_compact_comparison(issues):
    def ask(system, payload, schema):
        assert payload["articles"] == AFTER
        assert payload["cases"] == [dict(question="Why?", owner=ONE, headings=["Case"])]
        assert payload["before_revision"] == {ONE: ["# Old", "## Why", "Before.", "## Case", 5]}
        assert json.dumps(payload).count("A confirmed failure.") == 1
        return dict(coverage=[TWO, ONE], issues=issues, rationale="Checked")

    assert judge(BEFORE, AFTER, NAV, CASES, ask)["issues"] == issues


@pytest.mark.parametrize("order", [[ONE, TWO], [TWO], [TWO, TWO], ["index.md", TWO, ONE]])
def test_incomplete_or_unordered_review(order):
    with pytest.raises(ValueError):
        judge(BEFORE, AFTER, NAV, CASES, lambda *_: dict(coverage=order, issues=[], rationale="Checked"))


def test_mismatched_menu_and_case_fail_before_review():
    with pytest.raises(ValueError, match="목차"):
        judge(BEFORE, BEFORE, NAV, CASES, None)
    with pytest.raises(ValueError, match="사례"):
        judge(BEFORE, AFTER, NAV, [dict(CASES[0], owner=TWO)], None)
