"""Browser checks for staged bilingual behavior editions."""
import json
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from .auto_views import _check_svg
from .figure_checks import check_html, check_markdown
from .state_io import read_json, save


def _page_name(url):
    return Path(unquote(urlsplit(url).path)).name


def verify(root: Path, output: Path):
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    class Handler(SimpleHTTPRequestHandler):
        def translate_path(self, path):
            rel = unquote(urlsplit(path).path)
            target = (root/rel[len("/manual/"):]).resolve()
            if rel.startswith("/manual/") and target.is_relative_to(root) and target.is_file():
                return str(target)
            return str(root/"__missing__")

        def log_message(self, *args):
            pass
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            _verify(root, output, f"http://127.0.0.1:{server.server_port}/manual/")
        finally:
            server.shutdown()


def _verify(root, output, origin):
    from playwright.sync_api import sync_playwright
    import pikepdf
    output.mkdir(parents=True)
    records = []
    with sync_playwright() as engine:
        browser = engine.chromium.launch()
        context = browser.new_context(accept_downloads=True)
        geometry = context.new_page()
        for width in (1366, 390):
            page = context.new_page()
            page.set_viewport_size(dict(width=width, height=900))
            page.set_default_timeout(6000)
            for prefix, lang, other in [("", "ko", "en"), ("en/", "en", "ko")]:
                base = root/prefix
                search = read_json(base/"assets/search.json")
                for path in sorted(base.glob("*.html")):
                    page.goto(origin+prefix+path.name)
                    check_html(page.locator("article").first.inner_html(), prefix+path.name)
                    if page.locator("html").get_attribute("lang") != lang:
                        raise ValueError("Wrong page language")
                    if page.locator('#sidebar a[href*="#"]').count():
                        raise ValueError(f"Section in document menu: {path.name}")
                    if page.locator("article h2").count():
                        toc = ".mobile-toc" if width == 390 else ".page-toc"
                        if not page.locator(toc).is_visible():
                            raise ValueError(f"Hidden page contents: {path.name}")
                    picker = page.locator(".site-header details.language-selector")
                    groups = page.locator("#sidebar nav > details.nav-group > summary").all_text_contents()
                    if (picker.count() != 1 or len(groups) != 3
                            or groups[1:] != ["For Vendors", "For Developers"]):
                        raise ValueError("Invalid reader navigation")
                    entry = next((r for r in search if "#" in r["url"]
                                  and _page_name(r["url"]) == path.name), None)
                    if entry:
                        page.locator("#search-open").click()
                        page.locator("#search-input").fill(entry["title"])
                        # Reader introductions can legitimately share a heading.
                        target_href = json.dumps(quote(entry["url"], safe="/#%:;@!$&'()*+,=-._~?"))
                        page.locator(f"#search-results a[href$={target_href}]").first.click()
                        page.wait_for_function("() => !!location.hash")
                        if (_page_name(page.url) != path.name
                                or unquote(urlsplit(page.url).fragment) != unquote(entry["url"].split("#", 1)[1])
                                or not page.evaluate("!!document.getElementById(decodeURIComponent(location.hash.slice(1)))")):
                            raise ValueError(f"Broken search destination: {path.name}")
                    anchor = urlsplit(page.url).fragment
                    for target in [other, lang]:
                        picker.locator("summary").click()
                        picker.locator(f'a[lang="{target}"]').click()
                        page.wait_for_selector(f'html[lang="{target}"]')
                        url = urlsplit(page.url)
                        if _page_name(page.url) != path.name or url.fragment != anchor:
                            raise ValueError("Language switch changed topic")
                    nodes = page.locator("article pre.mermaid > svg[data-view]")
                    if nodes.count() != page.locator("article pre.mermaid").count():
                        raise ValueError("Missing SVG")
                    for svg in nodes.all():
                        _check_svg(geometry, svg.evaluate("s=>s.outerHTML"))
                        svg.click()
                        dialog = page.locator("#diagram-dialog[open] #diagram-canvas > svg")
                        term = dialog.locator(".node text").first.text_content()
                        page.locator("#node-search").fill(term)
                        dialog.locator(".node.is-match").first.wait_for()
                        page.locator("#zoom-in").click()
                        page.locator("#zoom-fit").click()
                        page.keyboard.press("Escape")
                        svg.wait_for()
                    if width == 1366:
                        for scope in ["pages/"+path.stem, "full"]:
                            if scope == "full" and path.stem != "index":
                                continue
                            dest = output/lang/scope
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            page.locator(".download-nav button").click()
                            with page.expect_download() as event:
                                page.locator(f'#download-menu a[href*="{scope}.md"]').click()
                            event.value.save_as(dest.with_suffix(".md"))
                            check_markdown(dest.with_suffix(".md").read_text("utf8"), scope)
                            if dest.with_suffix(".md").read_bytes() != (base/f"download/{scope}.md").read_bytes():
                                raise ValueError("Wrong Markdown download")
                            if not page.locator("#download-menu").is_visible():
                                page.locator(".download-nav button").click()
                            reader_url = page.url
                            page.locator(f'#download-menu a[href*="{scope}.html"]').click()
                            printer = page
                            printer.wait_for_selector("#print-document:enabled", timeout=30000)
                            check_html(printer.content(), printer.url)
                            if f"/{prefix}download/{scope}.html" not in unquote(printer.url):
                                raise ValueError("Wrong PDF target")
                            pdf = dest.with_suffix(".pdf")
                            printer.pdf(path=pdf, format="A4", prefer_css_page_size=True, print_background=True)
                            with pikepdf.Pdf.open(pdf) as doc:
                                if not doc.pages:
                                    raise ValueError("Empty PDF")
                            page.goto(reader_url)
                    records.append(dict(width=width, page=prefix+path.name, figures=nodes.count()))
                    save(output/"checks.json", records)
        browser.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    verify(options.root.resolve(), options.output.resolve())
