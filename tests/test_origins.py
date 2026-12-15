"""Exercise research, second searches and publication against real archived inputs."""
import json
from types import SimpleNamespace as NS

import pytest

from sdd.design_study import origins, origin_volume
from sdd.design_study.__main__ import save


def test_edition_binds_style_and_exclusions(tmp_path):
    cfg = NS(agent=NS(), visuals=NS(max_nodes=8), style_dir=tmp_path, exclude=[])
    def identity():
        return origin_volume.edition_identity("a" * 40, "original", cfg, cfg)
    style = tmp_path / "README.md"
    style.write_text("first")
    original = identity()
    cfg.exclude.append("docs/private/*")
    assert original != identity()
    cfg.exclude.clear()
    style.write_text("second")
    assert original != identity()


def test_retry_scope_independent_of_selected_chapters():
    def choice(key):
        return (dict(choice=[dict(evidence=[dict(file=key)])]),)
    sample = {2: choice("A"), 3: choice("A")}
    assert origins.followups(sample) == origins.followups({1: choice("B"), **sample}) == {3: {"A"}}


def test_guards_and_pinned_code(monkeypatch, tmp_path):
    args = NS(commit="a" * 40, book=tmp_path, repo=tmp_path)
    cfg = NS(exclude=[])
    item = dict(origin=".", sha256=origins.fingerprint("text"))
    proof = dict(source_commit=args.commit, ranges={"a.cpp": [[2, 5]]},
                 sha256={"a.cpp": origins.fingerprint("abc")})
    origins.pin_data(tmp_path / "evidence.json", proof)
    monkeypatch.setattr(origins, "corpus", lambda *args: {"a.cpp": "  abc;"})
    assert origins.chapter_input(args, cfg, 1, item, "text") == {"a.cpp": "abc"}
    with pytest.raises(ValueError):
        origins.chapter_input(args, cfg, 1, item, "changed")
    with pytest.raises(ValueError):
        origins.pin_data(tmp_path / "evidence.json", {})
    cfg.exclude = ["*.cpp"]
    with pytest.raises(ValueError):
        origins.chapter_input(args, cfg, 1, item, "text")


def test_broaden_then_examine_document_only(tmp_path, monkeypatch):
    query = dict(question="왜?", terms=["one", "two", "three"])
    cfg = NS(agent=NS(max_input_chars=50000))
    monkeypatch.setattr(origins, "caller", lambda *args: lambda *args: query)
    monkeypatch.setattr(origins, "research", lambda *args: {"history/key": "change", "design/b": "two"})
    calls = []

    def decide(path, sources, records, scope, agent):
        calls.append(records)
        return {"choice": []}

    monkeypatch.setattr(origins, "decision", decide)
    path, docs, _, _ = origins.broaden(None, cfg, tmp_path, "article", {}, {"design/a": "one"},
                                       dict(chapter=1, goal="test"), set())
    assert path.name == "guidance" and len(calls) == 2
    assert docs == {"design/a": "one", "design/b": "two"}


def test_review_then_publish_with_tamper_checks(tmp_path, monkeypatch):
    path = tmp_path / "chapter-01"
    path.mkdir()
    args = NS(out=tmp_path, commit="a" * 40)
    cfg = NS(agent=None, visuals=NS(max_nodes=12))
    save(tmp_path / "edition.json", dict(commit=args.commit))
    save(path / "story.json", dict(attempt=1, scope=dict(chapter=1)))
    save(path / "records.json", {})
    (path / "story-1").mkdir()
    save(path / "story-1/draft.json", dict(heading="Why"))
    original = {"index.md": "# Book", "chapter-01.md": "# Chapter\n\nOriginal\n"}
    revised = "# Chapter\n\nOriginal\n\n## Why\n\nBecause.\n"
    monkeypatch.setattr(origin_volume, "load_story", lambda *args: (revised, ["design/a.md"]))

    def caller(agent, folder):
        def ask(system, payload, schema):
            folder.mkdir()
            result = dict(coverage=[1], issues=[], rationale="checked")
            save(folder / "001_study.response.md", result)
            (folder / "001_study.md").write_text("system\n<!-- user -->\n" + json.dumps(payload))
            return result
        return ask

    pages, refs = origin_volume.finalize(args, cfg, cfg, original, {1: (path,)}, caller, save)
    assert pages["chapter-01.md"] == revised
    assert refs == {"chapter-01.html": ["design/a.md"]}
    assert "### Why" in (tmp_path / "book.md").read_text()
    with pytest.raises(ValueError):
        origin_volume.load_volume(tmp_path, original, "b" * 40, 12)
    with pytest.raises(ValueError):
        origin_volume._check(dict(coverage=[1], issues=[], rationale="checked"), [1, 2])
    (tmp_path / "book.md").write_text("changed")
    with pytest.raises(ValueError):
        origin_volume.load_volume(tmp_path, original, args.commit, 12)
