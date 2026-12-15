"""Exercise whole-book revision with the normal chapter writer and independent readers."""
import hashlib
import json
import sys
from types import SimpleNamespace as NS

import pytest

from sdd.design_study import __main__ as cli, book, explore


@pytest.mark.parametrize("case", ["pass", "blocked", "local", "repair", "regression", "error",
                                  "disconnected", "limit", "stale"])
def test_book(tmp_path, monkeypatch, case):
    out = tmp_path / "book"
    commit = "a" * 40
    chapters = [dict(title=f"장 {i}", goal=f"조건 {i}", transition="이음", task=f"비공개 과제 {i}",
                     requires=[1] if i > 1 else [], concepts=[i]) for i in (1, 2, 3)]
    outline = dict(title="정지", premise="왜?", chapters=chapters, deferred=[])
    model = dict(purpose="요청", components=[dict(name="접수", responsibility="제출", concepts=[1, 2, 3])],
                 relations=[], gaps=[])
    specs = [dict(source_commit=commit, goal=c["goal"], tasks=[c["task"]], files=["a.cpp"],
                  architecture=model, anchors={"a.cpp": ["run();"]}, positions={"a.cpp": [5]})
             for c in chapters]
    (tmp_path / "README.md").write_text("1. 규칙", encoding="utf-8")

    def config(path, **kw):
        return NS(agent=NS(kind="cli", label=path.name, max_input_chars=40000),
                  visuals=NS(max_nodes=4), style_dir=tmp_path, exclude=[])

    def windows(repo, sha, anchors, budget, *, exact, positions):
        if case == "stale" and anchors is specs[-1]["anchors"]:
            raise ValueError("stale")
        assert exact and positions == {"a.cpp": [5]} and sha == commit
        return {"a.cpp": "void run();"}, {"a.cpp": [[0, 11]]}

    principles = [dict(id=i, name=f"주제 {i}", principle=f"원리 {i}") for i in (1, 2, 3)]
    monkeypatch.setattr(book, "load_plan", lambda *args: (outline, model, specs, principles))
    monkeypatch.setattr(cli, "load", config)
    monkeypatch.setattr(explore, "read_windows", windows)
    reviews = []

    def caller(agent, directory):
        assert case != "stale"
        revision = "pass-2" in directory.parts
        chapter = next((int(p[-2:]) for p in directory.parts if p.startswith("chapter-")), None)

        def ask(system, data, schema):
            if agent.label == "writer":
                assert "비공개" not in str(data)
                brief = data["book"]
                assert brief["chapter"] == chapter and len(brief["contents"]) == 3
                assert brief["assigned"] == [principles[chapter - 1]]
                assert brief["contents"][0]["topics"] == ["주제 1"]
                if revision:
                    assert chapter == 2 and brief["original"].startswith("# 초안 2")
                    assert brief["related"][0]["article"].startswith("# 초안 1")
                    assert len(brief["requests"]) == 3
                if "sources" in data:
                    return dict(problem="요청", concepts=[dict(name="처리", role="실행", files=["a.cpp"])],
                                findings=[dict(kind="implementation", claim="실행", counterexample="없음",
                                               files=["a.cpp"])], unknowns=[])
                if case == "disconnected" and chapter == 1 and directory.parent.name == "2":
                    assert "연결" in data["feedback"]
                missing = case == "disconnected" and chapter == 1 and directory.parent.name == "1"
                return dict(title="수정본" if revision else f"초안 {chapter}", plan="흐름",
                            sections=[dict(heading="대기", lead="입력", explanation="처리", findings=[1],
                                           nodes=list("abcde") if case == "limit" else ["입력", "완료"],
                                           edges=[] if missing else [dict(start=1, end=2, label="실행")],
                                           visual_reason="순서")])
            assert agent.label == "judge"
            if "articles" in data:
                reviews.append(data)
                assert data["principles"] == principles
                assert "비공개" not in str(data) and len(data["articles"]) == 3
                if case == "error":
                    raise RuntimeError("CLI failed")
                issues = [dict(kind=k, chapter=2, related=[1], reason="중복", revision="구분")
                          for k in ("duplicate", "gap", "contradiction")]
                return dict(issues=[] if case in ("pass", "disconnected") or (revision and case == "repair") else issues,
                            rationale="검토", coverage=[dict(chapter=i, finding="확인") for i in (1, 2, 3)])
            if "task" in data:
                assert data["task"] == chapters[chapter-1]["task"]
                return dict(role="독자", answer="동작", basis="입력")
            fail = chapter == 2 and (case == "local" or (case == "regression" and revision))
            return dict(task_1=dict(outcome="analysis" if fail else "pass", file="a.cpp",
                                    reason="근거", revision="재검토" if fail else ""))
        return ask

    monkeypatch.setattr(cli, "caller", caller)
    monkeypatch.setattr(sys, "argv", ["study", "--book", str(tmp_path), "--repo", str(tmp_path),
                                      "--out", str(out), "--config", "writer", "--review-config", "judge",
                                      "--commit", commit, "--jobs", "3", "--rounds", "2"])
    if case in ("limit", "stale"):
        with pytest.raises(ValueError, match="노드|stale"):
            cli.main()
        assert not reviews and not (out / "book.md").exists()
        return
    if case == "error":
        with pytest.raises(RuntimeError, match="CLI failed"):
            cli.main()
    else:
        assert cli.main() == (0 if case in ("pass", "repair", "disconnected") else 1)
    if case in ("pass", "repair", "disconnected"):
        final = (out / "book.md").read_bytes()
        manifest = json.loads((out / "book.json").read_text(encoding="utf-8"))
        assert hashlib.sha256(final).hexdigest() == manifest["sha256"]
        assert manifest["passes"] == len(reviews) == (2 if case == "repair" else 1)
        for record in manifest["chapters"].values():
            assert hashlib.sha256((out / record["origin"] / "article.md").read_bytes()).hexdigest() == record["sha256"]
        if case == "disconnected":
            assert (out / "pass-1/chapter-01/1/draft-error.json").exists()
        if case == "repair":
            assert "수정본" in final.decode() and "초안 2" not in final.decode()
            assert [p.name for p in (out / "pass-2").glob("chapter-*")] == ["chapter-02"]
            assert reviews[1]["articles"][1]["body"].startswith("# 수정본")
            assert manifest["chapters"]["1"]["origin"].startswith("pass-1/")
    else:
        assert not (out / "book.md").exists() and not (out / "book.json").exists()
        assert len(reviews) == {"local": 0, "regression": 1, "blocked": 2, "error": 1}[case]
