import pytest

from sdd.behavior_browser import _page_name

from sdd.reader_paths import STAGES, coverage, plan_paths
from sdd.reader_guides import (FIELDS, generate_cards, insert_guide, make_input,
                               render_routes, validate)
from sdd.reader_menu import plan_menu, project


def test_browser_matches_encoded_destination():
    assert _page_name("https://example.org/en/%EA%B0%9C%EC%9A%94%201.html#ok") == "개요 1.html"


def test_paths_are_separate_from_publication():
    raw = dict(chapters=[dict(slug=k, title=k, vendor="buy", developer="fix")
                         for k in ("alpha", "future")])
    answers = dict(paths={role: {stage: dict(goal=stage, chapter="future") for stage in stages}
                          for role, stages in STAGES.items()},
                   chapters={k: dict(vendor="First success", developer="Inspect worker",
                                     scene="Empty output", visual="State diagram")
                             for k in ("alpha", "future")})
    plan = plan_paths(raw, lambda *_: answers)
    assert plan["chapters"][0]["scene"] == "Empty output"
    assert "scene" not in raw["chapters"][0]

    def write(prompt, inputs, schema):
        assert inputs["book"]["future-vendors"]["goals"][0] == "product"
        return {key: dict(label=key, section="Integration" if key.endswith("-vendors") else "Design")
                for key in inputs["book"]}
    menu = plan_menu(plan, write, None)
    visible, _ = project(plan, menu, [dict(group="For Vendors", id="alpha-vendors")])
    assert len(visible) == 1
    assert not coverage(plan, ["alpha-vendors"])["vendor"]["product"]["published"]
    assert coverage(plan, ["future-vendors"])["vendor"]["product"]["published"]
    answers["chapters"]["alpha"]["vendor"] = "Inspect worker"
    with pytest.raises(ValueError, match="must differ"):
        plan_paths(raw, lambda *_: answers)
    del answers["paths"]["developer"]["change"]
    with pytest.raises(ValueError):
        plan_paths(raw, lambda *_: answers)


PAGE = "# Entry\n\n## Open {#open}\n\nCall `queue->push`."
GOAL = dict(vendor="first frame", developer="queue ownership", scene="no output")


@pytest.mark.parametrize("role", FIELDS)
def test_guide_is_bound_to_source_and_all_tasks(role):
    item = make_input(role, GOAL, PAGE)
    card = {k: "Explain " + k for k in FIELDS[role]}
    card.update(anchor="open", scene="First frame", entry="Inspect `queue->push`")
    result = generate_cards({"unit": item}, lambda *_: {"unit": card})
    guide = insert_guide(PAGE, item, result, "unit")
    assert "(#open)" in guide and guide.endswith(PAGE.split("\n\n")[1] + "\n\nCall `queue->push`.")
    with pytest.raises(ValueError, match="Stale"):
        insert_guide(PAGE + "changed", item, result, "unit")
    for field in FIELDS[role]:
        with pytest.raises(ValueError):
            validate(role, PAGE, {k: v for k, v in card.items() if k != field})
    for edit in (dict(entry="`other`"), dict(anchor="missing"), dict(scene="a | b"),
                 dict(scene="a\nb"), dict(scene="[link](url)")):
        with pytest.raises(ValueError):
            validate(role, PAGE, dict(card, **edit))


def test_routes_are_local_and_only_published():
    inputs = {role: dict(output=role+".md", role=role) for role in FIELDS}
    answers = {role: dict(title=role, lead="Start", questions={role: "What now?"})
               for role in FIELDS}
    assert render_routes(inputs, answers).count("#reader-guide)") == 2
    inputs["vendor"]["output"] = "../escape.md"
    with pytest.raises(ValueError, match="output"):
        render_routes(inputs, answers)
    answers["vendor"]["questions"]["future"] = "More?"
    with pytest.raises(ValueError, match="schema"):
        render_routes(inputs, answers)
