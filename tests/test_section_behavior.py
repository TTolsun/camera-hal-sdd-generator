import pytest

from sdd.auto_views import _contexts, _check_timeline, diagrams
from sdd.behavior_review import validate
from sdd.figure_preflight import topology
from sdd.figure_repair import review_text


GRAPH = 'flowchart TB\n  v1["hold"]\n  v2["release"]\n  v1 -->|"done"| v2'
SECTION = f"## Request\n\nBuffer.\n\n```mermaid\n{GRAPH}\n```\n"
ARTICLE = "# Contract\nShared.\n" + SECTION + SECTION.replace("Request", "Cancel")


def test_sibling_and_shared_dependencies():
    rows = {key: {"policy": 5} for key in diagrams(ARTICLE, 2)}
    def fingerprints(article):
        return _contexts(article, {"a.cpp": "code"}, rows)
    before = fingerprints(ARTICLE)
    after = fingerprints(ARTICLE.replace("Cancel", "Error"))
    assert before["figure_1"] == after["figure_1"]
    assert before["figure_2"] != after["figure_2"]
    shared = fingerprints(ARTICLE.replace("Shared", "Other"))
    assert all(before[k] != shared[k] for k in before)
    assert "Cancel" not in review_text(ARTICLE, "figure_1", rows)
    assert review_text(ARTICLE, "figure_1", {"figure_1": {}}) == ARTICLE


@pytest.mark.parametrize("change", [
    {"check": "check_2"}, {"refs": ["v2>v1"]}, {"refs": ["v1", "v1"]}, {"exception": " "}
])
def test_reject_broken_rule(change):
    rule = dict(check="check_1", refs=["v1>v2"], actor="worker", when="done",
                outcome="release", exception="cancel")
    row = dict(checks=["release"], terminals={"v2": "done"}, rules=[rule])
    validate(row, topology(GRAPH))
    rule.update(change)
    with pytest.raises(ValueError):
        validate(row, topology(GRAPH))


def test_reverse_release():
    with pytest.raises(ValueError, match="Timeline"):
        _check_timeline([dict(items=[dict(refs=k)]) for k in ("v2", "v1")], ["v1", "v2", "v1>v2"])


@pytest.mark.parametrize("mutation", ["order", "exception", "return", "quote", "duplicate"])
def test_contract_mutations(mutation):
    from sdd.behavior_review import check_contracts, needs_routes
    graph = GRAPH + '\n  v3["report"]\n  v1 -->|"failure"| v3'
    rule = dict(id="finish", actor="owner", when="done", outcome="release", path="a.cpp",
                quote="release();", refs=["v2", "v1>v3"], required_labels={"v2": "release", "v1>v3": "failure"},
                relations=[["v2", "unknown", "v3"]])
    claims = [rule]
    sources = {"a.cpp": "release();"}
    check_contracts({"task": claims}, {"task": graph}, sources)
    assert needs_routes({"contracts": claims})
    if mutation == "order":
        graph += '\n  v2 -->|"then"| v3'
    elif mutation == "exception":
        graph = graph.replace("failure", "success")
    elif mutation == "return":
        graph = graph.replace("release", "retain")
    elif mutation == "quote":
        sources["a.cpp"] = "retain();"
    else:
        claims.append(rule)
    with pytest.raises(ValueError):
        check_contracts({"task": claims}, {"task": graph}, sources)


def test_design_edits_preserve_graph_and_unrelated_text(tmp_path):
    from sdd.figure_repair import amend_prose
    defects = [dict(kind="prose", quote="Shared.", reason="Clarify lifetime")]
    def ask(*args):
        return {"edit_0": "Keep the buffer alive."}
    updated = amend_prose(ARTICLE, defects, {}, tmp_path, ask)
    assert updated == ARTICLE.replace("Shared.", "Keep the buffer alive.")
    defects[0]["quote"] = "Buffer."
    with pytest.raises(ValueError, match="Ambiguous"):
        amend_prose(ARTICLE, defects, {}, tmp_path, ask)


def test_retired_edge_keeps_verified_claim_and_original_record():
    from sdd.behavior_review import active_rules
    graph = topology(GRAPH)
    rule = dict(check="check_1", refs=["v1", "v2>v1"], actor="owner", when="cancel",
                outcome="return once", exception="no automatic retry")
    updated, = active_rules([rule], graph, {"v2>v1": {"v1"}})
    assert updated == dict(rule, refs=["v1"])
    assert rule["refs"] == ["v1", "v2>v1"]
    with pytest.raises(ValueError, match="edited endpoint"):
        active_rules([rule], graph, {"v2>v1": {"v2"}})
    with pytest.raises(ValueError, match="edited endpoint"):
        active_rules([dict(rule, refs=["v2>v1"])], graph, {"v2>v1": {"v1"}})
    with pytest.raises(ValueError, match="invalid behavior"):
        validate(dict(checks=["return"], terminals={"v2": "done"},
                      rules=active_rules([rule], graph, {})), graph)


def test_independent_entry_does_not_serialize_sibling():
    from sdd.figure_repair import allow_independent_entry, apply_edits, proposal
    article = "# Contract\n" + SECTION
    args = proposal(article, "figure_1", ["independent caller"], {"a.cpp": "hold()"})
    assert "independent" not in allow_independent_entry(args, 2)[2]["required"]
    assert "independent" in allow_independent_entry(args, 3)[2]["required"]
    changes = dict(labels=[], additions=[], prose=[],
                   independent=[dict(action="worker", target="v2", condition="finished")])
    edited = apply_edits(article, "figure_1", changes)
    graph = topology(diagrams(edited, 3)["figure_1"])
    assert graph["entries"] == ["v1", "v3"]
    assert graph["joins"] == ["v2"]
    assert set(graph["edges"]) == {"v1>v2", "v3>v2"}
    with pytest.raises(ValueError, match="limit"):
        diagrams(edited, 2)
    changes["independent"][0]["target"] = "v9"
    with pytest.raises(ValueError, match="target"):
        apply_edits(article, "figure_1", changes)
