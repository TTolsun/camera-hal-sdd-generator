"""Release checks for reader and print HTML, using only local assets."""
from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from .site_paths import owned_path


def check_layout(page, view, *, printing=True):
    problems = page.evaluate(r"""async printing => {
      const issues = [];
      const norm = s => s.trim().replace(/\s+/g, ' ');
      // fonts.ready resolves on failure too. Require each bundled face to decode.
      for (const family of ['SDDDisplay', 'SDDSerif', 'SDDSans', 'SDDMono']) {
        try {
          const loaded = await document.fonts.load('16px ' + family, 'A한');
          if (!loaded.length) issues.push('missing font ' + family);
        } catch { issues.push('unreadable font ' + family); }
      }
      await document.fonts.ready;
      if (!printing && document.documentElement.scrollWidth > document.documentElement.clientWidth + 2)
        issues.push('horizontal overflow at ' + innerWidth + 'px');
      for (const [index, svg] of [...document.querySelectorAll('.mermaid > svg')].entries()) {
        const bounds = svg.getBoundingClientRect(), frame = svg.parentElement.getBoundingClientRect();
        const name = 'figure ' + (index + 1);
        if (!bounds.width || !bounds.height || bounds.left < frame.left - 1 ||
            bounds.right > frame.right + 1 || (printing && bounds.height > 230 * 96 / 25.4 + 1))
          issues.push(name + ' outside print frame');
        let heading = svg.parentElement.previousElementSibling;
        while (heading && !/^H[1-6]$/.test(heading.tagName)) heading = heading.previousElementSibling;
        const label = norm(heading?.textContent || '');
        const title = [];
        for (const text of svg.querySelectorAll('text,foreignObject')) {
          const b = text.getBoundingClientRect();
          if (!b.width || !b.height || getComputedStyle(text).visibility === 'hidden') continue;
          if (b.left < bounds.left - 2 || b.right > bounds.right + 2 ||
              b.top < bounds.top - 2 || b.bottom > bounds.bottom + 2)
            issues.push(name + ' clipped label ' + text.textContent.slice(0, 50));
          if (svg.dataset.view && text.parentNode === svg && text.getAttribute('font-size') === '21')
            title.push(text.textContent);
        }
        if (label && norm(title.join(' ')) === label) issues.push(name + ' repeated title');
      }
      return issues;
    }""", printing)
    if problems:
        raise RuntimeError(f"Reader layout failed in {view}: " + ", ".join(problems[:8]))


def check_reader(page, url, name):
    page.goto(url)
    page.wait_for_function("""() => [...document.querySelectorAll('.mermaid')].every(
        d => d.dataset.ready === 'true' || d.classList.contains('diagram-error'))""", timeout=120_000)
    if page.locator('.mermaid:not(:has(svg))').count():
        raise RuntimeError(f'Missing reader diagram in {name}')
    for width in (1440, 390):
        page.set_viewport_size({"width": width, "height": 900})
        check_layout(page, name, printing=False)


def check_tree(root: Path):
    """Exercise the staged assets offline. Never call print() or write a PDF."""
    from playwright.sync_api import sync_playwright

    root = root.resolve()
    names = json.loads((root / 'site-manifest.json').read_bytes())['outputs']
    blocked = []
    origin = 'https://sdd.invalid/'

    def serve(route):
        url = urlsplit(route.request.url)
        name = unquote(url.path.lstrip('/'))
        if url.scheme == 'https' and url.netloc == 'sdd.invalid' and name in names:
            path = owned_path(root, name)
            mime = ('application/javascript' if path.suffix in {'.js', '.mjs'}
                    else mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
            route.fulfill(path=path, content_type=mime)
        else:
            blocked.append(route.request.url)
            route.abort()

    def block_socket(socket):
        blocked.append(socket.url)
        socket.close()

    counts = dict(readers=0, print_views=0)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(service_workers='block', offline=True)
        context.route_web_socket('**/*', block_socket)
        context.route('**/*', serve)
        for name in names:
            if not name.endswith('.html'):
                continue
            html = owned_path(root, name).read_text('utf8')
            printing = 'class="full-document"' in html
            if not printing and 'id="site-config"' not in html:
                continue  # compatibility redirects are verified by the site link checker
            page = context.new_page()
            try:
                url = origin + quote(name)
                if printing:
                    page.goto(url)
                    page.wait_for_selector('#print-document:enabled', state='attached', timeout=120_000)
                    if page.locator('.mermaid:not([data-ready=true]),.mermaid:not(:has(svg))').count():
                        raise RuntimeError(f'Missing print diagram in {name}')
                    page.emulate_media(media='print')
                    check_layout(page, name)
                    counts['print_views'] += 1
                else:
                    check_reader(page, url, name)
                    counts['readers'] += 1
                if blocked:
                    raise RuntimeError(f'Unbundled assets in {name}: {blocked[:3]}')
            finally:
                page.close()
        browser.close()
    if not counts['readers']:
        raise RuntimeError('No reader pages checked')
    return counts
