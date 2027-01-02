"""Offline style assets and print regression checks."""
import hashlib
from pathlib import Path
import re

import pytest

from sdd import site_config
from sdd.print_checks import check_layout, check_pdf


def test_reader_fonts_are_local_and_licensed():
    assets = Path(site_config.__file__).parent / "site_assets"
    css = (assets / "reading.css").read_text("utf8")
    fonts = re.findall(r'@font-face\{font-family:(\w+);src:url\("(fonts/\w+\.woff2)"\)', css)
    assert {name for name, _ in fonts} == {"SDDDisplay", "SDDSans", "SDDSerif", "SDDMono"}
    for _, path in fonts:
        font = assets / path
        assert font.read_bytes().startswith(b"wOF2")
        license = font.with_name(font.stem + "-OFL.txt").read_text("utf8")
        assert "SIL OPEN FONT LICENSE" in license


def test_font_cache_keys_follow_bundled_files(tmp_cfg, tmp_path):
    from sdd import export_site, glossary
    out = tmp_path / "assets-test"
    export_site._write_assets(tmp_cfg, out, None, {}, glossary.load(tmp_cfg))
    css = (out / "assets/reading.css").read_text("utf8")
    fonts = list((out / "assets/fonts").glob("*.woff2"))
    assert len(fonts) == 4
    for font in fonts:
        digest = hashlib.sha256(font.read_bytes()).hexdigest()[:12]
        assert f"fonts/{font.name}?v={digest}" in css


def test_browser_rejects_missing_face_and_overflow(tmp_path):
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as engine:
        try:
            browser = engine.chromium.launch()
        except pw.Error as exc:
            if "Executable doesn't exist" in str(exc):
                pytest.skip("Requires Chromium")
            raise
        page = browser.new_page()
        page.set_content("<p>Test</p>")
        with pytest.raises(RuntimeError, match="missing font"):
            check_layout(page, "missing")
        assets = Path(site_config.__file__).parent / "site_assets"
        sample = tmp_path / "test.html"
        sample.write_text(f'<link rel="stylesheet" href="{(assets / "reading.css").as_uri()}">'
                          '<h3>Heading</h3><pre class="mermaid"><svg data-view="order" viewBox="0 0 300 200">'
                          '<text x="10" y="50" font-size="21">Heading</text></svg></pre>', "utf8")
        page.goto(sample.as_uri())
        with pytest.raises(RuntimeError, match="repeated title"):
            check_layout(page, "duplicate")
        page.eval_on_selector("text", "t => t.setAttribute('x', '280')")
        with pytest.raises(RuntimeError, match="clipped label"):
            check_layout(page, "clipped")
        browser.close()


@pytest.mark.parametrize("content,message", [(b"", "Blank"), (b"30 775 90 10 re f", "Isolated"),
                                               (b"0 90 90 40 re f", "clipping")])
def test_rendered_pdf_rejects_layout_regressions(tmp_path, content, message):
    library = pytest.importorskip("pikepdf")
    pdfium = pytest.importorskip("pypdfium2")
    path = tmp_path / "sample.pdf"
    with library.Pdf.new() as pdf:
        for drawing in (b"30 200 90 200 re f", content):
            page = pdf.add_blank_page(page_size=(595, 842))
            page.Contents = pdf.make_stream(drawing)
        pdf.save(path)
    if message == "Isolated":
        with pytest.warns(UserWarning, match="possible isolated content"):
            check_pdf(path, pdfium)
    else:
        with pytest.raises(RuntimeError, match=message):
            check_pdf(path, pdfium)


def test_diagram_script_changes_the_emitted_asset_key(tmp_cfg, tmp_path, monkeypatch):
    from sdd import export_site, glossary
    terms = glossary.load(tmp_cfg)
    out = tmp_path / "reader"
    original = site_config.viewer_script()
    before, _ = export_site._write_assets(tmp_cfg, out, None, {}, terms)
    monkeypatch.setattr(site_config, "viewer_script", lambda: b"/* changed diagram */" + original)
    after, _ = export_site._write_assets(tmp_cfg, out, None, {}, terms)
    assert after != before


def test_failed_edition_can_retry_without_exposing_partial_pdfs(tmp_path, monkeypatch):
    import runpy
    script = Path(__file__).parents[1] / "examples/libcamera/reader-edition/render.py"
    render = runpy.run_path(str(script))["render"]
    target = tmp_path / "release"

    def publish(source, assets, result):
        result.mkdir()
        (result / "copy.pdf").write_bytes(b"partial")
        raise RuntimeError("print error")

    monkeypatch.setitem(render.__globals__, "_render", publish)
    with pytest.raises(RuntimeError, match="print error"):
        render(None, None, target)
    assert not target.exists()
    monkeypatch.setitem(render.__globals__, "_render", lambda source, assets, result: result.mkdir())
    render(None, None, target)
    assert target.is_dir() and not (target / "copy.pdf").exists()
