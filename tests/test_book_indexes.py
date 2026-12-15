import json

import pytest

from sdd.design_study.book_indexes import indexes


COMMIT = "a" * 40
HREF = f"https://source.example/code/{COMMIT}/foo.h#L7"


def fixture(root, href=HREF):
    (root / "assets").mkdir(parents=True)
    (root / "reader-archive").mkdir()
    rows = [{"title": "old article", "url": "old.html"},
            {"title": "DMA & I/O", "url": "glossary.html#term-dma"},
            {"title": "Camera<T>", "kind": "symbol", "url": "reader-archive/component-index.html#symbol-1"},
            {"title": "f()", "kind": "symbol", "url": "reader-archive/component-index.html#symbol-2"}]
    terms = [{"id": "term-dma", "names": ["DMA"], "term": "DMA", "definition": "<script>x</script>"}]
    (root / "assets/search.json").write_text(json.dumps(rows))
    (root / "assets/glossary.json").write_text(json.dumps(terms))
    (root / "reader-archive/component-index.html").write_text(f"""
        <p>old article</p><h2 id="pkg">src/package</h2>
        <tr id="symbol-1" tabindex="-1" data-symbol-kind="class">
        <td>Camera</td><td><a class="citation" href="{href}"><code>foo.h:7</code></a></td>
        <td>old article</td></tr>
        <tr id="symbol-2" tabindex="-1" data-symbol-kind="function">
        <td>f()</td><td>-</td><td><a class="citation" href="{HREF}"><code>foo.h:7</code></a></td></tr>
        """, encoding="utf-8")


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_repeatable_utility_indexes(tmp_path, lang):
    root = tmp_path / ("en" if lang == "en" else "")
    fixture(root)
    pages, rows, data = indexes(tmp_path, lang)
    assert set(pages) == {"glossary.md", "component-index.md"}
    html = pages["component-index.md"][2]
    assert "old article" not in str((pages, rows))
    assert html.count(HREF) == 2 and "Camera&lt;T&gt;" in html
    assert "src/package" in pages["component-index.md"][3]
    assert "&lt;script&gt;" in pages["glossary.md"][2] and "DMA &amp; I/O" in pages["glossary.md"][2]
    assert [item["url"] for item in rows] == ["glossary.html#term-dma",
                                               "component-index.html#symbol-1", "component-index.html#symbol-2"]
    assert data == (root / "assets/glossary.json").read_bytes()
    (root / "assets/search.json").write_text(json.dumps(rows))
    (root / "component-index.html").write_text(html, encoding="utf-8")
    assert indexes(tmp_path, lang) == (pages, rows, data)


@pytest.mark.parametrize("href", [HREF.replace(COMMIT, "main"), HREF.replace("https", "javascript"),
                                  HREF.replace("foo.h", "../foo.h"), HREF.replace("foo.h", "foo.h?token=x")])
def test_only_pinned_source_links(tmp_path, href):
    fixture(tmp_path, href)
    html = indexes(tmp_path, "ko")[0]["component-index.md"][2]
    assert href not in html and html.count(HREF) == 1


def test_reject_mixed_revisions(tmp_path):
    fixture(tmp_path, HREF.replace(COMMIT, "b" * 40))
    with pytest.raises(ValueError, match="mixed"):
        indexes(tmp_path, "ko")
