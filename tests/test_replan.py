import json
from types import SimpleNamespace as NS

import pytest

from sdd.design_study import replan, replanned_book
from sdd.design_study.__main__ import save


def test_reuse_checked_calls_only(tmp_path, monkeypatch):
    def caller(agent, path):
        path.mkdir()
        def ask(system, payload, schema):
            (path / "001_study.md").write_text(f"<!-- system -->\n{system}\n\n<!-- user -->\n" + json.dumps(payload))
            save(path / "001_study.schema.json", schema)
            save(path / "001_study.response.md", {"done": True})
            return {"done": True}
        return ask

    monkeypatch.setattr(replan, "caller", caller)
    args = ("review", {"source": "x"}, {"type": "object"})
    assert replan.archived(None, tmp_path)(*args) == {"done": True}
    monkeypatch.setattr(replan, "caller", lambda *_: pytest.fail("Unexpected CLI"))
    assert replan.archived(None, tmp_path)(*args) == {"done": True}
    with pytest.raises(FileNotFoundError):
        replan.archived(None, tmp_path, verify=True)("changed", *args[1:])
    save(tmp_path / "call-1/accepted.json", {})
    with pytest.raises(RuntimeError):
        replan.archived(None, tmp_path, verify=True)(*args)


def test_invalid_cli_response_stops_before_editorial_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(replan, "caller", lambda *_: lambda *args: [])
    with pytest.raises(RuntimeError, match="CLI"):
        replan.archived(None, tmp_path)("write", {}, {"type": "object"})
    assert not (tmp_path / "call-1/accepted.json").exists()


def test_new_reading_order_and_reference_sources():
    plan = dict(chapters=[
        dict(path="chapter-03.html", sections=["2.2", "story"]),
        dict(path="chapter-02.html", sections=["2.1", "1.3"])])
    from sdd.design_study.origin_volume import section_links
    sources = section_links({"index.md": "", "chapter-01.md": "", "chapter-02.md": "## A\n## B"},
                            {"chapter-02.html": ["history/old"]}, {"chapter-02": " B "})
    refs = replanned_book.references(plan, sources, ["schema.yaml"])
    assert refs["chapter-02.html"] == []
    assert refs["chapter-03.html"] == ["history/old", "source/schema.yaml"]
    data = replanned_book.markdown({"index.md": "# Title", "chapter-03.md": "# Before\n\nA",
                                    "chapter-02.md": "# After\n\nB"}, 5)
    assert data.index(b"## Before") < data.index(b"## After")
    assert b"1. Before" not in data


@pytest.mark.parametrize("failures", [0, 6])
def test_edit_review_and_replay(tmp_path, failures):
    save(tmp_path / "base.json", {"test": True})
    (tmp_path / "README.md").write_text("style")
    cfg = NS(agent="writer", visuals=NS(max_nodes=2), style_dir=tmp_path)
    review = NS(agent="judge")
    original = {"index.md": "# Intro", "chapter-01.md": "# Old\n\n## Why\n\nFirst.\n\n## How\n\nThen.\n"}
    nav = dict(pages=[dict(path="index.html", group="start"), dict(path="chapter-01.html", group="start")])
    plan = dict(owner="chapter-01.html", rationale="explain", chapters=[dict(path="chapter-01.html",
                group="start", title="New", ko="새 질문", en="New", sections=["1.2", "story", "1.1"])])
    draft = dict(sections=[dict(heading=title, paragraphs=["Story."], nodes=[], edges=[], visual_reason="simple",
                               evidence=[dict(file="guide.md", quote="fact")]) for title in ["Failure", "Choice"]])

    def ask_at(agent, folder):
        def ask(system, payload, schema):
            if folder.name == "planning":
                return plan
            if folder.name == "generation":
                attempt = int(folder.parent.name.split("-")[1])
                if attempt <= failures:
                    folder.mkdir(parents=True, exist_ok=True)
                    return dict(sections=[dict(s, evidence=[dict(file="guide.md", quote="missing")])
                                          for s in draft["sections"]])
                if failures:
                    assert payload["feedback"]["previous"]["sections"][0]["evidence"][0]["quote"] == "missing"
                return draft
            if folder.name.startswith("bridge"):
                return dict(edits=[dict(id=1, text="Then we check.")])
            assert agent == "judge"
            if folder.name == "volume":
                assert "Then we check." in payload["articles"]["chapter-01.md"]
                return dict(coverage=["chapter-01.md"], issues=[], rationale="checked")
            assert folder.name == "review"
            return dict(issues=[], rationale="ok")
        return ask

    args = (tmp_path, cfg, review, original, nav, {}, dict(question="what?"), {"guide.md": "fact"}, ask_at)
    pages, refs = replanned_book.edit(*args)
    assert pages["chapter-01.md"].index("## How") < pages["chapter-01.md"].index("## Failure")
    assert refs["chapter-01.html"] == ["source/guide.md"]
    assert replanned_book.edit(*args, verify=True) == (pages, refs)
    save(tmp_path / "navigation.json", {})
    with pytest.raises(ValueError):
        replanned_book.edit(*args, verify=True)
