from copy import deepcopy

import pytest

from sdd import behavior_model as model
from sdd.auto_views import diagrams, generate, FigureRejection, _contexts
from sdd.behavior_review import audit, definitions
from sdd.figure_repair import prepare
from sdd.process_views import render_view
from sdd.state_io import read_json


SOURCES = {"core": "publish();\nacquire();\nreturn_slot();\nobserve();"}
TEMPLATE = "# Operations\n\n## Return\n\n<!-- behavior:one -->\n"


def scenario():
    events = [dict(id=key, actor=actor, instance=instance, when="Once ready,",
                   outcome=f"{key}().", exception="Failure can interrupt execution.",
                   path="core", quote=f"{key}();")
              for key, actor, instance in [("publish", "producer", "A"), ("acquire", "worker", "B"),
                                           ("observe", "producer", "A"), ("return_slot", "worker", "B")]]
    return dict(id="one", language="en", forks={"publish": "all"}, question="Who returns the slot?", events=events,
                scope="One pending operation.", flow="Both branches may proceed.",
                exceptions="No completion guarantee.", checks=["Do not serialize the observer."],
                edges=[["publish", "acquire", "ready"], ["publish", "observe", "independent"],
                       ["acquire", "return_slot", "done"]],
                relations=[["publish", "before", "return_slot"], ["observe", "parallel", "acquire"],
                           ["observe", "unknown", "return_slot"]],
                terminals=dict(observe="caller", return_slot="free"),
                traces=dict(slot=dict(kind="owner", initial="pool", final="pool",
                                      steps=[["acquire", "pool", "worker"], ["return_slot", "worker", "pool"]])))


def compile_one():
    return model.compile_article(TEMPLATE, dict(version=1, sections=[scenario()]), SOURCES, 4)


@pytest.mark.parametrize("bad,match", [
    (lambda s: s["edges"].append(["return_slot", "publish", "again"]), "Cyclic"),
    (lambda s: s["edges"].append(["observe", "acquire", "made up"]), "False order"),
    (lambda s: s["edges"].append(["observe", "return_slot", "made up"]), "False order"),
    (lambda s: s["edges"].pop(), "Missing precedence"),
    (lambda s: s["events"][0].update(exception=" "), "nonempty"),
    (lambda s: s["events"][1].update(quote="absent();"), "Unverified source"),
    (lambda s: s["events"][1].update(id="publish"), "Duplicate event"),
    (lambda s: s["terminals"].pop("observe"), "terminals"),
    (lambda s: s["traces"]["slot"]["steps"].pop(), "Unresolved final"),
    (lambda s: s["traces"]["slot"]["steps"][1].__setitem__(1, "observer"), "Incorrect prior"),
    (lambda s: s["traces"]["slot"]["steps"][1].__setitem__(0, "observe"), "Unordered"),
])
def test_fault_injection(bad, match):
    spec = scenario()
    bad(spec)
    with pytest.raises(ValueError, match=match):
        model.project(spec, SOURCES, 4)


def test_bind_rejects_prose_and_route_drift():
    text, rows = compile_one()
    manifest = dict(behavior_template=TEMPLATE, behavior_model=dict(version=1, sections=[scenario()]))
    assert model.bind(text, manifest, SOURCES, 4) == rows
    for changed in (text.replace("worker → pool", "worker → user", 1),
                    text.replace('|"done"|', '|"early"|')):
        with pytest.raises(ValueError, match="projection"):
            model.bind(changed, manifest, SOURCES, 4)
    with pytest.raises(ValueError, match="node limit"):
        model.bind(text, manifest, SOURCES, 3)


def verdict(row):
    return dict(coverage={f"check_{i+1}": dict(prose="met", graph="met")
                          for i in range(len(row["checks"]))}, findings=[], notes=["style"])


def test_new_counterexample_blocks_without_moving_goalposts():
    _, rows = compile_one()
    row = rows["figure_1"]
    payload = dict(behavior=deepcopy(rows), sources=SOURCES, freeze_checks=True)
    response = verdict(row)
    issue = dict(row["rules"][0], check="new", path="core", quote="observe();",
                 kind="false_claim", counterexample="observer may run before worker")
    response["findings"].append(issue)
    for _ in range(2):
        result = audit(payload, {"figure_1": response})
        assert result["blocked"]
        payload["behavior"] = definitions(result["findings"])
        assert payload["behavior"]["figure_1"] == dict(row, counterexamples=[issue])
    assert not audit(payload, {"figure_1": verdict(row)})["blocked"]
    issue["quote"] = "missing"
    assert audit(payload, {"figure_1": response})["blocked"]
    response["coverage"].pop("check_1")
    with pytest.raises(ValueError, match="coverage"):
        audit(payload, {"figure_1": response})


