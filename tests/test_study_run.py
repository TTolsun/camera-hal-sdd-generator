import json
import subprocess
from types import SimpleNamespace

import pytest

from sdd.design_study import __main__ as study


@pytest.fixture
def args(tmp_path, monkeypatch):
    def profile(path, *, require_explicit_cli):
        assert require_explicit_cli
        agent = SimpleNamespace(kind=path.suffix[1:], label=path.stem)
        return SimpleNamespace(agent=agent, style_dir=tmp_path, visuals=SimpleNamespace(max_nodes=3))

    monkeypatch.setattr(study, "load", profile)
    return SimpleNamespace(config=tmp_path / "writer.cli", review_config=tmp_path / "judge.cli",
                           repo=tmp_path, study=tmp_path / "study.json", out=tmp_path / "results")


@pytest.mark.parametrize("agent", ["{}", "{kind: cli}", "{runner: codex}", "{kind: dry-run, runner: codex}"])
def test_no_implicit_runner(tmp_path, agent):
    path = tmp_path / "review.yaml"
    path.write_text("agent: " + agent, encoding="utf-8")
    with pytest.raises(ValueError, match="agent.runner"):
        study.load(path, require_explicit_cli=True)


def test_explicit_local_profile(tmp_path):
    path = tmp_path / "review.yaml"
    path.write_text("agent: {kind: cli}", encoding="utf-8")
    (tmp_path / "review.local.yaml").write_text("agent: {runner: codex}", encoding="utf-8")
    assert study.load(path, require_explicit_cli=True).agent.runner == "codex"


@pytest.mark.parametrize("review", ["writer.cli", "judge.http"])
def test_separate_cli_profiles_required(args, review):
    args.review_config = args.repo / review
    with pytest.raises(ValueError, match="CLI"):
        study.run(args)
    assert not args.out.exists()


@pytest.mark.parametrize("mode,issue,rounds", [
    ("source", "analysis", 2), ("assisted", "visual", 2), ("source", "explanation", 1),
])
def test_bounded_revisions_and_reference_isolation(args, monkeypatch, mode, issue, rounds):
    def git(*command):
        return subprocess.check_output(["git", *command], cwd=args.repo, text=True).strip()

    git("init", "-q")
    (args.repo / "a.cpp").write_text("int n;", encoding="utf-8")
    (args.repo / "guide.md").write_text("HELD_OUT", encoding="utf-8")
    git("add", "a.cpp", "guide.md")
    git("-c", "user.name=Test", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false",
        "commit", "-qm", "fixture")
    args.commit, args.mode, args.rounds = git("rev-parse", "HEAD"), mode, rounds
    (args.repo / "README.md").write_text("1. 쉽게", encoding="utf-8")
    spec = dict(goal="저장", tasks=["자료형"], files=["a.cpp"])
    if rounds == 2:
        spec["references"] = ["guide.md"]
    study.save(args.study, spec)
    analyses = []

    def caller(profile, directory):
        first = directory.parent.name == "1"

        def ask(system, data, schema):
            assert "BENCHMARK_RESULT" not in str(data)
            if "goal" in data:
                assert profile.label == "writer"
                if "sources" in data:
                    analyses.append(data["goal"])
                    assert ("HELD_OUT" in str(data)) == (mode == "assisted")
                    return dict(problem="저장", concepts=[dict(name="n", role="값", files=["a.cpp"])],
                                findings=[dict(kind="implementation", claim="정수", counterexample="없음",
                                               files=["a.cpp"])], unknowns=[])
                assert "쉽게" in system and data["max_nodes"] == 3
                assert data["feedback"] is None if first else "보완" in data["feedback"]
                return dict(title="저장", plan="정수", opening="저장소가 값을 보관합니다.", sections=[dict(
                    heading="변수", lead="값" if first else "정수", explanation="n", findings=[1],
                    nodes=["n", "int"], edges=[dict(start=1, end=2, label="형식")], visual_reason="관계")])
            assert profile.label == "judge"
            if "reference" in data:
                assert rounds == 2
                assert "HELD_OUT" in data["reference"]
                return dict(recovered="BENCHMARK_RESULT", missing="없음", differences="없음")
            assert "HELD_OUT" not in str(data)
            if "answers" in data:
                return dict(task_1=dict(resolved=True, outcome=issue if first else "pass", file="a.cpp",
                                        reason="선언", revision="보완" if first else ""))
            return dict(solved=True, oriented=True, orientation="역할 확인", role="개발자", answer="정수", basis="변수")
        return ask

    monkeypatch.setattr(study, "caller", caller)
    assert study.run(args) == (1 if rounds == 1 else 0)
    assert len(analyses) == (2 if issue == "analysis" else 1)
    if issue == "analysis":
        assert "보완" in analyses[-1]
    for index in range(1, rounds + 1):
        folder = args.out / str(index)
        assert json.loads((folder / "evaluation.json").read_text(encoding="utf-8"))["passed"] == (index == 2)
        assert ("정수" in (folder / "article.md").read_text(encoding="utf-8")) == (index == 2)
