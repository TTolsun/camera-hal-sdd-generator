from types import SimpleNamespace

import pytest

from sdd.design_study.publish_book import compatibility, menu, mount, primary_menu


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
