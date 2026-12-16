from types import SimpleNamespace as NS

import pytest

from sdd.design_study import case_cycle, concept_volume as cv, edition_delta, problem_survey
from sdd.design_study.__main__ import save


def test_evidence_limit_on_resume_and_replay():
    assert cv._evidence_lines({}) == 8
    for limit in (8, 16, 24):
        assert cv._evidence_lines(dict(evidence_lines=limit)) == limit
    for invalid in (8.0, 12, None, "24"):
        with pytest.raises(ValueError, match="근거"):
            cv._evidence_lines(dict(evidence_lines=invalid))


@pytest.mark.parametrize("repair", [False, True])
def test_rounds_read_updated_volume_and_replay(tmp_path, monkeypatch, repair):
    args = NS(rounds=3, width=1, phase="write", out=tmp_path, verify=False, commit="a"*40)
    cfg = NS(agent="author", visuals=NS(max_nodes=6))
    review = NS(agent="review")
    nav = {"pages": [dict(path="index.html", group="start"), dict(path="chapter-01.html", group="dev")]}
    book = {"index.md": "# Intro", "chapter-01.md": "# Initial\n\n## Old\n\nBody.\n"}
    problem = dict(question="Why?", anchor="chapter-01.md", file="example.cpp")
    save(tmp_path / "baseline.json", dict(rounds=3, width=1))
    monkeypatch.setattr(cv, "baseline", lambda *_: (args.commit, book.copy(), nav, {}, set()))
    monkeypatch.setattr(edition_delta, "check_delta", lambda *_, **kw: {})
    calls = []

    def survey(local, cfg, ko, paths, ask, previous):
        calls.append(len(previous))
        if not previous:
            return [problem]
        assert previous == [problem] and paths == {"example.cpp"}
        assert "New case." in ko[problem["anchor"]]
        return []

    monkeypatch.setattr(problem_survey, "survey", survey)
    item = dict(problem=problem, links=["source/example.cpp"], sources=["example.cpp"])
    case = dict(question="Why?", owner=problem["anchor"], story="## Problem\n\nNew case.")
    monkeypatch.setattr(case_cycle, "collect", lambda *_: [(item, case)])

    def archived(agent, root, *, verify):
        def ask(system, payload, schema):
            if root.name == "planning":
                assert agent == "author"
                if root.parent.name == "edit-2":
                    assert payload["feedback"]["issues"] == ["reorder"]
                return dict(chapters=[dict(path="chapter-01.html", title="Design", ko="설계", en="Design",
                            sections=[dict(id="1.2", heading="Failure"), dict(id="1.1", heading="Contract")])],
                            edits=[])
            if root.name == "polish-1":
                assert agent == "author" and payload["issues"] == ["reorder"]
                return dict(orders=[], boundaries=[], replacements=[dict(id="1.1", paragraphs=["One contract."],
                                                         covered_by="", reason="Overlap")])
            assert agent == "review"
            if root.name == "check-1":
                assert "One contract." in payload["articles"]["chapter-01.md"]
            return dict(coverage=["chapter-01.md"], rationale="Reviewed",
                        issues=["reorder"] if root.parent.name == "edit-1" or repair and root.name == "review" else [])
        return ask
    monkeypatch.setattr(cv.replan, "archived", archived)
    pages, refs = cv.run(args, cfg, review)
    assert calls == [0, 1]
    assert pages[problem["anchor"]].index("Failure") < pages[problem["anchor"]].index("Contract")
    assert refs["chapter-01.html"] == ["source/example.cpp"]
    assert cv.read(tmp_path / "volume.json")["passes"] == 2
    assert bool(cv.read(tmp_path / "volume.json")["repairs"]) == repair
    args.concepts = tmp_path
    assert cv.publication(args, cfg, review) == (pages, refs)
    if not repair:
        previous = cv.read(tmp_path / "volume.json")
        previous.pop("repairs")
        save(tmp_path / "volume.json", previous)
        assert cv.publication(args, cfg, review) == (pages, refs)
    (tmp_path / "round-2/selection.json").unlink()
    with pytest.raises(FileNotFoundError):
        cv.publication(args, cfg, review)
    args.commit = "b"*40
    with pytest.raises(ValueError):
        cv.publication(args, cfg, review)


def test_one_question_per_chapter_in_priority_order(tmp_path, monkeypatch):
    items = [dict(anchor=name) for name in ("a", "a", "b", "c")]
    monkeypatch.setattr(problem_survey, "survey", lambda *_: items)
    selected, _ = cv.discover(NS(out=tmp_path, verify=False, width=2), None, {}, [], [], None)
    assert selected == [items[0], items[2]]
