from copy import deepcopy
from xml.etree import ElementTree

import pytest

from sdd import behavior_model, compact_views
from sdd.auto_views import _projected_view
from sdd.figure_preflight import diagrams
from sdd.process_views import render_view

SOURCES = {"source": "emit();\nwait();\nresume();"}


def example(kind):
    fork = kind in ("swimlane", "branch")
    actors = ["발신자", "수신자", "제삼자" if kind == "branch" else "발신자"]
    keys = ["emit", "wait", "resume"]
    events = [dict(id=k, actor=a, instance=k, when="준비", outcome="완료",
                   exception="실패 가능", path="source", quote=k+"();")
              for a, k in zip(actors, keys)]
    edges = [["emit", "wait", "ready"], ["emit" if fork else "wait", "resume", "done"]]
    visual = dict(title="전달 조건", summary="보내고 받기", notes=["실패하면 중단"],
                  events={k: dict(action=k, result="성공") for k in keys},
                  edges={a+">"+b:c for a,b,c in edges})
    trace = dict(kind="state" if kind=="state" else "lifetime", initial="A", final="B",
                 steps=[["emit", "A", "B"]])
    spec = dict(id="operation", question="동작", checks=["전달"], scope="한 건", flow="흐름",
                exceptions="조건", events=events, edges=edges, visual=visual,
                forks={"emit":"all"} if fork else {}, joins={},
                relations=[["wait", "unknown" if fork else "before", "resume"]],
                terminals={"resume":"완료", **({"wait":"종료"} if fork else {})},
                traces={"item":trace} if kind in ("timeline", "state") else {})
    return spec


def projection(spec):
    body, _, c = behavior_model.project(spec, SOURCES, 4)
    graph, = diagrams(body, 4).values()
    return graph, _projected_view(graph, c)


@pytest.mark.parametrize("kind", ["state","sequence","timeline","swimlane","branch"])
def test_automatic_view_preserves_graph(kind):
    spec = example(kind)
    graph, view = projection(spec)
    assert compact_views.select(spec) == view["kind"] == kind
    raw = render_view(graph, view)
    root = ElementTree.fromstring(raw)
    assert root.get("data-view") == kind
    assert len(root.findall(".//*[@data-refs]")) == 5
    assert spec["visual"]["notes"][0] in raw
    bad = deepcopy(view)
    bad["rows"][0]["routes"][0]["target"] = "v1"
    with pytest.raises(ValueError):
        render_view(graph, bad)
    bad = deepcopy(view)
    bad["rows"][0]["routes"].clear()
    with pytest.raises(ValueError):
        render_view(graph, bad)


@pytest.mark.parametrize("change", [
    lambda v:v["events"].pop("emit"),
    lambda v:v["edges"].clear(),
    lambda v:v.update(notes=[]),
    lambda v:v.update(notes=["중복", "중복"]),
    lambda v:v.update(title="어떻게 처리할까?"),
    lambda v:v.update(summary="이름" + chr(0x200c)),
    lambda v:v["events"]["emit"].update(action="x"*45),
])
def test_bad_compact_labels_block_output(change):
    spec = example("swimlane")
    change(spec["visual"])
    with pytest.raises(ValueError):
        projection(spec)


def test_compact_presentation_does_not_change_source_obligations():
    spec = example("swimlane")
    body, row, _ = behavior_model.project(spec, SOURCES, 4)
    del spec["visual"]
    original, old, _ = behavior_model.project(spec, SOURCES, 4)
    assert original == body
    assert row["checks"] == old["checks"] and row["rules"] == old["rules"]


def test_chapter_repair_targets_only_rejected_figure(tmp_path, monkeypatch):
    from sdd import behavior_draft
    from sdd.state_io import save

    first, second = example("sequence"), example("sequence")
    second["id"] = "another"
    first["events"][0]["outcome"] = "첫 전송"
    model = dict(sections=[first, second])
    save(tmp_path/"input.json", dict(manifest=dict(behavior_model=model)))
    defect = dict(kind="figure", quote="그림 첫 전송", reason="조건 누락")
    save(tmp_path/"design.json", dict(passed=False, defects=[defect]))
    calls = []

    def writer(config, dest, data, contract, prior, instruction, guidance_stage):
        calls.append((guidance_stage, data["feedback"]))
        return data["previous"]

    monkeypatch.setattr(behavior_draft, "_write", writer)
    compact_views.compose(model, SOURCES, __file__, tmp_path/"new", feedback=tmp_path)
    assert calls == [("그림", [defect])]
    assert not (tmp_path/"new"/"another").exists()
    second["question"] = "변경"
    with pytest.raises(ValueError, match="Mismatched"):
        compact_views.compose(model, SOURCES, __file__, tmp_path/"wrong", feedback=tmp_path)


