"""Exercise the Git discovery -> outline -> chapter handoff without a live model."""
import json
import subprocess
from types import SimpleNamespace

import pytest

from sdd.design_study import __main__ as study


@pytest.mark.parametrize("sources,rounds", [
    ({"meter.c": "int remaining = 7;"}, 2),
    ({"ports/opals.hpp": "struct Parcel { int weight; };",
      "bin/west/runner.cc": '#include "opals.hpp"\nParcel cargo{};'}, 2),
    ({"shallow.h": "struct Pending {};"}, 1),
])
def test_discover_then_write(tmp_path, monkeypatch, sources, rounds):
    def git(*command):
        return subprocess.check_output(["git", *command], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    for name, text in {**sources, "Documentation/bait.h": "DOC_BAIT",
                       "guide.md": "GUIDE_BAIT", "hidden.cc": "EXCLUDED_BAIT"}.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    git("add", ".")
    git("-c", "user.name=Test", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false",
        "commit", "-qm", "fixture")
    selected = next(iter(sources))
    (tmp_path / selected).write_text("UNSTAGED_BAIT", encoding="utf-8")
    (tmp_path / "README.md").write_text("1. 쉽게", encoding="utf-8")
    out = tmp_path / "results"
    args = SimpleNamespace(repo=tmp_path, commit=git("rev-parse", "HEAD"), discover=True, mode="source",
                           config=tmp_path / "writer", review_config=tmp_path / "review", out=out,
                           jobs=2, rounds=rounds)

    def profile(path, *, require_explicit_cli):
        assert require_explicit_cli
        agent = SimpleNamespace(kind="cli", label=path.name, max_input_chars=40000)
        return SimpleNamespace(agent=agent, style_dir=tmp_path, exclude=["hidden.cc"],
                               visuals=SimpleNamespace(max_nodes=3))

    task = "독립 시험의 새 조건"
    issue = "범위 한정"
    anchors = {name: [text.splitlines()[-1]] for name, text in sources.items()}
    evidence = [dict(file=name, quote=quotes[0]) for name, quotes in anchors.items()]

    def caller(agent, directory):
        def ask(system, data, schema):
            assert "_BAIT" not in str(data)
            assert schema["additionalProperties"] is False
            if agent.label == "review":
                if "outline" in data:
                    rejected = directory.parent.name == "plan-1"
                    return dict(issues=[issue] if rejected else [], rationale="검토함")
                if "answers" in data:
                    assert data["sources"] == sources
                    return dict(task_1=dict(outcome="pass", file=selected, reason="선언", revision=""))
                assert set(data) == {"article", "task"} and data["task"] == task
                return dict(role="개발자", answer="값", basis="선언")
            assert agent.label == "writer"
            if "previous" not in data:
                assert task not in str(data)
            if "index" in data:
                assert {row[1] for row in data["index"]} == set(sources)
                picks = [dict(id=row[0], anchors=["int"]) for row in data["index"]]
                return dict(groups=[dict(question="어떤 자료인가?", picks=picks)])
            if "windows" in data:
                assert data["windows"] == sources
                return dict(concepts=[dict(name=n, principle="저장", example="선언", limit="미실행",
                                           evidence=evidence) for n in ("표현", "타입")])
            if "revision_requests" in data:
                assert "evidence" not in str(data)
                revised = directory.parent.name == "plan-2"
                assert ("previous" in data) == revised
                assert data["revision_requests"] == ([issue] if revised else [])
                chapter = dict(title="무엇을 저장할까?", goal="자료형 확인" if revised else "전체 분석",
                               task=task, concepts=[1, 2], requires=[], transition="마무리")
                return dict(title="자료 구조", premise="어떻게 표현할까요?", chapters=[chapter], deferred=[])
            if "sources" in data:
                assert data["sources"] == sources and "자료형 확인" in data["goal"]
                return dict(problem="표현", concepts=[dict(name="값", role="저장", files=[selected])],
                            findings=[dict(kind="implementation", claim="선언", counterexample="없음",
                                           files=[selected])], unknowns=[])
            assert "knowledge" in data
            return dict(title="타입", plan="정리", sections=[dict(
                heading="값", lead="선언을 봅니다.", findings=[1], nodes=["선언", "값"],
                edges=[dict(start=1, end=2, label="표현")], visual_reason="관계", explanation="저장합니다.")])
        return ask

    monkeypatch.setattr(study, "load", profile)
    monkeypatch.setattr(study, "caller", caller)
    assert study.run(args) == (1 if rounds == 1 else 0)
    assert json.loads((out / "plan-1/review.json").read_text(encoding="utf-8"))["issues"] == [issue]
    if rounds == 1:
        assert not list(out.glob("chapter-*.json")) and not (out / "outline.md").exists()
        return
    toc = (out / "outline.md").read_text(encoding="utf-8")
    assert "자료형 확인" in toc and task not in toc and selected not in toc
    args.discover, args.study, args.out = False, out / "chapter-01.json", tmp_path / "article"
    chapter = json.loads(args.study.read_text(encoding="utf-8"))
    assert chapter["source_commit"] == args.commit
    assert chapter["anchors"] == anchors
    with pytest.raises(ValueError, match="커밋"):
        study.run(SimpleNamespace(**{**vars(args), "commit": "a" * 40}))
    for path, quote in [(selected, "not in tree"), ("hidden.cc", "EXCLUDED_BAIT")]:
        study.save(args.study, {**chapter, "files": [path], "anchors": {path: [quote]}})
        with pytest.raises(ValueError, match="근거"):
            study.run(args)
    study.save(args.study, chapter)
    assert not args.out.exists()
    assert study.run(args) == 0
    assert (args.out / "1/article.md").is_file()
    assert json.loads((args.out / "1/evaluation.json").read_text(encoding="utf-8"))["passed"]
