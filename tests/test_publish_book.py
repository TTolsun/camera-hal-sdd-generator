import json
import sys
from types import SimpleNamespace

import pytest

from sdd.design_study.publish_book import compatibility, menu, mount, primary_menu
from sdd.config import SiteConfig
from sdd.design_study import publish_book


def test_primary_navigation_and_previous_addresses(tmp_path):
    groups = {"start": {"ko": "시작하기", "en": "Start Here"}, "dev": dict(ko="Dev", en="Dev")}
    edition = SimpleNamespace(groups=groups)
    names = ["index.html", "chapter-01.html"]
    spec = dict(pages=[dict(group=k, path=p, ko="구조", en="Architecture")
                       for k, p in zip(groups, names, strict=True)],
                titles=dict(ko="설계", en="Design"), source_commit="a" * 40)
    nav = primary_menu(edition, spec, names, "a" * 40)
    assert nav["ko"][0] == ("시작하기", "구조", "index.html")
    with pytest.raises(ValueError):
        primary_menu(edition, spec, names[::-1], "a" * 40)
    with pytest.raises(ValueError):
        primary_menu(edition, spec, names, "b" * 40)
    for folder in (tmp_path, tmp_path / "en"):
        folder.mkdir(exist_ok=True)
        for name in names:
            (folder / name).write_text("new")
    compatibility(tmp_path, ["index.html", "en/old.html", "reader-archive/other.html"], names,
                  {"chapter-01.html": ["old"]})
    assert (tmp_path / "index.html").read_text() == "new"
    assert 'url=chapter-01.html' in (tmp_path / "en/old.html").read_text()
    assert 'url=../index.html' in (tmp_path / "reader-archive/other.html").read_text()
    assert 'url=../../en/chapter-01.html' in (tmp_path / "book/en/chapter-01.html").read_text()


def test_shared_sidebar_preserves_groups_and_resolves_language(tmp_path):
    edition = SimpleNamespace(groups={"start": {"ko": "시작하기", "en": "Start Here"}},
                              pages=[dict(path="index.md", group="start")])
    pages = [dict(path=name, group="start", ko="소개", en="A & B")
             for name in ("index.html", "book/index.html")]
    navigation = dict(pages=pages, source_commit="a" * 40)
    legacy, validated = menu(edition, navigation, ["index.html"], "a" * 40)
    (tmp_path / "en").mkdir()
    page = tmp_path / "en/index.html"
    article = '<h1>Start</h1><article><p>Reviewed text</p></article></main>'
    page.write_text('<aside id="sidebar"><nav aria-label="Menu"></nav></aside>'
                    '<main id="main"><p class="breadcrumb">Start</p>' + article, encoding="utf-8")
    for _ in range(2):
        assert mount(tmp_path, edition, validated, legacy, "en") == [
            ("Start Here", "A & B", "../../en/index.html"), ("Start Here", "A & B", "index.html")]
        doc = page.read_text(encoding="utf-8")
        assert doc.endswith("</p>" + article)
        assert '<p class="breadcrumb">Start <span>·</span> <a class="design-book"' in doc
        assert doc.count('href="../book/en/index.html"') == 2
        assert doc.count('aria-current="page"') == 1
        assert "<summary>Start Here</summary>" in doc and "A &amp; B" in doc
    for field, value in (("path", "../other.html"), ("group", "another"), ("en", "")):
        invalid = dict(navigation, pages=[pages[0], dict(pages[1], **{field: value})])
        with pytest.raises(ValueError):
            menu(edition, invalid, ["index.html"], "a" * 40)
    with pytest.raises(ValueError):
        menu(edition, navigation, ["index.html"], "b" * 40)


