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
REPO = "https://github.com/example/project"


@pytest.mark.parametrize("repo", [REPO + "/", ""])
def test_chapter_records(tmp_path, cfg, monkeypatch, repo):
    monkeypatch.setattr("sdd.design_study.book_indexes.indexes", lambda *_: ({}, [], b"[]"))
    root = tmp_path / "book"
    previous = "b" * 40
    refs = ["history/" + previous, "design/docs/Queue & API.md", "history/" + previous, "source/src/queue.cpp"]
    primary = SimpleNamespace(titles={"ko": "설계", "en": "Design"}, site=tmp_path,
                              references={"chapter-01.html": refs}, source_url=repo)
    nav = {lang: [(title, "Book", "index.html"), (title, "API", "chapter-01.html")]
           for lang, title in primary.titles.items()}
    build_pages(root, cfg, KO, EN, COMMIT, nav, primary=primary)
    for folder, label in ((root, "설계 근거 자료"), (root / "en", "Design records")):
        assert label not in (folder / "index.html").read_text(encoding="utf-8")
        doc = (folder / "chapter-01.html").read_text(encoding="utf-8")
        assert doc.count('class="language-selector"') == 1
        assert 'aria-disabled="true">English' not in doc
        assert doc.index("</article>") < doc.index('id="page-evidence"') < doc.index(label)
        assert doc.count("<code>" + previous[:12] + "</code>") == 1
        assert "docs/Queue &amp; API.md" in doc
        assert "<code>src/queue.cpp</code>" in doc
        if repo:
            assert f'href="{REPO}/commit/{previous}"' in doc
            assert f'href="{REPO}/blob/{COMMIT}/docs/Queue%20%26%20API.md"' in doc
            assert f'href="{REPO}/blob/{COMMIT}/src/queue.cpp"' in doc
        else:
            assert "<a " not in doc.split(label, 1)[1].split("</section>", 1)[0]


@pytest.mark.parametrize("repo,refs", [
    ("https://github.com.evil.org/example/project", {}),
    ("https://github.com/example/..", {}),
    (REPO + "?foo", {}),
    ("javascript:alert(1)", {}),
    ("", {"index.html": []}),
    ("", {"chapter-02.html": []}),
    ("", {"chapter-01.html": "design/readme.md"}),
    ("", {"chapter-01.html": ["history/main"]}),
    ("", {"chapter-01.html": ["design/../private.md"]}),
    ("", {"chapter-01.html": ["design/docs/%2e%2e/private.md"]}),
    ("", {"chapter-01.html": ["design//private.md"]}),
    ("", {"chapter-01.html": ["design/docs\\private.md"]}),
    ("", {"chapter-01.html": ["source/../queue.cpp"]}),
    ("", {"chapter-01.html": ["unknown/queue.cpp"]}),
])
def test_reject_invalid_public_records(tmp_path, cfg, repo, refs):
    with pytest.raises(ValueError):
        build_pages(tmp_path / "book", cfg, KO, EN, COMMIT,
                    primary=SimpleNamespace(source_url=repo, references=refs))


def test_primary_order_drives_contents_and_pagination(tmp_path, cfg, monkeypatch):
    monkeypatch.setattr("sdd.design_study.book_indexes.indexes", lambda *_: ({}, [], b"[]"))
    primary = SimpleNamespace(titles={"ko": "설계", "en": "Design"}, site=tmp_path)
    ko = {**KO, "chapter-03.md": "# 사례\n\n설명", "chapter-02.md": "# 결과\n\n조건"}
    en = {**EN, "chapter-03.md": "# Example\n\nExplanation", "chapter-02.md": "# Result\n\nCondition"}
    nav = {lang: [(title, name, name.replace(".md", ".html")) for name in ko]
           for lang, title in primary.titles.items()}
    root = tmp_path / "book"
    build_pages(root, cfg, ko, en, COMMIT, nav, primary=primary)
    for folder in (root, root / "en"):
        html = (folder / "index.html").read_text(encoding="utf-8")
        article = html.split("<article>", 1)[1].split("</article>", 1)[0]
        assert article.index("chapter-03.html") < article.index("chapter-02.html")
        page = (folder / "chapter-03.html").read_text(encoding="utf-8")
        pagination = page.split('class="pagination"', 1)[1].split("</nav>", 1)[0]
        assert pagination.index("chapter-01.html") < pagination.index("chapter-02.html")
    nav["en"].reverse()
    with pytest.raises(ValueError, match="순서"):
        build_pages(tmp_path / "other", cfg, ko, en, COMMIT, nav, primary=primary)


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


def test_entry_topics_precede_unnumbered_chapters_in_both_languages(tmp_path, cfg):
    from sdd.design_study.entry_guide import TOPICS

    root = tmp_path / "guide"
    topics = {"ko": list(TOPICS.values()), "en": ["Benefits", "Architecture", "Flow", "Customers", "Developers"]}
    nav = {lang: [("Start", "Home", "index.html"), ("Core", "Queue", "chapter-01.html")] for lang in topics}

    def pages(lang, original):
        headings = "\n\n".join("## " + title + "\n\nText" for title in topics[lang])
        return {**original, "index.md": "# Queue\n\nStart\n\n" + headings}

    build_pages(root, cfg, pages("ko", KO), pages("en", EN), COMMIT, nav)
    for lang, folder, contents in (("ko", root, "목차"), ("en", root / "en", "Contents")):
        home = (folder / "index.html").read_text(encoding="utf8")
        detail = (folder / "chapter-01.html").read_text(encoding="utf8")
        for page in (home, detail):
            sidebar = page.split('<aside id="sidebar">')[1].split('</aside>')[0]
            assert sidebar.count('href="index.html"') == 1
            assert 'href="index.html#' not in sidebar and 'href="#section-' not in sidebar
        for i, title in enumerate(topics[lang], 1):
            assert f'href="#section-{i}">{title}</a>' in home
            assert home.index(f'id="section-{i}"') < home.index(contents + "</h2>")
        assert "<ol" not in home.split("<article", 1)[1].split("</article>", 1)[0]
