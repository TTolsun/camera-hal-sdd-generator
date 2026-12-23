import threading

import pytest
from jsonschema import Draft202012Validator

from sdd import behavior_review as behavior
from sdd.auto_views import diagrams
from sdd.figure_repair import prepare
from sdd.state_io import read_json

BASE = dict(scope="caller", flow="wait", exceptions="not started",
            terminals={"v2":"complete"}, checks=["join first"])
GRAPH = 'flowchart TB\n  v1["request"]\n  v2["end"]\n  v1 -->|"wait"| v2'
ARTICLE = '## Work\n\nWait.\n\n```mermaid\n'+GRAPH+'\n```\n'
ISSUE = dict(check="check_1", refs=["v1>v2"], actor="caller", when="after exit",
             outcome="join", exception="not started", counterexample="early return",
             path="a.cpp", quote="wait();")


def response(issue=None):
    return dict(coverage={"check_1":dict(prose="met", graph="defect" if issue and issue["check"]!="new" else "met")},
                findings=[] if not issue else [issue], notes=["style"])


def test_advisory_notes_cannot_change_definitions():
    payload = dict(behavior={"a":BASE}, sources={"a.cpp":"wait();"})
    result = behavior.audit(payload, {"a":response()})
    assert not result["blocked"] and not result["revisions"]
    assert behavior.definitions(result["findings"]) == payload["behavior"]


def test_verified_counterexample_is_append_only():
    payload = dict(behavior={"a":BASE}, sources={"a.cpp":"wait();"})
    new = dict(ISSUE, check="new")
    result = behavior.audit(payload, {"a":response(new)})
    assert len(result["findings"]["a"]["checks"]) == 2
    assert result["findings"]["a"]["rules"][0]["check"] == "check_2"
    assert result["blocked"] and BASE["checks"] == ["join first"]
    bad = behavior.audit(payload, {"a":response(dict(new, quote="wrong"))})
    assert bad["blocked"] and not bad["revisions"] and not bad["findings"]["a"]["blockers"]
    assert behavior.definitions(bad["findings"]) == payload["behavior"]


def test_failed_check_requires_a_counterexample():
    with pytest.raises(ValueError, match="Missing counterexample"):
        behavior.audit(dict(behavior={"a":BASE}), {"a":dict(response(ISSUE), findings=[])})


def test_shared_behavior_parallel_repair_and_frozen_recheck(tmp_path):
    barrier = threading.Barrier(2, timeout=4)
    baseline = {"figure_1":BASE, "figure_2":BASE}
    policy = dict(review_policy=3, baseline=baseline)

    def ask(role, folder, key, system, data, schema):
        if role == "writer":
            barrier.wait()
            rule, = data["behavior"]["rules"]
            assert rule["refs"] == ["v1>v2"]
            return dict(labels=[dict(key="v1>v2",text=rule["outcome"])], additions=[],
                        prose=[dict(before="Wait.",after="Wait and join.")])
        if "previous" in data:
            assert "article" not in data["previous"]
            assert data["article"].count("Wait and join.") == 2
            assert all(x["edges"]["v1>v2"] == "join" for x in data["graphs"].values())
        result = {k:response(None if "previous" in data else ISSUE) for k in data["graphs"]}
        Draft202012Validator(schema).validate(result)
        return result

    _, plans = prepare(ARTICLE+ARTICLE, {"a.cpp":"wait();"}, 2, tmp_path, 1, ask, diagrams,
                       downstream=policy, jobs=2)
    assert read_json(tmp_path/"behavior-initial.json") == baseline
    assert behavior.definitions(plans) == read_json(tmp_path/"repairs/1/behavior.json")
    assert plans["figure_2"]["checks"] == BASE["checks"]
    assert plans["figure_2"]["rules"][0]["outcome"] == "join"


def test_complementary_coverage_cannot_hide_missing_content():
    payload = dict(behavior={"a":BASE})
    item = response()
    pair = item["coverage"]["check_1"]
    pair["graph"] = "covered_elsewhere"
    assert not behavior.audit(payload, {"a":item})["blocked"]
    pair["prose"] = "covered_elsewhere"
    with pytest.raises(ValueError, match="Neither"):
        behavior.audit(payload, {"a":item})


@pytest.mark.parametrize("side", ["graph", "prose"])
def test_only_rejected_side_can_change(side):
    from sdd.figure_repair import proposal

    data = dict(graphs={"a":dict(nodes=["v1","v2"], edges=["v1>v2"])}, sources={"a.cpp":"wait();"})
    _, _, schema = behavior.request(data, {"a":BASE}, joint=True)
    item = response(dict(ISSUE, kind="conflict"))
    item["coverage"]["check_1"] = dict(dict(prose="met",graph="met"), **{side:"defect"})
    Draft202012Validator(schema).validate({"a":item})
    _, payload, edit = behavior.restrict_edits(proposal(ARTICLE,"figure_1",[],{}), item)
    assert payload["editable"] == [side]
    for name, spec in edit["properties"].items():
        assert (spec.get("maxItems") == 0) == ((name == "prose") != (side == "prose"))


def test_minor_and_query_do_not_hide_a_source_blocker():
    payload = dict(graphs={"a": dict(nodes=["v1","v2"], edges=["v1>v2"])},
                   sources={"a.cpp":"wait();"})
    _, data, schema = behavior.request(payload, {"a":dict(BASE, model=dict(uml={}))}, joint=True)
    notes = [dict(impact="question", reason="another case?"), dict(impact="spacing", reason="space")]
    for kind, level in [(None,None), ("required_gap","Major"), ("false_claim","Critical")]:
        value = {"a":dict(response(dict(ISSUE,kind=kind) if kind else None), notes=notes)}
        Draft202012Validator(schema).validate(value)
        result = behavior.audit(data, value)
        assert bool(result["blocked"]) == bool(kind)
        assert [r["severity"] for r in result["severity"]["a"]] == (
            ([level] if level else []) + ["Query","Minor"])
        if not kind:
            assert not result["revisions"]
