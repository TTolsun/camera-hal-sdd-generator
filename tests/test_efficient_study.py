"""Offline checks for repairs and fail-closed chapter reuse."""
import json
from types import SimpleNamespace as NS

import pytest

from sdd.design_study import __main__ as study
from sdd.design_study import review_checkpoint
from sdd.design_study.author import DraftError, markdown
from sdd.design_study.compact import reanalyze
from sdd.design_study.reuse import digest
from sdd.design_study.study_io import save


def sample():
    def section(n):
        return dict(heading=f"단계 {n}", lead="입력", explanation="처리", findings=[n],
                    nodes=["입력", "출력"], edges=[dict(start=1, end=2, label="전송")], visual_reason="경로")
    facts = [dict(kind="implementation", claim=f"값 {n}", files=["a.cpp"], counterexample="예외")
             for n in (1, 2)]
    knowledge = dict(problem="값", concepts=[dict(name="큐", role="대기", files=["a.cpp"])],
                     findings=facts, unknowns=[])
    draft = dict(title="큐", plan="전송", sections=[section(1), section(2)])
    return knowledge, draft


def correction(number=2):
    knowledge, draft = sample()
    change = dict(number=number, finding=dict(knowledge["findings"][1], claim="검사"))
    return dict(knowledge=dict(knowledge, findings=[change]), title="큐",
                changes=[dict(number=2, section=dict(draft["sections"][1], explanation="검사 후 전송"))])


@pytest.mark.parametrize("number", [0, 1, 4])
def test_reject_bad_finding_numbers_or_unreviewed_dependents(number):
    knowledge, draft = sample()
    with pytest.raises(DraftError):
        reanalyze({"a.cpp": "a"}, "goal", lambda *a: correction(number), "", 3, draft, knowledge)


def test_changed_analysis_gets_two_fresh_checks_and_full_sources(tmp_path, monkeypatch):
    (tmp_path / "README.md").write_text("1. 쉽게", encoding="utf8")
    cfg = NS(agent=NS(label="writer", max_input_chars=96000), style_dir=tmp_path, visuals=NS(max_nodes=3))
    sources = {"a.cpp": "int a;", "b.cpp": "int b;"}
    args = NS(commit="abc", out=tmp_path / "trial", mode="source", compact=True, rounds=3)
    order = []

    def caller(profile, folder):
        def ask(system, data, schema):
            if profile.label == "writer":
                assert data["sources"] == sources
                if "prior" in data:
                    order.append("delta")
                    return correction()
                order.append("draft")
                knowledge, draft = sample()
                return dict(draft=draft, knowledge=knowledge)
            if "answers" not in data:
                order.append("reader")
                assert set(data) == {"article", "task"}
                assert data["article"].count("flowchart TB") == 2
                return dict(solved=True, answer="전송", basis="조건", role="개발자")
            order.append("grade")
            assert data["sources"] == sources
            ok = "검사 후 전송" in data["article"]
            return dict(task_1=dict(outcome="pass" if ok else "analysis", file="a.cpp", resolved=ok,
                                    reason="검사", revision="" if ok else "보완"))
        return ask

    monkeypatch.setattr(study, "caller", caller)
    spec = dict(source_commit="abc", goal="값", tasks=["조건"])
    folder, _, _ = study.study(args, cfg, NS(agent=NS(label="judge")), spec, prepared=(sources, {}, None))
    assert order == ["draft", "reader", "grade", "delta", "reader", "grade"]
    assert json.loads((folder / "knowledge.json").read_bytes())["findings"][1]["claim"] == "검사"
    assert json.loads((folder / "draft.json").read_bytes())["sections"][0] == sample()[1]["sections"][0]


def test_archive_rejects_changed_inputs_before_loading_any_verdict(tmp_path):
    name = "chapter-01"
    folder = tmp_path / name / "1"
    folder.mkdir(parents=True)
    knowledge, draft = sample()
    raw = markdown(draft).encode()
    save(folder / "draft.json", draft)
    save(folder / "knowledge.json", knowledge)
    (folder / "article.md").write_bytes(raw)
    spec = dict(source_commit="abc", tasks=["독자 과제"])
    save(folder.parent / "inputs.json", dict(source_commit="abc", study=spec, mode="source",
                                            sha256={"a.cpp": digest(b"old")}))
    cp = dict(source="abc", verified={name: dict(folder=name + "/1", sha256=digest(raw))})

    def verify(text):
        return review_checkpoint.verified_chapter(tmp_path, cp, name, spec, ({"a.cpp": text}, {}, {}),
                                                  "abc", None, 12)
    with pytest.raises(ValueError, match="발췌"):
        verify("new")
    (folder / "article.md").write_bytes(raw + b"!")
    with pytest.raises(ValueError, match="원고"):
        verify("old")
    cp["verified"][name]["folder"] = "../chapter-01/1"
    with pytest.raises(ValueError, match="경로"):
        verify("old")
