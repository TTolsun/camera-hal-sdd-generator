"""Release checks for the live print DOM and the final PDF, using only local assets."""
from __future__ import annotations

import warnings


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


def check_pdf(path, pdfium):
    """Check ink, not text length. A full-page drawing may have no searchable text."""
    from PIL import ImageOps

    with pdfium.PdfDocument(str(path)) as doc:
        if not len(doc):
            raise RuntimeError(f"Empty PDF: {path.name}")
        for number in range(1, len(doc) + 1):
            page = doc[number - 1]
            try:
                bitmap = page.render(scale=0.5, grayscale=True)
                try:
                    image = ImageOps.invert(bitmap.to_pil().convert("L"))
                    box = image.point(lambda value: 255 if value > 24 else 0).getbbox()
                finally:
                    bitmap.close()
                if not box:
                    raise RuntimeError(f"Blank PDF page: {path.name} p{number}")
                left, top, right, bottom = box
                if min(left, top, image.width - right, image.height - bottom) < 2:
                    raise RuntimeError(f"Possible PDF clipping: {path.name} p{number}")
                # A short final paragraph is valid. Occupancy alone cannot prove an orphan.
                if bottom < image.height / 3:
                    kind = "possible isolated content" if bottom < image.height * 0.12 else "whitespace"
                    warnings.warn(f"Review PDF {kind}: {path} p{number}", stacklevel=2)
            finally:
                page.close()
