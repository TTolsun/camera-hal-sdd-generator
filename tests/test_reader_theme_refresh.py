from pathlib import Path

import pytest

from sdd.term_edition import refresh_glossary_css


@pytest.mark.parametrize('files', [(), ('svelte.css',), ('svelte.css', 'svelte-dark.css')])
def test_edition_preserves_themes_and_refreshes_only_glossary(files):
    assets = Path(__file__).parents[1] / 'src/sdd/site_assets'
    css = (assets / 'reading.css').read_bytes()
    marker = b'/* Term subject navigation */'
    base, glossary = css.split(marker)
    theme = b''.join(b'\n' + (assets / name).read_bytes() for name in files)
    expected = (base + theme).rstrip() + b'\n' + marker + glossary
    for published in (base + theme, css + theme, expected,
                      base + marker + b'\n.old{}\n' + theme):
        assert refresh_glossary_css(published, css) == expected

def test_wide_reader_keeps_prose_short_and_uses_both_margins():
    pw = pytest.importorskip("playwright.sync_api")
    assets = Path(__file__).parents[1] / "src/sdd/site_assets"
    with pw.sync_playwright() as engine:
        try:
            browser = engine.chromium.launch()
        except pw.Error as exc:
            if "Executable doesn't exist" not in str(exc):
                raise
            pytest.skip("Requires Playwright Chromium")
        page = browser.new_page()
        page.set_content("""
            <header class="site-header"><a class="brand">Camera HAL SDD</a></header>
            <div class="layout"><aside id="sidebar"></aside><main><article>
            <p>Explanation</p><pre class="mermaid"><svg class="sdd-process"
            width="792" viewBox="0 0 792 400"></svg></pre>
            <div class="table-scroll"></div><div class="reader-start"></div>
            </article></main><aside class="page-toc"></aside></div>
        """)
        for name in ("reading.css", "svelte.css"):
            page.add_style_tag(path=assets / name)
        for width in (1366, 1920, 2560):
            page.set_viewport_size({"width": width, "height": 900})
            available = page.evaluate('document.documentElement.clientWidth')

            def box(selector):
                return page.locator(selector).bounding_box()

            side, toc = box("#sidebar"), box(".page-toc")
            assert side["x"] == box(".brand")["x"] == available - toc["x"] - toc["width"]
            content = min(available - 48, 1680) - 240 - 205 - 84
            assert box("article p")["width"] == min(860, content)
            for selector in (".mermaid", ".table-scroll", ".reader-start"):
                assert box(selector)["width"] == content
            assert box("svg")["width"] == content - 26
        browser.close()
