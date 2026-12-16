from dataclasses import replace
from types import SimpleNamespace

import pytest

from sdd import site_config, site_pdf
from sdd.config import SiteConfig
from sdd.design_study.book_downloads import build_downloads


COMMIT = "a" * 40
URL = "https://example.test/docs/book/"
PLAN = {"index.md": "unused source", "chapter-01.md": "unused source"}


@pytest.fixture
def site(tmp_path):
    for prefix, language, root in (("", "ko", "./"), ("en/", "en", "../")):
        folder = tmp_path / prefix
        folder.mkdir(exist_ok=True)
        settings = site_config.script(dict(root=root, mermaid="assets/mermaid/main.mjs", language=language))
        for name in ("index", "chapter-01"):
            html = (
                f'<link rel="stylesheet" href="{root}assets/reading.css"><button id="search-open"></button>'
                f'<main id="main"><article><h1>{language} {name}</h1>'
                '<a href="chapter-01.html#start">read</a><h2 id="start">Start</h2>'
                '<details><summary>Review</summary><p>result</p></details>'
                '<pre class="mermaid">flowchart TD\na --&gt; b</pre>'
                f'</article><nav class="pagination"></nav></main>{settings}'
            )
            (folder / (name + ".html")).write_text(html, encoding="utf-8")
    return SimpleNamespace(site=SiteConfig(public_url=URL, title="Design"))


def test_exports_both_languages_from_final_pages(tmp_path, site):
    build_downloads(tmp_path, site, PLAN, PLAN, COMMIT)
    for prefix, language in (("", "ko"), ("en/", "en")):
        folder = tmp_path / prefix
        full = (folder / "download/full.md").read_text(encoding="utf-8")
        assert COMMIT in full and f"{URL}{prefix}" in full and "unused source" not in full
        assert f"# {language} index" in full and f"# {language} chapter-01" in full
        assert full.count("```mermaid") == 2 and "(#d2-start)" in full
        page = (folder / "download/pages/index.md").read_text(encoding="utf-8")
        assert f"{URL}{prefix}chapter-01.html#start" in page and "# " + language + " chapter-01" not in page
        assert "<details open>" in page and "result" in page
        menu = (folder / "index.html").read_text(encoding="utf-8")
        assert 'href="download/pages/index.html?print"' in menu and 'href="download/full.md"' in menu


def test_inserted_chapter_keeps_reading_order_in_both_downloads(tmp_path, site):
    plan = {**PLAN, "chapter-03.md": "", "chapter-02.md": ""}
    for folder in (tmp_path, tmp_path / "en"):
        text = (folder / "chapter-01.html").read_text(encoding="utf-8")
        for stem in ("chapter-02", "chapter-03"):
            (folder / (stem + ".html")).write_text(text.replace("chapter-01", stem), encoding="utf-8")
    with pytest.raises(ValueError, match="순서"):
        build_downloads(tmp_path, site, plan, {**PLAN, "chapter-02.md": "", "chapter-03.md": ""}, COMMIT)
    for bad in ({"chapter-01.md": "", "index.md": ""}, {**PLAN, "chapter-03.md": ""}):
        with pytest.raises(ValueError, match="순서"):
            build_downloads(tmp_path, site, bad, bad, COMMIT)
    build_downloads(tmp_path, site, plan, plan, COMMIT)
    for folder in (tmp_path, tmp_path / "en"):
        for filename in ("full.md", "full.html"):
            full = (folder / "download" / filename).read_text(encoding="utf-8")
            assert full.index("chapter-01") < full.index("chapter-03") < full.index("chapter-02")


def test_static_pdf_uses_local_print_views(tmp_path, site, monkeypatch):
    site.site = replace(site.site, pdf_downloads=True)
    calls = []
    monkeypatch.setattr(site_pdf, "render_pdfs", lambda *args: calls.append(args))
    build_downloads(tmp_path, site, PLAN, PLAN, COMMIT)
    root, paths, url = calls[0]
    assert root == tmp_path and url == URL and len(paths) == 6
    for path in paths:
        html = (tmp_path / path).read_text(encoding="utf-8")
        config, _ = site_config.read(html, path)
        assert (tmp_path / path).parent.joinpath(config["root"]).resolve() == tmp_path
        assert config["mermaid"] == "assets/mermaid/main.mjs"
    menu = (tmp_path / "en/chapter-01.html").read_text(encoding="utf-8")
    assert 'href="download/pages/chapter-01.pdf" download=' in menu
    assert 'href="download/full.pdf" download=' in menu


def test_no_sharing_when_disabled(tmp_path, site):
    site.site = replace(site.site, full_document=False)
    build_downloads(tmp_path, site, PLAN, PLAN, COMMIT)
    assert not list(tmp_path.rglob("download"))
    assert "download-menu" not in (tmp_path / "index.html").read_text(encoding="utf-8")


def test_partial_edition_and_invalid_commit_fail_before_menu_injection(tmp_path, site):
    with pytest.raises(ValueError, match="커밋"):
        build_downloads(tmp_path, site, PLAN, PLAN, "main")
    with pytest.raises(ValueError, match="순서"):
        build_downloads(tmp_path, site, PLAN, {"index.md": ""}, COMMIT)
    (tmp_path / "en/chapter-01.html").unlink()
    with pytest.raises(ValueError, match="페이지"):
        build_downloads(tmp_path, site, PLAN, PLAN, COMMIT)
    assert not list(tmp_path.rglob("download"))
