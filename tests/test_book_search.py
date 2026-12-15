import json
import re
from urllib.parse import urljoin

import pytest

from sdd import site_config
from sdd.design_study.book_search import combine_search


@pytest.fixture
def stage(tmp_path):
    for lang, prefix in (("ko", ""), ("en", "en/")):
        for book in ("", "book/"):
            root = tmp_path / book / prefix
            assets = root / "assets"
            assets.mkdir(parents=True)
            source = "../assets/site.js" if prefix else "assets/site.js"
            config = site_config.script(dict(root="./", language=lang, terms="abc"))
            name = "chapter-01.html" if book else "index.html"
            html = config + f'<script defer src="{source}?v=old"></script>'
            (root / name).write_text(html, encoding="utf-8")
            (root / "unmounted.html").write_text(html, encoding="utf-8")
            glossary = ("../../en/" if prefix else "../") if book else ""
            rows = [dict(title=lang, page=name, url=name + "#heading%20id"),
                    dict(title="Camera", page="Glossary", url=glossary + "glossary.html#term-camera")]
            if not book:
                rows.append(dict(title="C::run", page=name, url="archive/index.html#symbol-ab", kind="symbol"))
            (assets / "search.json").write_text(json.dumps(rows), encoding="utf-8")
    (tmp_path / "assets/site.js").write_bytes(b"legacy")
    return tmp_path


def _run(stage):
    combine_search(stage, {"ko": ["index.html"], "en": ["index.html"]}, ["chapter-01.html"])


def test_bilingual_search_keeps_legacy_indexes_and_rebases_links(stage):
    originals = {p: p.read_bytes() for p in stage.rglob("*") if p.name in {"site.js", "search.json", "unmounted.html"}}
    _run(stage)
    first = {p: p.read_bytes() for p in stage.rglob("*") if p.is_file()}
    _run(stage)
    assert first == {p: p.read_bytes() for p in stage.rglob("*") if p.is_file()}
    assert all(p.read_bytes() == content for p, content in originals.items())
    base = "https://example.test/docs/"
    for language, prefix in (("ko", ""), ("en", "en/")):
        for book in ("", "book/"):
            root = stage / book / prefix
            rows = json.loads((root / "assets/combined-search.json").read_text(encoding="utf-8"))
            assert [urljoin(base + book + prefix, r["url"]) for r in rows] == [
                base + prefix + "index.html#heading%20id",
                base + prefix + "glossary.html#term-camera",
                base + "book/" + prefix + "chapter-01.html#heading%20id",
                base + prefix + "archive/index.html#symbol-ab",
            ]
            assert rows[-1]["kind"] == "symbol"
            assert rows[0]["title"] == rows[2]["title"] == language
            name = "chapter-01.html" if book else "index.html"
            html = (root / name).read_text(encoding="utf-8")
            config, _ = site_config.read(html, name)
            assert config["terms"] == "abc" and config["searchIndex"].startswith("assets/combined-search.json?v=")
            path = re.search(r'src="([^"]+)\?v=[0-9a-f]+"', html)[1]
            assert (root / path).resolve() == stage / book / "assets/combined-site.js"
            script = (root / path).read_text(encoding="utf-8")
            assert "config.searchIndex || 'assets/search.json'" in script


@pytest.mark.parametrize("link", ["https://elsewhere/", "/private", "../../escaped.html", "a\\b.html",
                                  "//host/", "%2e%2e/index.html"])
def test_reject_unexpected_search_destinations(stage, link):
    (stage / "assets/search.json").write_text(json.dumps([{"url": link}]), encoding="utf-8")
    with pytest.raises(ValueError):
        _run(stage)
