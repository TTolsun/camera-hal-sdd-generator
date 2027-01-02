"""Render static downloads from the finished print views, using only staged assets."""
from __future__ import annotations

from io import BytesIO
import mimetypes
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from .site_paths import owned_path
from .print_checks import check_layout, check_pdf, check_reader


def _stable_table_headers(pdf, pikepdf):
    """Keep accessible table relationships without Chromium's session-specific DOM node IDs."""
    tree = pdf.Root.get('/StructTreeRoot')
    if tree is None or '/IDTree' not in tree:
        return
    stable = pikepdf.NameTree.new(pdf)
    names = {}
    # The ID tree is sorted by transient browser IDs. Two adjacent headers can
    # trade IDs between runs, while their order in the structure tree is stable.
    pending = [tree.K]
    while pending:
        element = pending.pop()
        if isinstance(element, pikepdf.Array):
            pending.extend(reversed(list(element)))
        elif isinstance(element, pikepdf.Dictionary):
            if '/ID' in element:
                name = f'header-{len(names):08d}'
                names[str(element.ID)] = name
                element.ID = name
                stable[name] = element
            if '/K' in element:
                pending.append(element.K)
    tree.IDTree = stable.obj
    for obj in pdf.objects:
        if not isinstance(obj, pikepdf.Dictionary) or obj.get('/S') not in ('/TH', '/TD'):
            continue
        attributes = obj.get('/A', [])
        if isinstance(attributes, pikepdf.Dictionary):
            attributes = [attributes]
        for attr in attributes:
            if isinstance(attr, pikepdf.Dictionary) and '/Headers' in attr:
                attr.Headers = [names[str(value)] for value in attr.Headers]


def render_pdfs(root: Path, views: list[str], public_url: str) -> None:
    try:
        import pikepdf
        import pypdfium2
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise RuntimeError('PDF downloads require the pdf extra. Install with uv sync --extra pdf.') from exc

    base = (public_url or 'https://sdd.invalid').rstrip('/') + '/'
    origin = urlsplit(base)
    failures = []

    def serve(route):
        url = urlsplit(route.request.url)
        if (url.scheme, url.netloc) == (origin.scheme, origin.netloc) and url.path.startswith(origin.path):
            path = owned_path(root, unquote(url.path[len(origin.path):]))
            if path.is_file():
                mime = ('application/javascript' if path.suffix in {'.js', '.mjs'}
                        else mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
                route.fulfill(path=path, content_type=mime)
                return
        failures.append(route.request.url)
        route.abort()

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Error as exc:
            raise RuntimeError('Cannot start Chromium for PDF downloads. Run '
                               'python -m playwright install chromium --only-shell.') from exc
        context = browser.new_context(locale='en-US', service_workers='block')
        context.route('**/*', serve)
        for view in views:
            target = owned_path(root, view).with_suffix('.pdf')
            if target.exists():
                raise RuntimeError(f'PDF download path already in use: {target.name}')
            page = context.new_page()
            try:
                if view.startswith(('download/pages/', 'en/download/pages/')):
                    reader = view.replace('download/pages/', '', 1)
                    check_reader(page, base + quote(reader), reader)
                    page.set_viewport_size({"width": 1280, "height": 720})
                page.goto(base + quote(view))
                page.wait_for_function("document.querySelector('#print-document')?.disabled === false",
                                       timeout=120_000)
                if failures or page.locator('.mermaid:not([data-ready="true"]), .mermaid:not(:has(svg))').count():
                    raise RuntimeError(f'Missing PDF assets or diagrams in {view}. Bundle site.mermaid_dir. '
                                       + ', '.join(failures[:3]))
                page.emulate_media(media='print')
                page.evaluate('async () => { await document.fonts.ready; '
                              'await Promise.all(Array.from(document.images, image => image.decode())); }')
                check_layout(page, view)
                if failures:
                    raise RuntimeError(f'Missing PDF assets in {view}: {failures[:3]}')
                if not public_url:
                    page.evaluate("""() => { for (const a of document.querySelectorAll('a[href]')) {
                        if (a.origin === location.origin && a.pathname !== location.pathname)
                            a.removeAttribute('href');
                    } }""")
                # Use the same @page margins as the browser's on-demand print path.
                data = page.pdf(format='A4', prefer_css_page_size=True, print_background=True, tagged=True)
                with pikepdf.Pdf.open(BytesIO(data)) as pdf:
                    _stable_table_headers(pdf, pikepdf)
                    for field in ('/CreationDate', '/ModDate'):
                        if field in pdf.docinfo:
                            del pdf.docinfo[field]
                    pdf.save(target, deterministic_id=True)
                check_pdf(target, pypdfium2)
            except Error as exc:
                raise RuntimeError(f'Could not render PDF for {view}: {exc}') from exc
            finally:
                page.close()
        browser.close()