def test_reviewed_terms_stay_in_their_own_notes():
    spec = example("state")
    spec["visual_checks"] = [dict(focus="실패", require=["false"]),
                             dict(focus="소유자", require=["Frame"])]
    spec["visual"]["notes"] = ["실패 시 false", "Frame 소유자는 그대로"]
    projection(spec)
    for bad in (["실패 시 false"], ["Frame", "false"], ["falsePositive", "Frame"]):
        spec["visual"]["notes"] = bad
        with pytest.raises(ValueError):
            projection(spec)


def test_bounded_repair_preserves_every_other_caption(tmp_path, monkeypatch):
    from sdd import behavior_draft

    spec = example("state")
    spec["visual_checks"] = [dict(focus="실패", require=["false"])]
    baseline = spec.pop("visual")
    baseline["notes"] = ["실패 시 false"]
    broken = deepcopy(baseline)
    broken["events"]["emit"]["result"] = "X"*40
    broken["notes"] = ["falsePositive"]
    calls = []

    def writer(config, dest, data, contract, prior, instruction, guidance_stage):
        assert "기술 검토가 지적한" not in instruction
        calls.append(contract)
        if len(calls) == 1:
            return broken
        assert set(contract["properties"]) == set(data["fields"])
        assert len(data["fields"]) == 2
        return {k: ("성공" if path[0] == "events" else "실패 시 false")
                for k, path in data["fields"].items()}

    monkeypatch.setattr(behavior_draft, "_write", writer)
    compact_views.compose(dict(sections=[spec]), SOURCES, __file__, tmp_path/"new")
    assert len(calls) == 2
    assert spec["visual"] == baseline
    assert broken["notes"] == ["falsePositive"]
    with pytest.raises(ValueError, match="Unexpected"):
        compact_views._patch(baseline, {}, {"bad": "replace"})


@pytest.mark.parametrize("bad", [[], {}, [{"focus": "실패", "require": []}]])
def test_invalid_visual_checks_fail_closed(bad):
    spec = example("state")
    spec["visual_checks"] = bad
    with pytest.raises(ValueError):
        projection(spec)


def test_rejected_note_repair_has_no_authority_to_rewrite_other_notes(tmp_path, monkeypatch):
    from sdd import behavior_draft
    from sdd.state_io import save

    spec = example("sequence")
    spec["visual"]["notes"].append("원래 조건")
    old = deepcopy(spec["visual"])
    model = dict(sections=[spec])
    save(tmp_path/"original-input.json", dict(behavior_model=model))
    save(tmp_path/"1"/"feedback-history.json", dict(figure_1=["두 번째 조건 수정"]))

    def writer(config, dest, data, contract, prior, instruction, guidance_stage):
        assert "기술 검토가 지적한" in instruction
        assert data["fields"] == {"field_0": ["notes", 1]}
        assert set(contract["properties"]) == {"field_0"}
        return {"field_0": "보완된 조건"}

    monkeypatch.setattr(behavior_draft, "_write", writer)
    compact_views.compose(model, SOURCES, __file__, tmp_path/"new", feedback=tmp_path/"1",
                          editable={"operation": [["notes", 1]]})
    old["notes"][1] = "보완된 조건"
    assert spec["visual"] == old


@pytest.mark.parametrize("path", [["notes", True], ["notes", -1], ["events", "emit", "actor"],
                                 ["edges", "fake"], ["checks"], [], None])
def test_repair_rejects_paths_outside_visible_captions(path):
    spec = example("sequence")
    with pytest.raises(ValueError, match="repair path"):
        compact_views._editable(spec, spec["visual"], [path])


def test_example_scope_survives_compaction():
    spec = example("state")
    spec["example_title"] = "실패 후 다시 보낸 예"
    with pytest.raises(ValueError, match="title"):
        projection(spec)
    spec["visual"]["title"] = spec["example_title"]
    projection(spec)
    spec["example_title"] = "X"*26
    with pytest.raises(ValueError, match="Invalid example title"):
        projection(spec)