@pytest.mark.parametrize("mode", ["legacy", "github", "gitlab", "changed", "replan", "concepts"])
def test_publish_origins(tmp_path, monkeypatch, mode):
    commit = "a" * 40
    base = {"index.md": "Intro", "chapter-01.md": "Original"}
    edited = dict(base, **{"chapter-01.md": "Edited"})
    references = {"chapter-01.html": ["history/" + "b" * 40]}
    repo = "https://github.com/example/repo"
    site = SiteConfig(source_url=repo, source_link="gitlab" if mode == "gitlab" else "github",
                      full_document=False)
    cfg = SimpleNamespace(agent=SimpleNamespace(kind="cli"), site=site, root=tmp_path,
                          visuals=SimpleNamespace(max_nodes=7))
    edition = SimpleNamespace(groups={"start": dict(ko="시작", en="Start")})
    monkeypatch.setattr(publish_book.reader_edition, "load", lambda _: edition)
    monkeypatch.setattr(publish_book, "load", lambda *a, **kw: cfg)
    monkeypatch.setattr(publish_book, "articles", lambda *_: base)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "site").mkdir()
    (tmp_path / "site/site-manifest.json").write_text('{"schema": 1, "outputs": {}}')
    (tmp_path / "book").mkdir()
    (tmp_path / "book/book.md").write_text("Original")
    spec = dict(primary=True, titles=dict(ko="설계", en="Design"), aliases={}, source_commit=commit,
                pages=[dict(path=p.replace(".md", ".html"), group="start", ko="설계", en="Design") for p in base])
    (tmp_path / "navigation").write_text(json.dumps(spec))
    folder = tmp_path / "origins"
    folder.mkdir()
    record = folder / "origins.json"
    record.write_text("reviewed")
    (folder / "edition.json").write_text("{}")

    def load_volume(path, ko, revision, limit):
        assert mode != "legacy"
        assert (path.resolve(), ko, revision, limit) == (folder, base, commit, 7)
        return edited, references

    def translate(ko, *_, concepts=False):
        assert concepts == (mode == "concepts")
        assert ko == (base if mode == "legacy" else edited)
        if mode == "changed":
            record.write_text("replaced")
        return ko

    def pages(stage, settings, ko, en, revision, nav, primary):
        assert primary.references == ({} if mode == "legacy" else references)
        assert primary.source_url == (repo if mode in ("github", "replan", "concepts") else "")
        for lang, source in (("", ko), ("en", en)):
            (stage / lang).mkdir(parents=True, exist_ok=True)
            for path, text in source.items():
                (stage / lang / path.replace(".md", ".html")).write_text(text)

    monkeypatch.setitem(sys.modules, "sdd.design_study.origin_volume",
                        SimpleNamespace(load_volume=load_volume, edition_identity=lambda *_: {}))
    monkeypatch.setattr(publish_book, "translate_pages", translate)
    monkeypatch.setattr(publish_book, "build_pages", pages)
    argv = ["publish_book", "--commit", commit]
    for option in ("config", "review-config", "site", "navigation", "book", "translations", "out"):
        argv.extend(["--" + option, option])
    if mode == "replan":
        (folder / "navigation.json").write_text(json.dumps(spec))
        (folder / "replan.json").write_text("approved")
        monkeypatch.setitem(sys.modules, "sdd.design_study.replan",
                            SimpleNamespace(publication=lambda *_: (edited, references)))
        argv.extend(["--replan", "origins", "--repo", "repo"])
    elif mode == "concepts":
        (folder / "navigation.json").write_text(json.dumps(spec))
        (folder / "volume.json").write_text("reviewed")
        (folder / "book.md").write_text("New")
        monkeypatch.setitem(sys.modules, "sdd.design_study.concept_volume",
                            SimpleNamespace(publication=lambda *_: (edited, references)))
        argv.extend(["--concepts", "origins", "--repo", "repo"])
    elif mode != "legacy":
        argv.extend(["--origins", "origins"])
    monkeypatch.setattr(sys, "argv", argv)
    if mode == "changed":
        with pytest.raises(ValueError, match="변경"):
            publish_book.main()
        assert not (tmp_path / "out").exists()
        return
    publish_book.main()
    parent = publish_book.read(tmp_path / "out/site-manifest.json")
    child = publish_book.read(tmp_path / "out/book/site-manifest.json")
    expected = None if mode in ("legacy", "replan", "concepts") else publish_book.digest(record)
    if mode == "concepts":
        assert parent["inputs"]["design_book"]["concepts"] == child["concepts"] == publish_book.digest(record)
        assert child["manuscript"] == publish_book.digest(folder / "book.md")
    if mode == "replan":
        assert parent["inputs"]["design_book"]["replan"] == child["replan"] == publish_book.digest(folder / "replan.json")
    assert parent["inputs"]["design_book"].get("origins") == child.get("origins") == expected
    assert not (tmp_path / "out/origins.json").exists()
