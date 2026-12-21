"""Exercise the Git discovery -> outline -> chapter handoff without a live model."""
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from sdd.design_study import __main__ as study


@pytest.mark.parametrize("sources,rounds,architecture", [
    ({"meter.c": "int remaining = 7;"}, 2, False),
    ({"ports/opals.hpp": "struct Parcel { int weight; };",
      "bin/west/runner.cc": '#include "opals.hpp"\nParcel cargo{};'}, 2, False),
    ({"shallow.h": "struct Pending {};"}, 1, False),
    ({"shape.h": "struct Message { int value; };",
      "usage.cc": '#include "shape.h"\nMessage item{};'}, 2, True),
])
def test_discover_then_write(tmp_path, monkeypatch, sources, rounds, architecture):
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
    args = SimpleNamespace(repo=tmp_path, commit=git("rev-parse", "HEAD"), mode="source", rounds=rounds,
                           config=tmp_path / "writer", review_config=tmp_path / "review",
                           study=out / "chapter-01.json", out=tmp_path / "article")

    def profile(path, *, require_explicit_cli):
        assert require_explicit_cli
        agent = SimpleNamespace(kind="cli", label=path.name, max_input_chars=40000)
        return SimpleNamespace(agent=agent, style_dir=tmp_path, exclude=["hidden.cc"],
                               visuals=SimpleNamespace(max_nodes=3))

    task = "독립 시험의 새 조건"
    issue = "범위 한정"
    anchors = {name: [text.splitlines()[-1]] for name, text in sources.items()}
    initial = {selected: sources[selected]} if architecture else sources
    evidence = [dict(file=name, quote=anchors[name][0]) for name in initial]
    final = dict(purpose="메시지의 값을 담습니다.", gaps=[], components=[
        dict(name="자료형", responsibility="구조 정의", concepts=[1, 2]),
        dict(name="저장소", responsibility="항목 보관", concepts=[3])],
        relations=[dict(source=1, target=2, contract="형식 지정", condition="선언 시", concepts=[1, 3])])

    def check_model(data):
        assert data.get("architecture") == (final if architecture else None)
        assert len(data["concepts"]) == (3 if architecture else 2)

    def caller(agent, directory):
        def ask(system, data, schema):
            assert "_BAIT" not in str(data)
            assert schema["additionalProperties"] is False
            if agent.label == "review":
                if "model" in data:
                    assert architecture and data["model"] == final
                    assert anchors["usage.cc"][0] in data["excerpts"]["usage.cc"][0]
                    return dict(issues=[], rationale="추가 자료 확인")
                if "outline" in data:
                    check_model(data)
                    rejected = directory.parent.name == "plan-1"
                    return dict(issues=[issue] if rejected else [], rationale="검토함")
                if "answers" in data:
                    assert data["sources"] == sources
                    return dict(task_1=dict(resolved=True, outcome="pass", file=selected, reason="선언", revision=""))
                assert set(data) == {"article", "task"} and data["task"] == task
                return dict(solved=True, oriented=True, orientation="역할 확인", role="개발자", answer="값", basis="선언")
            assert agent.label == "writer"
            if "previous" not in data:
                assert task not in str(data)
            if "index" in data:
                assert {row[1] for row in data["index"]} == set(sources)
                picks = [dict(id=row[0], anchors=["int"]) for row in data["index"] if row[1] in initial]
                return dict(groups=[dict(question="어떤 자료인가?", picks=picks)])
            if "findings" in data:
                assert architecture
                if data["previous"]:
                    assert data["findings"][0]["added"] == [3]
                    assert data["concepts"][2]["files"] == ["usage.cc"]
                    return final
                return dict(purpose="선언", components=final["components"][:1], relations=[],
                            gaps=[dict(question="사용처는?", reason="미확인", concepts=[1], terms=["Message"])])
            if "candidates" in data:
                assert [row["path"] for row in data["candidates"]] == ["usage.cc"]
                return dict(picks=[dict(id=1, anchors=["Message"])])
            if "gap" in data:
                assert data["windows"] == [dict(id=1, text=sources["usage.cc"])]
                return dict(remaining="", concepts=[dict(name="인스턴스", principle="항목 선언", example="item",
                    limit="사용 미확인", evidence=[dict(id=1, quote=anchors["usage.cc"][0])])])
            if "windows" in data:
                assert data["windows"] == initial
                return dict(concepts=[dict(name=n, principle="저장", example="선언", limit="미실행",
                                           evidence=evidence) for n in ("표현", "타입")])
            if "revision_requests" in data:
                check_model(data)
                assert "evidence" not in str(data)
                revised = directory.parent.name == "plan-2"
                assert ("previous" in data) == revised
                assert data["revision_requests"] == ([issue] if revised else [])
                section = dict(title="무엇을 저장할까?", goal="자료형 확인" if revised else "전체 분석",
                               task=task, concepts=[1, 2, 3] if architecture else [1, 2],
                               requires=[], transition="마무리")
                return dict(title="자료 구조", premise="어떻게 표현할까요?", chapters=[section], deferred=[])
            if "sources" in data:
                assert data["sources"] == sources and "자료형 확인" in data["goal"]
                assert data.get("architecture") == chapter.get("architecture")
                return dict(problem="표현", concepts=[dict(name="값", role="저장", files=[selected])],
                            findings=[dict(kind="implementation", claim="선언", counterexample="없음",
                                           files=[selected])], unknowns=[])
            assert "knowledge" in data
            return dict(title="타입", plan="정리", opening="자료형이 값을 표현합니다.", sections=[dict(
                heading="값", lead="선언을 봅니다.", findings=[1], nodes=["선언", "값"],
                edges=[dict(start=1, end=2, label="표현")], visual_reason="관계", explanation="저장합니다.")])
        return ask

    monkeypatch.setattr(study, "load", profile)
    monkeypatch.setattr(study, "caller", caller)
    monkeypatch.setattr(sys, "argv", ["study", "--architecture" if architecture else "--discover",
                                     "--config", str(args.config), "--review-config", str(args.review_config),
                                     "--repo", str(tmp_path), "--commit", args.commit, "--out", str(out),
                                     "--rounds", "4" if architecture else str(rounds), "--jobs", "2"])
    assert study.main() == (1 if rounds == 1 else 0)
    assert (out / "architecture.md").exists() == architecture
    assert (out / "architecture.json").exists() == architecture
    assert json.loads((out / "plan-1/review.json").read_text(encoding="utf-8"))["issues"] == [issue]
    if rounds == 1:
        assert not list(out.glob("chapter-*.json")) and not (out / "outline.md").exists()
        return
    toc = (out / "outline.md").read_text(encoding="utf-8")
    assert "자료형 확인" in toc and task not in toc and selected not in toc
    chapter = json.loads(args.study.read_text(encoding="utf-8"))
    assert chapter["source_commit"] == args.commit
    assert chapter["anchors"] == anchors
    assert ("architecture" in chapter) == architecture
    assert ("positions" in chapter) == architecture
    if architecture:
        assert chapter["positions"] == {
            path: [sources[path].index(q) for q in quotes] for path, quotes in anchors.items()}
        result = json.loads((out / "architecture.json").read_text(encoding="utf-8"))
        assert result["source_commit"] == args.commit and result["model"] == final
        assert result["concepts"][2]["evidence"] == [dict(file="usage.cc", quote=anchors["usage.cc"][0])]
        assert chapter["architecture"]["relations"] == [
            dict(source="자료형", target="저장소", contract="형식 지정", condition="선언 시")]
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


def test_chapter_preserves_later_occurrence_and_rejects_stale_positions():
    from sdd.design_study.explore import quoted_spans

    quote = "cancel();"
    text = "if (stopped) cancel();" + " " * 2000 + "if (expired) cancel();"
    second = text.rindex(quote)
    spans = quoted_spans(text, [quote], 512, [second])
    assert len(spans) == 1 and "expired" in text[slice(*spans[0])] and spans[0][0] > 22
    assert len(quoted_spans(text, [quote, quote], 512, [text.index(quote), second])) == 2
    for positions in ([second - 1], [False], [], [-1], [second, second]):
        with pytest.raises(ValueError, match="근거"):
            quoted_spans(text, [quote], 512, positions)
