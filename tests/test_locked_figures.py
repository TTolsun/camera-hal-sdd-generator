"""Regression checks for evidence-bound, prose-only design revisions."""
from copy import deepcopy

import pytest
from jsonschema import ValidationError

from sdd.design_study import locked_figures as lf


@pytest.fixture
def example():
    sources = {"repo/main.cpp": "if (cancel)\n    finish();\n…\nsubmit();"}
    edge = dict(start=1, end=2, label="취소", lines=[1, 2])
    graph = dict(nodes=["대기", "완료"], edges=[edge], visual_reason="취소 시 이동")
    plan = {"1": dict(instruction="취소 시 완료", graph=graph)}
    prose = {"1": dict(lead="취소하면 완료됩니다.", explanation="장치 제출을 건너뜁니다.")}
    section = dict(heading="취소 경로", findings=[1], **prose["1"],
                   **lf.project(graph, lf.numbered(sources)[1]))
    draft = dict(title="제출", plan="취소 확인", sections=[section])
    return sources, plan, draft, prose


def test_frozen_graph_and_refs_are_not_writer_fields(example, tmp_path):
    sources, plan, draft, prose = example
    lock = lf.freeze(tmp_path, "c", sources, draft, plan)
    assert lock["evidence"]["2"] == ["repo/main.cpp", 2, "    finish();"]
    assert lf.numbered(sources)[1][3][1] == 4
    prose["1"]["lead"] = "취소 시 장치가 처리하지 않습니다."
    result = lf.compose(lock, "c", sources, draft, {"findings": [{}]}, prose)
    assert result["sections"][0]["lead"] != draft["sections"][0]["lead"]
    for key in ("nodes", "edges", "findings", "heading", "visual_reason"):
        assert result["sections"][0][key] == draft["sections"][0][key]
        with pytest.raises(ValidationError):
            lf.compose(lock, "c", sources, draft, {}, {"1": {**prose["1"], key: []}})


@pytest.mark.parametrize("refs", [[], [0], [4], [True]])
def test_invalid_evidence_fails_before_author(example, tmp_path, refs):
    sources, plan, draft, _ = example
    plan["1"]["graph"]["edges"][0]["lines"] = refs
    with pytest.raises((ValueError, ValidationError)):
        lf.freeze(tmp_path, "c", sources, draft, plan)
    assert not (tmp_path / "figures.json").exists()


def test_conflicting_branch_and_stale_input(example, tmp_path):
    sources, plan, draft, prose = example
    lock = lf.freeze(tmp_path, "c", sources, draft, plan)
    for commit, repo in [("new", sources), ("c", {"repo/main.cpp": "changed"})]:
        with pytest.raises(ValueError):
            lf.compose(lock, commit, repo, draft, {}, prose)
    changed = deepcopy(plan)
    graph = changed["1"]["graph"]
    graph["edges"][0]["label"] = "제출"
    with pytest.raises(ValueError, match="지문"):
        lf.freeze(tmp_path, "c", sources, draft, changed)
    graph["edges"].append(dict(graph["edges"][0], end=1))
    with pytest.raises(ValueError, match="중복"):
        lf.project(graph, lf.numbered(sources)[1])


def test_reviewer_replaces_bad_edge_before_writing(example, tmp_path, monkeypatch):
    from types import SimpleNamespace
    sources, plan, draft, prose = example
    corrected = deepcopy(plan["1"]["graph"])
    plan["1"]["graph"]["edges"][0]["lines"] = [99]
    args = SimpleNamespace(commit="c", technical="review", writer="write")

    def invoke(profile, directory, role):
        def run(system, data, schema):
            if role == "graph-check":
                assert "1" in data["faults"]
                return dict(summary="취소만 확인", unresolved=[],
                            corrections=[dict(section=1, reason="누락", graph=corrected)])
            assert (tmp_path / "figures.json").exists()
            assert set(schema["properties"]["1"]["properties"]) == {"lead", "explanation"}
            assert data["sections"]["1"]["figure"]["edges"][0]["label"] == "취소"
            return prose
        return run

    monkeypatch.setattr(lf, "invoke", invoke)
    lock = lf.audit(args, tmp_path, draft, sources, plan)
    assert lf.write(args, tmp_path, draft, {"findings": [{}]}, sources, [], lock, []) == draft
    lf.save(tmp_path / "figures.json", {})
    with pytest.raises(ValueError, match="그림 변경"):
        lf.write(args, tmp_path, draft, {"findings": [{}]}, sources, [], lock, [])


def test_unknown_evidence_does_not_reach_writer(example, tmp_path, monkeypatch):
    from types import SimpleNamespace
    sources, plan, draft, _ = example
    monkeypatch.setattr(lf, "invoke", lambda *a: lambda *args: dict(
        summary="자료 없음", corrections=[], unresolved=["분기"]))
    with pytest.raises(ValueError, match="부족"):
        lf.audit(SimpleNamespace(technical="review"), tmp_path, draft, sources, plan)
    assert not (tmp_path / "figures.json").exists()


@pytest.mark.parametrize("status", ["outside", "blocked"])
def test_scope_must_exclude_unknown_claim(example, tmp_path, monkeypatch, status):
    sources, plan, draft, _ = example
    from types import SimpleNamespace
    def invoke(profile, directory, role):
        if role == "graph-check":
            return lambda *args: dict(summary="취소 확인", corrections=[], unresolved=["해제 여부"])
        assert role == "scope"
        return lambda *args: {"1": dict(status=status, affected=[1], reason="해제 경로")}
    monkeypatch.setattr(lf, "invoke", invoke)
    args = SimpleNamespace(technical="review", narrow=True, commit="c")
    if status == "blocked":
        with pytest.raises(ValueError, match="전이"):
            lf.audit(args, tmp_path, draft, sources, plan)
        assert not (tmp_path / "figures.json").exists()
    else:
        lock = lf.audit(args, tmp_path, draft, sources, plan)
        assert "단정 금지" in lock["plan"]["1"]["instruction"]
        assert lock["plan"]["1"]["graph"] == plan["1"]["graph"]


def test_reviewed_source_and_article_replay_must_match(example, tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    sources, plan, draft, prose = example
    lf.freeze(tmp_path, "c", sources, draft, plan)
    record = SimpleNamespace(request={"user": json.dumps({"sections": {
        "1": {"figure": lf.project(plan["1"]["graph"], lf.numbered(sources)[1])}
    }})}, raw=json.dumps(prose))
    monkeypatch.setattr("sdd.call_records.iter_records", lambda folder: [record])
    lf.save(tmp_path / "draft.json", draft)
    article = tmp_path / "article.md"
    article.write_text(lf.markdown(draft), encoding="utf8")
    args = (tmp_path, "c", sources, draft, {"findings": [{}]})
    assert lf.verify_frozen(*args) == draft
    article.write_text(lf.markdown(draft).replace("취소", "성공"), encoding="utf8")
    with pytest.raises(ValueError, match="집필 후"):
        lf.verify_frozen(*args)
