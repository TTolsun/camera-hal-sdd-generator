from copy import deepcopy

import pytest

from sdd import behavior_model, compact_views
from sdd.auto_views import _contexts, _local_sources
from sdd.figure_repair import review_text
from test_compact_views import example, projection, SOURCES, render_view


def structured():
    spec = example("state")
    spec["dependencies"] = ["source"]
    spec["visual_checks"] = [dict(focus="실패 처리", require=["실패", "중단"])]
    spec["visual"]["facts"] = {"condition_1": dict(when="실패", effect="중단",
                                                  path="source", quote="wait();")}
    spec["visual"]["notes"] = ["실패 → 중단"]
    return spec


def test_facts_are_projected_and_visible():
    spec = structured()
    graph, view = projection(spec)
    assert view["rows"][0]["changes"] == ["item · A → B"]
    svg = render_view(graph, view)
    assert "실패 → 중단" in svg and "item · A → B" in svg
    body, _, _ = behavior_model.project(spec, SOURCES, 4)
    assert "<details>" in body and "source · wait();" in body


@pytest.mark.parametrize("damage", [
    lambda s: s.update(traces={}),
    lambda s: s.update(dependencies=["unrelated"]),
    lambda s: s["traces"]["item"].update(initial="B"),
    lambda s: s["visual"]["facts"]["condition_1"].update(quote="made_up()"),
    lambda s: s["visual"]["facts"]["condition_1"].update(effect="계속"),
    lambda s: s["visual"]["facts"].clear(),
    lambda s: s["visual"].update(notes=["실패 → 계속"]),
])
def test_incomplete_or_changed_conditions_rejected(damage):
    spec = structured()
    damage(spec)
    with pytest.raises(ValueError):
        projection(spec)


def test_review_scope_follows_declared_dependencies():
    body, row, _ = behavior_model.project(structured(), SOURCES, 4)
    article = "# Guide\n\nIntro\n\n## One\n\n" + body + "\n\n## Next\n\nEnd"
    key = "figure_1"
    requirements = {key:dict(row, policy=5)}
    assert _local_sources(dict(SOURCES, other="abc"), row) == SOURCES
    assert "Intro" not in review_text(article, key, requirements)
    def context(text, sources):
        return _contexts(text, sources, requirements)[key]
    baseline = context(article, SOURCES)
    assert context(article.replace("Intro", "New").replace("End", "Changed"), dict(SOURCES, other="new")) == baseline
    assert context(article.replace("One", "Changed"), SOURCES) != baseline
    assert context(article, dict(source="other")) != baseline
    assert _local_sources(dict(source="a", other="b"), {}) == dict(source="a", other="b")


def test_condition_field_selection_preserves_source_path():
    spec = structured()
    fields = compact_views._editable(spec, spec["visual"], [["notes", 0]])
    assert list(fields.values()) == [["facts", "condition_1", k] for k in ("when","effect","path","quote")]


def test_reuse_projection_requires_unchanged_evidence_and_semantics():
    original = structured()
    old = dict(behavior_model=dict(sections=[original]), evidence_sha={"source": "abc"})
    for changed in ("other", "source", "checks"):
        entry = deepcopy(original)
        del entry["visual"]
        if changed == "checks":
            entry["checks"] = ["changed"]
        manifest = dict(evidence_sha={"other": "new", "source": "new" if changed == "source" else "abc"})
        pending = behavior_model.carry(dict(sections=[entry]), old, manifest)
        assert bool(pending["sections"]) == (changed != "other")
        assert ("visual" in entry) == (changed == "other")
