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
    draft = dict(title="큐", plan="전송", opening="큐가 입력을 받아 작업자에게 전달합니다.", sections=[section(1), section(2)])
    return knowledge, draft


def test_tuple_findings_keep_the_complete_contract():
    from sdd.design_study.compact import first_draft
    knowledge, draft = sample()
    rows = [[v["claim"], v["kind"], v["files"], v["counterexample"]] for v in knowledge["findings"]]

    def writer(system, data, schema):
        return dict(knowledge=dict(knowledge, findings=rows), draft=draft)

    def run():
        return first_draft({"a.cpp": "void a();"}, "goal", writer, "", 3, positional=True)
    assert run() == (knowledge, draft)
    rows[0].append("unexpected")
    with pytest.raises(ValueError):
        run()


def test_changed_knowledge_is_only_a_seed_and_requires_current_sources(tmp_path, monkeypatch):
    from sdd.design_study.reuse import prior_draft, reviewed_story, seal, translation_memory
    knowledge, draft = sample()
    key = "chapter-01"
    spec = dict(source_commit="old", files=["a.cpp"], searches={}, prior=[], witnesses={},
                tasks=["조건"], goal="값")
    folder = tmp_path / key / "1"
    folder.mkdir(parents=True)
    article = markdown(draft)
    save(tmp_path / (key + ".json"), spec)
    save(folder / "knowledge.json", knowledge)
    save(folder / "draft.json", draft)
    save(folder / "evaluation.json", dict(passed=True))
    (folder / "article.md").write_bytes(article.encode())
    en = tmp_path / "translation" / key
    en.mkdir(parents=True)
    (en / "article.md").write_bytes(b"# Test")
    save(en / "fields.json", {})
    (tmp_path / "edited").mkdir()
    (tmp_path / "edited" / (key + ".md")).write_bytes(article.encode())
    save(tmp_path / "story-inputs.json", {key: "same"})
    seal(tmp_path, {key: (folder, article, None)}, {key: "valid"}, save)
    assert reviewed_story(tmp_path, key, "same") == article
    assert reviewed_story(tmp_path, key, "changed") is None
    (tmp_path / "edited" / (key + ".md")).write_bytes(b"changed")
    with pytest.raises(ValueError):
        reviewed_story(tmp_path, key, "same")
    spec["source_commit"] = "new"
    assert prior_draft(tmp_path, key, spec, {"other.cpp"}, 3) is None
    old, prior, affected = prior_draft(tmp_path, key, spec, {"a.cpp"}, 3)
    assert affected == {"a.cpp": {"1": [1], "2": [2]}}
    (tmp_path / "README.md").write_text("1. 쉽게", encoding="utf8")
    cfg = NS(agent=NS(label="writer", max_input_chars=96000), style_dir=tmp_path, visuals=NS(max_nodes=3))
    args = NS(commit="new", out=tmp_path / "new", mode="source", compact=True, rounds=1,
              source_revision=True)
    sources = {"a.cpp": "int current;"}
    calls = []

    def caller(profile, target):
        def ask(system, payload, schema):
            calls.append(profile.label)
            if profile.label == "writer":
                assert payload["prior"] == prior and payload["sources"] == sources
                return correction()
            if "answers" not in payload:
                assert set(payload) == {"task", "article"}
                return dict(solved=True, oriented=True, orientation="역할 확인", answer="전송", basis="조건", role="개발자")
            assert payload["sources"] == sources
            return dict(task_1=dict(outcome="pass", file="a.cpp", resolved=True, reason="검사", revision=""))
        return ask

    monkeypatch.setattr(study, "caller", caller)
    assert study.study(args, cfg, NS(agent=NS(label="judge")), spec,
                       prepared=(sources, {}, None), revision=(old, prior, "새 입력"))
    assert calls == ["writer", "judge", "judge"]
    save(en / "fields.json", {"x": "bad"})
    with pytest.raises(ValueError):
        translation_memory(tmp_path, key)
    save(folder / "knowledge.json", {})
    with pytest.raises(ValueError):
        prior_draft(tmp_path, key, spec, {"a.cpp"}, 3)


def correction(number=2):
    knowledge, draft = sample()
    change = dict(number=number, finding=dict(knowledge["findings"][1], claim="검사"))
    return dict(knowledge=dict(knowledge, findings=[change]), title="큐", opening=draft["opening"],
                changes=[dict(number=2, section=dict(draft["sections"][1], explanation="검사 후 전송"))])


@pytest.mark.parametrize("number", [0, 1, 4])
def test_reject_bad_finding_numbers_or_unreviewed_dependents(number):
    knowledge, draft = sample()
    with pytest.raises(DraftError):
        reanalyze({"a.cpp": "a"}, "goal", lambda *a: correction(number), "", 3, draft, knowledge)


