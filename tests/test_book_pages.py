import json
from types import SimpleNamespace

import pytest

from sdd import site_config
from sdd.design_study.book_pages import build_pages
from sdd.export_site import MERMAID_ENTRY


@pytest.fixture
def cfg(tmp_path):
    directory = tmp_path / "legacy/assets/mermaid"
    directory.mkdir(parents=True)
    (directory / MERMAID_ENTRY).write_text("export default {}")
    return SimpleNamespace(root=tmp_path, site=SimpleNamespace(
        require_approval=False, mermaid_dir="legacy/assets/mermaid", mermaid=""),
        visuals=SimpleNamespace(max_nodes=1))


KO = {"index.md": "# 안내\n\n[개요](chapter-01.md)", "chapter-01.md": "# 구조\n\n## 흐름\n\nAPI"}
EN = {"index.md": "# Introduction\n\n[Start](chapter-01.md)", "chapter-01.md": "# Structure\n\n## Flow\n\nAPI"}
COMMIT = "a" * 40


def test_book_shell(tmp_path, cfg):
    root = tmp_path / "book"
    items = [{"names": ["API"], "id": "api", "term": "API", "definition": "Interface"}]
    nav = {}
    for lang, prefix, group in (("ko", "../", "설계"), ("en", "../../en/", "Design")):
        file = tmp_path / "legacy" / ("en" if lang == "en" else "") / "assets/glossary.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(items))
        nav[lang] = [(group, "Home", prefix + "index.html"), (group, "Book", "index.html"),
                     (group, "API", "chapter-01.html"), (group, "Terms", prefix + "glossary.html")]
    original = {**KO, "index.md": KO["index.md"] + "\n\n설계 본문"}
    build_pages(root, cfg, original, EN, COMMIT, nav)
    assert (root / "assets/mermaid" / MERMAID_ENTRY).exists()
    ko = (root / "index.html").read_text(encoding="utf-8")
    assert 'href="en/index.html"' in ko and 'href="../index.html"' in ko
    assert '<summary>설계</summary>' in ko
    assert 'href="chapter-01.html">구조</a>' in ko
    assert ko.index("목차</h2>") < ko.index("설계 개요</h2>") < ko.index("설계 본문")
    assert site_config.read(ko, "index.html")[0]["storageRoot"] == "../"
    doc = (root / "en/chapter-01.html").read_text(encoding="utf-8")
    config, _ = site_config.read(doc, "chapter-01.html")
    assert config["language"] == "en" and config["terms"]
    assert config["storageRoot"] == "../../"
    assert config["glossary"] == "../../en/glossary.html"
    assert config["mermaid"] == "../assets/mermaid/" + MERMAID_ENTRY
    assert 'href="chapter-01.html" aria-current="page">API' in doc
    assert 'href="../../en/index.html"' in doc and 'href="../chapter-01.html"' in doc
    assert COMMIT in doc and "Human review pending" in doc
    assert 'id="search-open"' in doc and 'class="pagination"' in doc
    assert json.loads((root / "en/assets/glossary.json").read_text()) == items
    urls = {i["url"] for i in json.loads((root / "en/assets/search.json").read_text(encoding="utf-8"))}
    assert {"chapter-01.html#section-1", "../../en/glossary.html#api"} <= urls


def test_no_glossary(tmp_path, cfg):
    root = tmp_path / "book"
    build_pages(root, cfg, KO, EN, COMMIT)
    config, _ = site_config.read((root / "index.html").read_text(encoding="utf-8"), "index.html")
    assert not config.get("terms")
    with pytest.raises(ValueError):
        build_pages(root, cfg, KO, EN, COMMIT)


def test_reject_bad_book(tmp_path, cfg):
    root = tmp_path / "book"
    with pytest.raises(ValueError):
        build_pages(root, cfg, KO, {}, COMMIT)
    with pytest.raises(ValueError):
        build_pages(root, cfg, KO, EN, "HEAD")
    bad = dict(KO)
    bad["chapter-01.md"] += '\n\n```mermaid\nflowchart LR\nv1["A"]\nv2["B"]\n```'
    with pytest.raises(ValueError, match="노드"):
        build_pages(root, cfg, bad, EN, COMMIT)


@pytest.mark.parametrize("markup", [
    '<iframe src="example.html"></iframe>',
    '[reference]\n\n[reference]: https://example.com',
    'Heading {onclick="example()"}',
])
def test_unsafe_markup(tmp_path, cfg, markup):
    bad = dict(KO)
    bad["index.md"] += "\n\n" + markup
    with pytest.raises(ValueError, match="Unsupported"):
        build_pages(tmp_path / "book", cfg, bad, EN, COMMIT)
