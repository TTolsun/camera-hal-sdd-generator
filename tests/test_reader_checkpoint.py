import json

import pytest

from sdd.design_study.checkpoint import inventory
from sdd.design_study.reuse import digest


def checkpoint(root):
    (root / "a.json").write_text('{"source_commit":"abc"}')
    d = root / "a"
    d.mkdir()
    (d / "article.md").write_bytes(b"article")
    for key, data in dict(draft=dict(sections=[]), knowledge={}, evaluation=dict(passed=True)).items():
        (d / (key + ".json")).write_text(json.dumps(data))
    failure = b'{"passed":false,"feedback":"check ownership"}'
    (root / "failed").mkdir()
    (root / "failed/evaluation.json").write_bytes(failure)
    return dict(source="abc", base="v1", verified=dict(a=dict(folder="a", sha256=digest(b"article"))),
                cross_checks=dict(a=dict(passed=False, path="failed", files={"evaluation.json": digest(failure)})))


def test_inventory(tmp_path):
    state = checkpoint(tmp_path)
    assert inventory(tmp_path, state)["pending"] == ["a"]
    (tmp_path / "a/article.md").write_bytes(b"other")
    with pytest.raises(ValueError, match="changed manuscript"):
        inventory(tmp_path, state)



def test_retention():
    from sdd.design_study.regression import retention
    old = dict(sizing=dict(grade="wrong"), start=dict(grade="full"), stop=dict(grade="pending"))
    new = dict(sizing=dict(grade="full"), start=dict(grade="partial"), stop=dict(grade="full"))
    assert retention(old, new) == dict(regressed=["start"], improved=["stop"],
                                       source_review=["sizing"], unresolved=["sizing", "start"])
    with pytest.raises(ValueError):
        retention(old, {})


def test_preview_tasks():
    from pathlib import Path
    from collections import Counter
    files = Path(__file__).resolve().parents[1] / "examples/libcamera/validation"
    old = json.loads((files / "reader-baseline.json").read_bytes())["results"]
    assert old.keys() == json.loads((files / "reader-questions.json").read_bytes()).keys()
    assert Counter(v["grade"] for v in old.values()) == dict(full=13, partial=7, wrong=1, pending=1)



def test_policy_window():
    from sdd.design_study.locate import windows
    text = ("constexpr int Limit = 7;\n" + "...\n" * 500 +
            "capacity = std::min(Limit, count);\n" + "...\n" * 500 +
            "void configure() { use(capacity); }\n" + "...\n" * 500)
    parts, bounds, report = windows({"x": text}, {"x": ["configure"]}, 3000)
    assert len(parts["x"]) <= 3000
    for term in ("Limit = 7", "std::min", "configure"):
        assert term in parts["x"]
    assert parts["x"] == "\n…\n".join(text[a:b] for a, b in bounds["x"])
    assert report["x"]["boundaries"]



def test_seed_rechecks_inputs(tmp_path):
    from sdd.design_study.checkpoint import seed
    state = checkpoint(tmp_path)
    report = inventory(tmp_path, state)
    assert report["chapters"]["a"]["feedback"] == "check ownership"
    with pytest.raises(ValueError, match="inputs changed"):
        seed(tmp_path, report, "a", "def", 12)
    (tmp_path / "a/knowledge.json").write_bytes(b"null")
    with pytest.raises(ValueError, match="content changed"):
        seed(tmp_path, report, "a", "abc", 12)



def test_reader_copy_preserves_figures_and_claims():
    from sdd.design_study.reader_edit import prepare
    text = ("고객이 여러 출력을 요청하면 장치 한도가 먼저 적용됩니다. " * 18).strip()
    fig = "\n\n```mermaid\n" + text + "\n```\n"
    raw = "## 지원 범위\n\nDevice::start()와 Device::stop()\n\n" + text + fig
    revised, notes = prepare(raw)
    assert revised != raw and revised.endswith(fig)
    assert revised.split() == raw.split()
    assert prepare(revised)[0] == revised
    assert len(notes["지원 범위"]) == 2



def test_stage_classification():
    from sdd.design_study.replay_cost import stage
    assert stage(dict(article="", task="")) == "reader"
    assert stage(dict(article="", answers={}, sources={})) == "source_review"
    assert stage(dict(previous={}, feedback="")) == "repair"
    assert stage(dict(sources={}, previous={})) == "reanalysis"
    assert stage(dict(sources={})) == "draft"



def test_role_probe_keeps_conditions_and_masks_repeated_identifiers():
    from sdd.design_study.reader_edit import reader_probe
    lead = "Port::start()가 실패하면 streamCount를 확인하고 Port::start()를 다시 호출합니다."
    result = reader_probe(lead)
    assert result["identifiers"] == ["Port::start()", "streamCount"]
    assert result["masked"] == "〈1〉가 실패하면 〈2〉를 확인하고 〈1〉를 다시 호출합니다."
    assert reader_probe("지원 범위는 3대입니다.")["identifiers"] == []



def test_plan_preserves_independent_checks_and_rejects_drift():
    from sdd.design_study.checkpoint import work_plan
    row = dict(title="demo", pending=False, tasks=2, hashes={"article.md": "h"},
               probes={"1": dict(identifiers=[])})
    report = dict(source="s", base="b", chapters=dict(a=row, b=dict(row, pending=True)))
    costs = dict(stages={k: dict(tokens=6, duration_ms=8, calls=2)
                         for k in ("reader", "source_review", "draft", "reanalysis")})
    targets = dict(source="s", base="b", sections={})
    plan = work_plan(report, targets, costs)
    assert plan["chapters"]["a"]["calls"] == ["reader", "reader", "source_review"]
    assert plan["chapters"]["b"]["calls"][0] == "reanalysis"
    assert plan["totals"]["estimate"]["tokens"] == 21
    with pytest.raises(ValueError):
        work_plan(report, dict(targets, source="other"), costs)
    with pytest.raises(ValueError):
        work_plan(report, dict(targets, sections=dict(a={"3": "policy"})), costs)
