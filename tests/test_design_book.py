"""Exercise whole-book revision with the normal chapter writer and independent readers."""
import hashlib
import json
import sys
from types import SimpleNamespace as NS

import pytest

from sdd.design_study import __main__ as cli, book, explore


@pytest.mark.parametrize("case", ["pass", "blocked", "local", "repair", "regression", "error",
                                  "disconnected", "limit", "stale", "edited", "retry"])
def test_book(tmp_path, monkeypatch, case):
    edited = case in ("edited", "retry")
    repair = case in ("repair", "edited")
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
    if edited:
        from sdd.design_study import book_research, inventory
        from sdd.design_study.editor import REVIEW_INSTRUCTION, brief_for

        edition = dict(opening="요청을 보냈다", throughline="완료 대기", payoff="반환 조건 판단",
                       chapters=[dict(chapter=i, focus=i, role=f"역할 {i}", scene=f"장면 {i}",
                                      bridge=f"연결 {i}", format="사례 추적" if i == 1 else "조건 비교")
                                 for i in (1, 2, 3)])
        expanded = {"a.cpp": "void run();", "b.cpp": "if (ready) submit();"}
        gap = dict(question="언제 제출하나?", reason="조건 미확인", terms=["submit"])
        decision = dict(constraint="준비 여부", choice="준비 후 제출", basis="inferred",
                        evidence=[dict(file="b.cpp", quote=expanded["b.cpp"])], alternatives=[])
        files = {path: dict(symbols=["submit"], includes=[]) for path in expanded}
        monkeypatch.setattr(inventory, "inventory", lambda *_: dict(files=files))

        def corpus(repo, sha, paths, mode):
            assert sha == commit and mode == "source"
            return {p: expanded[p] for p in paths}

        monkeypatch.setattr(book_research, "corpus", corpus)

    def caller(agent, directory):
        assert case != "stale"
        revision = "pass-2" in directory.parts
        chapter = next((int(p[-2:]) for p in directory.parts if p.startswith("chapter-")), None)

        def ask(system, data, schema):
            if agent.label == "writer":
                assert "비공개" not in str(data)
                if edited:
                    if directory.name == "editor":
                        return edition
                    if directory.name == "decision":
                        if revision or (case == "retry" and "b.cpp" in data["sources"]):
                            assert data["sources"] == expanded
                            return dict(decisions=[decision], gaps=[])
                        assert data["sources"] == {"a.cpp": "void run();"}
                        return dict(decisions=[], gaps=[gap] if chapter == 2 else [])
                    if directory.name == "search":
                        assert chapter == 2 and data["gap"] == gap
                        assert [c["path"] for c in data["candidates"]] == ["b.cpp"]
                        return dict(picks=[dict(id=1, anchors=["submit"])])
                    if directory.name == "reconsider":
                        assert data["sources"] == expanded
                        assert data["knowledge"]["findings"][0]["files"] == list(expanded)
                        return dict(decisions=[decision], gaps=[])
                    assert data["book"]["edition"] == brief_for(edition, chapter)
                brief = data["book"]
                assert brief["chapter"] == chapter and len(brief["contents"]) == 3
                assert brief["assigned"] == [principles[chapter - 1]]
                assert brief["contents"][0]["topics"] == ["주제 1"]
                if revision and case == "retry":
                    assert chapter == 2
                    if "previous" in data:
                        assert data["feedback"].count("재검토") == 2
                        assert data["previous"].startswith("# 초안 2")
                elif revision:
                    assert chapter == 2 and brief["original"].startswith("# 초안 2")
                    assert brief["related"][0]["article"].startswith("# 초안 1")
                    assert len(brief["requests"]) == 3
                if "sources" in data:
                    if edited and "b.cpp" in data["sources"]:
                        assert data["sources"] == expanded and (revision or case == "retry" or gap["question"] in data["goal"])
                    return dict(problem="요청", concepts=[dict(name="처리", role="실행", files=["a.cpp"])],
                                findings=[dict(kind="implementation", claim="실행", counterexample="없음",
                                               files=list(data["sources"]))], unknowns=[])
                if edited:
                    assert data["knowledge"]["design"] == dict(decisions=[decision] if chapter == 2 else [], gaps=[])
                if case == "disconnected" and chapter == 1 and directory.parent.name == "2":
                    assert "연결" in data["feedback"]
                missing = case == "disconnected" and chapter == 1 and directory.parent.name == "1"
                return dict(title="수정본" if revision else f"초안 {chapter}", plan="흐름", opening="입력을 받아 결과를 만듭니다.",
                            sections=[dict(heading="대기", lead="입력", explanation="처리", findings=[1],
                                           nodes=list("abcde") if case == "limit" else ["입력", "완료"],
                                           edges=[] if missing else [dict(start=1, end=2, label="실행")],
                                           visual_reason="순서")])
            assert agent.label == "judge"
            if "articles" in data:
                reviews.append(data)
                if edited:
                    assert data["edition"] == edition and REVIEW_INSTRUCTION in system
                assert data["principles"] == principles
                assert "비공개" not in str(data) and len(data["articles"]) == 3
                if case == "error":
                    raise RuntimeError("CLI failed")
                issues = [dict(kind=k, chapter=2, related=[1], reason="중복", revision="구분")
                          for k in ("duplicate", "gap", "contradiction")]
                return dict(issues=[] if case in ("pass", "disconnected", "retry") or (revision and repair) else issues,
                            rationale="검토", coverage=[dict(chapter=i, finding="확인") for i in (1, 2, 3)])
            if "task" in data:
                assert data["task"] == chapters[chapter-1]["task"]
                return dict(solved=True, oriented=True, orientation="역할 확인", role="독자", answer="동작", basis="입력")
            if edited:
                assert data["sources"] == (expanded if chapter == 2 else {"a.cpp": "void run();"})
            fail = chapter == 2 and (case == "local" or (case == "regression" and revision)
                                     or (case == "retry" and not revision))
            return dict(task_1=dict(resolved=True, outcome="analysis" if fail else "pass", file="a.cpp",
                                    reason="근거", revision="재검토" if fail else ""))
        return ask

    monkeypatch.setattr(cli, "caller", caller)
    monkeypatch.setattr(sys, "argv", ["study", "--book", str(tmp_path), "--repo", str(tmp_path),
                                      "--out", str(out), "--config", "writer", "--review-config", "judge",
                                      "--commit", commit, "--jobs", "3", "--rounds", "2",
                                      *(["--edit"] if edited else [])])
    if case in ("limit", "stale"):
        with pytest.raises(ValueError, match="노드|stale"):
            cli.main()
        assert not reviews and not (out / "book.md").exists()
        return
    if case == "retry":
        assert cli.main() == 0
        assert len(reviews) == 1 and (out / "book.md").exists()
        assert [p.name for p in (out / "pass-2").glob("chapter-*")] == ["chapter-02"]
        return
    if case == "error":
        with pytest.raises(RuntimeError, match="CLI failed"):
            cli.main()
    else:
        assert cli.main() == (0 if repair or case in ("pass", "disconnected") else 1)
    if repair or case in ("pass", "disconnected"):
        final = (out / "book.md").read_bytes()
        manifest = json.loads((out / "book.json").read_text(encoding="utf-8"))
        assert hashlib.sha256(final).hexdigest() == manifest["sha256"]
        assert manifest["passes"] == len(reviews) == (2 if repair else 1)
        for record in manifest["chapters"].values():
            assert hashlib.sha256((out / record["origin"] / "article.md").read_bytes()).hexdigest() == record["sha256"]
        if case == "disconnected":
            assert (out / "pass-1/chapter-01/1/draft-error.json").exists()
        if repair:
            assert "수정본" in final.decode() and "초안 2" not in final.decode()
            assert [p.name for p in (out / "pass-2").glob("chapter-*")] == ["chapter-02"]
            assert reviews[1]["articles"][1]["body"].startswith("# 수정본")
            assert manifest["chapters"]["1"]["origin"].startswith("pass-1/")
        if edited:
            assert json.loads((out / "edition.json").read_text(encoding="utf-8")) == edition
            for i in (1, 2):
                folder = out / f"pass-{i}/chapter-02/1"
                evidence = json.loads((folder / "evidence.json").read_text(encoding="utf-8"))
                assert evidence["source_commit"] == commit
                assert evidence["ranges"]["b.cpp"] == [[0, len(expanded["b.cpp"])]]
                assert evidence["sha256"]["b.cpp"] == hashlib.sha256(expanded["b.cpp"].encode()).hexdigest()
                if i == 1:
                    assert json.loads((folder / "search.json").read_text(encoding="utf-8"))["gap"] == gap
                else:
                    assert not (folder / "search.json").exists()
                assert json.loads((folder / "decisions.json").read_text(encoding="utf-8"))["decisions"] == [decision]
    else:
        assert not (out / "book.md").exists() and not (out / "book.json").exists()
        assert len(reviews) == {"local": 0, "regression": 1, "blocked": 2, "error": 1}[case]