@pytest.mark.parametrize("reject", [False, True])
def test_end_to_end_model_projection_and_no_layout_reroll(tmp_path, reject):
    text, rows = compile_one()
    def source(role, folder, name, system, payload, schema):
        assert payload["freeze_checks"] and payload["behavior"] == rows
        return {"figure_1": verdict(rows["figure_1"])}
    downstream = dict(review_policy=5, baseline=rows, freeze_checks=True)
    text, requirements = prepare(text, SOURCES, 4, tmp_path, 3, source, diagrams, downstream=downstream)
    assert read_json(tmp_path/"obligations.json") == rows
    calls = []
    def call(role, folder, name):
        assert role != "writer"
        calls.append(role)
        item = dict(defects=[], reason="checked", replace_kind="")
        if role == "technical":
            item["coverage"] = dict.fromkeys(verdict(rows["figure_1"])["coverage"], "met")
            if reject:
                item["defects"] = ["wrong result"]
        return lambda *args: {"figure_1": item}
    def draw():
        return generate(text, SOURCES, 4, tmp_path, 4, call, lambda svg: None, requirements=requirements)
    if reject:
        with pytest.raises(FigureRejection):
            draw()
    else:
        view, = draw()
        svg = render_view(diagrams(text, 4)["figure_1"], view)
        for value in ("worker → pool", "pool → worker", "independent"):
            assert value in svg and value in text
    assert sorted(calls) == ["final", "reader", "technical"]


def test_fork_join_scope_and_both_branches_are_visible():
    spec = scenario()
    spec["edges"].append(["observe", "return_slot", "observer finished"])
    spec["relations"].remove(["observe", "unknown", "return_slot"])
    spec["terminals"].pop("observe")
    with pytest.raises(ValueError, match="fork and join"):
        model.project(spec, SOURCES, 4)
    spec["joins"] = {"return_slot": "all"}
    text, _, candidate = model.project(spec, SOURCES, 4)
    assert "After all incoming events" in text
    assert "All paths proceed" in candidate["captions"]["v1"]["detail"]
    assert spec["scope"] in candidate["summary"]
    spec["forks"]["publish"] = "one"
    with pytest.raises(ValueError, match="fork and join"):
        model.project(spec, SOURCES, 4)


def test_each_instance_is_local_and_shared_inputs_invalidate_both():
    first = scenario()
    second = dict(scenario(), id="two")
    template = TEMPLATE + "\n## Another\n\n<!-- behavior:two -->\n"
    def contexts():
        text, rows = model.compile_article(template, dict(version=1, sections=[first, second]), SOURCES, 4)
        return _contexts(text, SOURCES, {k: dict(v, policy=5) for k, v in rows.items()})
    before = contexts()
    second["events"][2]["instance"] = "C"
    after = contexts()
    assert [k for k in before if after[k] != before[k]] == ["figure_2"]
    template = "Changed assumption\n" + template
    assert all(contexts()[k] != after[k] for k in after)


def test_rejection_cannot_be_repaired_by_changing_model_prose(tmp_path):
    text, rows = compile_one()
    def source(role, folder, name, system, payload, schema):
        assert role == "technical"
        item = verdict(rows["figure_1"])
        item["findings"] = [dict(rows["figure_1"]["rules"][0], check="new", path="core",
                                 quote="observe();", counterexample="new fact", kind="conflict")]
        return {"figure_1": item}
    with pytest.raises(ValueError, match="correct the behavior model"):
        prepare(text, SOURCES, 4, tmp_path, 3, source, diagrams,
                downstream=dict(review_policy=5, baseline=rows, freeze_checks=True))
    assert read_json(tmp_path/"source-status.json")["blocked"]
    assert read_json(tmp_path/"obligations.json") == rows
    assert not (tmp_path/"repairs").exists()

@pytest.mark.parametrize("remove", [
    lambda s: s["checks"].clear(),
    lambda s: s["relations"].pop(),
    lambda s: s["events"].pop(),
    lambda s: s["traces"].clear(),
])
def test_revision_cannot_silently_lose_obligations(remove):
    previous = dict(version=1, sections=[scenario()])
    current = deepcopy(previous)
    current["sections"][0]["scope"] += " Additional context."
    model.check_revision(previous, current)
    remove(current["sections"][0])
    with pytest.raises(ValueError, match="fresh baseline"):
        model.check_revision(previous, current)


def test_unrecognized_constraint_cannot_be_ignored():
    with pytest.raises(ValueError, match="unknown"):
        model.project(dict(scenario(), trace={}), SOURCES, 4)
