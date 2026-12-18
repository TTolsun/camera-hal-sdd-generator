import pytest

from sdd.design_study.retention import articles, memory


def test_prior_prose(tmp_path):
    with pytest.raises(ValueError):
        articles(tmp_path)
    (tmp_path / "a.md").write_text("# 1\n```abc```\n## 분석 기준 커밋\n123", encoding="utf8")
    def ask(system, payload, schema):
        assert payload == {"a.md": "# 1"}
        return {"a.md": dict(question="Q", checks=["A?"])}
    assert memory(tmp_path, tmp_path, ask, lambda *a: None, 512)["a.md"]["checks"] == ["A?"]
    with pytest.raises(ValueError):
        memory(tmp_path, tmp_path, ask, lambda *a: None, 50)

def test_routes():
    from sdd.design_study.routes import check
    ch = dict(title="t", task="?", picks=[dict(file=1, symbols=["a"])], prior=["a"])
    plan = dict(title="t", premise="p", chapters=[ch])
    check(plan, {"a": {}}, ["one"])
    for goals, paths in [({}, ["one"]), ({"a": {}, "b": {}}, ["one"]), ({"a": {}}, [])]:
        with pytest.raises(ValueError):
            check(plan, goals, paths)

def test_definition_and_budget():
    from sdd.design_study.locate import windows
    text = ("// issue()\n" * 300) + "int Driver::issue() { return -1; }"
    parts, bounds, report = windows({"a": text, "b": "test"},
                                    {"a": ["issue", "unknown"], "b": ["test"]}, 1300)
    assert "return -1" in parts["a"]
    assert report["a"]["missing"] == ["unknown"]
    assert 650 < sum(map(len, parts.values())) <= 1300
    assert bounds["b"] == [[0, 4]]

def test_compiler_hints():
    from sdd.design_study.witness import dependencies, witnesses
    files = {p: dict(includes=["a.h"], symbols=[]) for p in ["a.h", "a.cc", "tests/a.cc"]}
    snap = dict(files=files, source_commit="a")
    data = dict(dependencies={"a.cc": ["a.h"]}, source_commit="a")
    edges = dependencies(snap, data)
    assert witnesses(files, {"a.h": ["start"]}, edges)[1] == {
        "tests/a.cc": "test", "a.cc": "compiler"}
    with pytest.raises(ValueError):
        dependencies(snap, dict(data, source_commit="b"))
    with pytest.raises(ValueError):
        dependencies(snap, dict(data, dependencies={"a.cc": ["bad.h"]}))

def test_specs():
    from sdd.design_study.decisions_book import specifications
    ch = dict(title="t", task="?", picks=[dict(file=1, symbols=["a"])], prior=["one"])
    plan = dict(title="t", premise="p", chapters=[ch])
    snap = dict(files={"a.cc": dict(symbols=[], includes=[])}, source_commit="a")
    spec = specifications(snap, {"one": dict(checks=["error?"])}, plan, {})["chapter-01"]
    assert "error?" in spec["goal"]
    assert spec["files"] == ["a.cc"]
    assert spec["tasks"] == ["?"]

def test_transitive_invalidation():
    from sdd.design_study.reuse import fingerprint
    snap = dict(files={"a": dict(includes=["b"], oid="1"), "b": dict(includes=["a"], oid="2")})
    spec = dict(files=["a"], source_commit="a")
    key = fingerprint(spec, snap, {"a": "x"}, "rules")
    spec["source_commit"] = "b"
    assert key == fingerprint(spec, snap, {"a": "x"}, "rules")
    assert key != fingerprint(spec, snap, {"a": "y"}, "rules")
    assert key != fingerprint(spec, snap, {"a": "x"}, "changed")
    snap["files"]["b"]["oid"] = "3"
    assert key != fingerprint(spec, snap, {"a": "x"}, "rules")

def test_weekly_fallback(tmp_path):
    import json
    from sdd.design_study.decisions_book import incremental
    old = dict(files={"x.cc": dict(oid="1", symbols=["A"], includes=[])})
    (tmp_path / "inventory.json").write_text(json.dumps(old))
    (tmp_path / "verified.json").write_text("{}")
    plan = dict(chapters=[dict(picks=[dict(file=1)])])
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    old["files"]["x.cc"]["oid"] = "2"
    assert incremental(tmp_path, old, {"x.cc"}) == plan
    assert not incremental(tmp_path, old, {"a.h"})
    assert not incremental(tmp_path, old, set())
    old["files"]["x.cc"]["symbols"].append("B")
    assert not incremental(tmp_path, old, {"x.cc"})

def test_block_rescue():
    from sdd.design_study.rescue import blocks, select
    text = "\n".join("int T::f%d() { return %d; }" % (i, i) for i in range(400))
    spans = list(blocks(text))
    assert "".join(text[a:b] for a, b in spans) == text
    assert max(b-a for a, b in spans) <= 3000
    parts, bounds, skipped = select({"a": text}, {"goal": "why"}, "focus",
        lambda *args: {"blocks": [2, 1, 2]}, 6400, 96000)
    assert not skipped and parts["a"] == text[:spans[1][1]]
    assert bounds == {"a": [[0, spans[1][1]]]}
    with pytest.raises(ValueError):
        select({"a": text}, {"goal": "why"}, "focus",
               lambda *args: {"blocks": [999]}, 6400, 96000)

def test_reader_isolation():
    from sdd.design_study.regression import grade
    def ask(system, payload, schema):
        assert set(payload) == {"chapters", "questions"}
        return {"Q": dict(grade="partial", chapters=["1"], reason="one condition missing")}
    assert grade({"1": "article"}, {"Q": "why"}, ask)["Q"]["grade"] == "partial"
    with pytest.raises(ValueError):
        grade({"1": "article"}, {"Q": "why"},
              lambda *args: {"Q": dict(grade="full", chapters=[], reason="unverified")})

def test_correct_only_after_evidence_review(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace as NS
    from sdd.design_study import rescue
    from sdd.design_study.__main__ import save
    args = NS(out=tmp_path, repo=tmp_path, commit="a")
    cfg = NS(agent=NS(max_input_chars=96000))
    (tmp_path / "1").mkdir()
    save(tmp_path / "1/evaluation.json", dict(feedback="find definition"))
    monkeypatch.setattr(rescue, "corpus", lambda *args: {"a.cc": "int a;"})
    calls = []
    def study(child, cfg, review, spec, **kw):
        calls.append(kw)
        if "revision" in kw:
            return True
        folder = child.out / "3"
        folder.mkdir(parents=True)
        for name in ("draft.json", "knowledge.json"):
            (folder / name).write_text(json.dumps({}))
        save(folder / "evaluation.json", dict(feedback="fix arrow",
             evaluations={"task": dict(outcome="visual")}))
    assert rescue.retry(args, cfg, cfg, dict(files=["a.cc"], tasks=["why"], goal="a"),
                        {"a.cc": dict(includes=[], symbols=[])},
                        lambda *a: lambda *args: dict(blocks=[1]), save, study)
    assert calls[1]["revision"][-1] == "fix arrow"
    assert calls[0]["prepared"] == calls[1]["prepared"]
