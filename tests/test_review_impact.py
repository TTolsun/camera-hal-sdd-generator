from types import SimpleNamespace

import pytest

from sdd import compact_views, review_impact
from sdd.auto_views import _review
from sdd.design_study.revision_review import final_review
from test_behavior_build import structured


@pytest.mark.parametrize("impact,level", [
    ("wording","Minor"), ("spacing","Minor"), ("question","Query"), ("repetition","Minor"),
    ("missing_contract","Major"), ("blocked_task","Major"), ("unreadable","Major"),
    ("false_behavior","Critical"), ("unsupported_claim","Critical"),
])
def test_design_decision_is_computed_from_impact(tmp_path, impact, level):
    def assess(prompt, payload, schema):
        assert payload["policy"]["levels"][impact] == level
        assert "passed" not in schema["properties"]
        return dict(defects=[dict(impact=impact, kind="figure", quote="claim", reason="observation")],
                    depth="depth", readability="reading", visuals="picture")
    verdict = final_review(SimpleNamespace(), tmp_path, "claim", [], replay=assess, views=[{"uml":{"type":"class"}}])
    assert verdict["passed"] == (level in ("Minor", "Query"))
    assert len(verdict["advisories"] if verdict["passed"] else verdict["defects"]) == 1


def test_incomplete_check_cannot_be_marked_cosmetic():
    def grade(prompt, payload, schema):
        return dict(a=dict(reason="details", defects=[dict(impact="spacing",reason="gap")],
                           replace_kind="",coverage=dict(check_1="missing")))
    with pytest.raises(ValueError, match="unmet check"):
        _review("technical", grade, {"a":dict(uml={"type":"activity"}, rows=[],compact=True)},
                {"a":{"requirements":{"checks":["must return"]}}}, "article", {})


def test_unknown_impact_and_unclassified_legacy_findings_fail_closed():
    with pytest.raises(ValueError):
        review_impact.blockers([dict(impact="cosmetic", reason="unverified")])
    assert review_impact.blockers(["original"]) == ["original"]
    mixed = [dict(impact="spacing", reason="padding"), dict(impact="missing_contract", reason="lifetime")]
    assert review_impact.blockers(mixed) == mixed[1:]


def test_wrapping_preserves_obligations_without_repair():
    spec = structured()
    spec["uml"] = {"type":"activity"}
    visual = spec["visual"]
    text = "실패 시 모든 요청을 보낸 호출자가 반환 시점까지 입력을 유지해야 하는 경우에는 즉시 처리 중단"
    assert len(text) > 52
    visual["notes"] = [text]
    compact_views.validate(spec, visual)
    assert not compact_views._repair_fields(spec, visual)
    assert list(review_impact.length_notes(visual))
    visual["notes"] = [text.replace("중단","재개")]
    with pytest.raises(ValueError, match="missing"):
        compact_views.validate(spec, visual)
    visual["notes"] = ["실패 " + "가나다라 " * 20 + "중단"]
    with pytest.raises(ValueError, match="two rendered lines"):
        compact_views.validate(spec, visual)
    assert compact_views._repair_fields(spec, visual) == {"field_0":["notes",0]}


@pytest.mark.parametrize("role", ["technical", "reader", "final"])
def test_advisories_do_not_enter_figure_repair(role):
    notes = [dict(impact=k, reason=k) for k in ("wording", "question")]
    def grade(prompt, payload, schema):
        row = dict(reason="ok", defects=notes, replace_kind="")
        if role == "technical":
            row["coverage"] = {"check_1": "met"}
        return {"a": row}
    verdict = _review(role, grade, {"a":dict(uml={"type":"activity"}, rows=[],compact=True)},
                      {"a":{"requirements":{"checks":["must return"]}}}, "article", {})
    assert not review_impact.blockers(verdict["a"]["defects"])


def test_chapter_advisories_do_not_change_task_or_trigger_repair(tmp_path, monkeypatch):
    from sdd.design_study import revision_review as rr
    def invoke(profile, out, role):
        def ask(system, data, schema):
            if role == "technical":
                assert "advisories" not in data["answers"]["task_1"]
                row = dict(task_1=dict(outcome="pass", resolved=True, file="a.cpp", reason="ok", revision=""))
            else:
                row = dict(solved=True, role="reader", answer="ok", basis="guide")
            return dict(row, advisories=[dict(impact="question",reason="scope?"),
                                         dict(impact="wording", reason="preference")])
        return ask
    monkeypatch.setattr(rr, "invoke", invoke)
    result = rr.review("guide", {"a.cpp":"source"}, ["task"], SimpleNamespace(reader=1,technical=2),
                       tmp_path, views=[dict(uml={"type":"activity"})])
    assert result["passed"] and not result["feedback"]
    assert set(result["advisories"]) == {"technical", "reader-1"}