@pytest.mark.parametrize("mode", ["missing", "wrong", "repeat", "unchanged"])
def test_bounded_source_corrections(tmp_path, monkeypatch, mode):
    (tmp_path / "README.md").write_text("1. 쉽게", encoding="utf8")
    cfg = NS(agent=NS(label="writer", max_input_chars=96000), style_dir=tmp_path, visuals=NS(max_nodes=3))
    sources = {"a.cpp": "int a;", "b.cpp": "int b;"}
    args = NS(commit="abc", out=tmp_path / "trial", mode="source", compact=True, rounds=3)
    order = []
    knowledge, draft = sample()

    def caller(profile, folder):
        def ask(system, data, schema):
            if profile.label == "writer":
                if "required" in data:
                    order.append("dependent")
                    assert data["required"] == [1] and data["evidence"] == sources
                    assert data["previous"]["sections"][1]["explanation"] == "검사 후 전송"
                    assert data["knowledge"]["findings"][0]["claim"] == "검사"
                    return dict(title="큐", opening=draft["opening"], changes=[dict(number=2 if mode == "wrong" else 1,
                                section=dict(draft["sections"][0], explanation="수정된 경계"))])
                assert data["sources"] == sources
                if "prior" not in data:
                    order.append("draft")
                    return dict(draft=draft, knowledge=knowledge)
                assert data["dependents"] == {"1": [1], "2": [2]}
                order.append("delta")
                if mode in ("wrong", "missing"):
                    return correction(1)
                change = correction()
                if mode == "repeat" and order.count("delta") == 2:
                    assert data["prior"]["findings"][1]["claim"] == "검사"
                    change["changes"][0]["section"]["explanation"] = "수정된 경계"
                if mode == "unchanged":
                    change["changes"][0]["section"] = dict(draft["sections"][1], visual_reason="다른 메모")
                return change
            if "answers" not in data:
                order.append("reader")
                assert set(data) == {"article", "task"}
                assert data["article"].count("flowchart TB") == 2
                return dict(solved=True, oriented=True, orientation="역할 확인", answer="전송", basis="조건", role="개발자")
            order.append("grade")
            assert data["sources"] == sources
            ok = "수정된 경계" in data["article"]
            return dict(task_1=dict(outcome="pass" if ok else "analysis", file="a.cpp", resolved=ok,
                                    reason="검사", revision="" if ok else "보완"))
        return ask

    monkeypatch.setattr(study, "caller", caller)
    result = study.study(args, cfg, NS(agent=NS(label="judge")), dict(goal="값", tasks=["조건"]),
                         prepared=(sources, {}, None))
    expected = ["draft", "reader", "grade", "delta"]
    if mode == "repeat":
        assert result and order == expected + ["reader", "grade", "delta", "reader", "grade"]
    elif mode == "missing":
        assert result and order == expected + ["dependent", "reader", "grade"]
        assert not (args.out / "2/article.md").exists()
    else:
        assert not result and order == expected + ["dependent" if mode == "wrong" else "delta"]
        assert not (args.out / "3/evaluation.json").exists()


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
                return dict(solved=True, oriented=True, orientation="역할 확인", answer="전송", basis="조건", role="개발자")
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



@pytest.mark.parametrize("passed", [True, False])
def test_review_seed_without_writer_keeps_two_blind_checks(tmp_path, monkeypatch, passed):
    (tmp_path / "README.md").write_text("style")
    cfg = NS(agent=NS(label="writer", max_input_chars=96000), style_dir=tmp_path, visuals=NS(max_nodes=3))
    args = NS(commit="abc", out=tmp_path / "trial", mode="source", compact=True, rounds=1,
              source_revision=True, review_seed=True)
    knowledge, draft = sample()
    calls = []

    def caller(profile, folder):
        def ask(system, data, schema):
            assert profile.label == "judge"
            calls.append(set(data))
            if "task" in data:
                return dict(solved=True, oriented=True, orientation="역할 확인", role="app", answer="result", basis="article")
            return dict(task_1=dict(outcome="pass" if passed else "analysis", file="a.cpp",
                                    resolved=passed, reason="checked", revision="check"))
        return ask

    monkeypatch.setattr(study, "caller", caller)
    result = study.study(args, cfg, NS(agent=NS(label="judge")), dict(goal="sample", tasks=["task"]),
                         prepared=({"a.cpp": "int a;"}, {}, None), revision=(draft, knowledge, "note"))
    assert bool(result) == passed
    assert calls == [{"task", "article"}, {"article", "answers", "sources"}]
