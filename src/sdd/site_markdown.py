"""Shared Markdown presentation for publication and displayed contract review."""
from __future__ import annotations
import html
import posixpath
import re
from pathlib import PurePosixPath
from urllib.parse import quote,urlsplit
import markdown
from .evidence_navigation import compact_evidence, fold_source_details
from .export_html import _mermaid_fence
from .process_svg import process_svg
from .process_views import render_view
from .facts.model import KnowledgeModel
from .source_links import SOURCE_LINK_TEMPLATES

def _remove_route_tables(document: str) -> str:
    """Drop redundant reading choices; keep old row fragments usable without JS."""
    prose = re.sub(r'<(?:table|pre)\b[^>]*>.*?</(?:table|pre)>', '', document, flags=re.S)
    prose = ' '.join(html.unescape(re.sub(r'<[^>]+>', '', prose)).split())

    def table(match):
        source = match[0]
        head = re.search(r'<thead>(.*?)</thead>', source, re.S)
        labels = [html.unescape(re.sub(r'<[^>]+>', '', cell)).strip()
                  for cell in re.findall(r'<th\b[^>]*>(.*?)</th>', head[1], re.S)] if head else []
        if labels != ['지금 확인할 내용', '이동할 절']:
            return source
        aliases = []
        for row in re.findall(r'<tr>(.*?)</tr>', source, re.S):
            cells = re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.S)
            if not cells:
                continue
            if not any(cell.strip() for cell in cells):
                continue
            # Only discard the generated shape. Unrecognized/custom navigation
            # may contain additional content and must remain intact.
            if len(cells) != 2 or re.search(r'<a\b[^>]*href=', cells[0]):
                return source
            question = re.sub(r'<a id="[^"]+"></a>', '', cells[0])
            if re.search(r'<[^>]+>', question):
                # Generated questions can repeat a lead/answer containing code
                # or emphasis. Recognize that duplicate without discarding
                # unique custom content merely because it uses inline markup.
                plain = re.sub(r'</?(?:code|strong|em)\b[^>]*>', '', question)
                if re.search(r'<[^>]+>', plain):
                    return source
                plain = ' '.join(html.unescape(plain).split())
                if not plain or plain not in prose:
                    return source
            destinations = re.findall(r'<a\b[^>]*href="[^"]+"[^>]*>.*?</a>', cells[1], re.S)
            if not destinations:
                return source
            remainder = re.sub(r'<a\b[^>]*href="[^"]+"[^>]*>.*?</a>', '', cells[1], flags=re.S)
            if remainder.replace('·', '').strip():
                return source
            links = ' · '.join(re.sub(r'\s+id="[^"]+"', '', link) for link in destinations)
            for anchor in re.findall(r'\bid="([^"]+)"', row):
                aliases.append(f'<div class="previous-route" id="{anchor}"><p>이전 링크의 목적지</p>'
                               + links + '</div>')
        return '\n'.join(aliases)

    chunks = re.split(r'(<pre\b[^>]*>.*?</pre>)', document, flags=re.S)
    return ''.join(chunk if i % 2 else re.sub(r'<table>.*?</table>', table, chunk, flags=re.S)
                   for i, chunk in enumerate(chunks))


def _href(rel: str, current: str) -> str:
    return quote(posixpath.relpath(rel, posixpath.dirname(current) or "."), safe="/.-")


def _html_path(rel: str) -> str:
    return str(PurePosixPath(rel).with_suffix(".html"))



def _site_fence(source, *args, view=None, **kwargs):
    svg = render_view(source, view) if view is not None else process_svg(source)
    if svg:
        return f'<pre class="mermaid">{svg}<code hidden>{html.escape(source)}</code></pre>'
    return _mermaid_fence(source, *args, **kwargs)


def _render(body: str, rel: str, known: set[str], model: KnowledgeModel | None,
            source_url: str, commit: str, link_template: str = SOURCE_LINK_TEMPLATES["github"],
            *, coverage_question_edits=None, figure_views=None) -> tuple[str, str, list[dict]]:
    def slug(value: str, separator: str) -> str:
        return re.sub(r"[-\s]+", separator, re.sub(r"[^\w\s-]", "", value.lower().strip()))

    rendered_count = 0

    def fence(source, *args, **kwargs):
        nonlocal rendered_count
        rendered_count += 1
        if figure_views is not None:
            if not isinstance(figure_views, list) or rendered_count > len(figure_views):
                raise ValueError(f"Missing figure view on {rel}")
            kwargs["view"] = figure_views[rendered_count-1]
        return _site_fence(source, *args, **kwargs)

    md = markdown.Markdown(extensions=["tables", "toc", "attr_list", "pymdownx.details", "pymdownx.superfences"],
                           extension_configs={"toc": {"slugify": slug}, "pymdownx.superfences": {"custom_fences": [
                               {"name": "mermaid", "class": "mermaid", "format": fence}]}})
    from .reading_cleanup import label_boilerplate
    rendered = md.convert(label_boilerplate(body))
    if figure_views is not None and rendered_count != len(figure_views):
        raise ValueError(f"Stale figure views on {rel}")

    def link(match: re.Match) -> str:
        href = html.unescape(match[1])
        parts = urlsplit(href)
        if parts.scheme or parts.netloc or not parts.path:
            return match[0]
        target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), parts.path))
        if target in known:
            dest = _href(_html_path(target), _html_path(rel))
            if parts.fragment:
                dest += "#" + quote(parts.fragment)
            return f'href="{html.escape(dest, quote=True)}"'
        return match[0]

    rendered = re.sub(r'href="([^"]+)"', link, rendered)
    if model and source_url and re.fullmatch(r"[0-9a-f]{40}", commit):
        valid = model.citations() if commit == model.meta.get("source_commit") else set()
        # 제품 자료와 커밋 메시지는 소스 트리의 파일이 아니므로 코드 링크를 만들지 않는다.
        product_citations = {f"{r['file']}:{r['line']}" for r in model.evidence.values()
                             if r.get('origin') in ('product-material', 'commit-message', 'review-comment')}

        def citation(match: re.Match) -> str:
            cite = html.unescape(match[1])
            if cite not in valid:
                return match[0]
            if cite in product_citations:
                return match[0]
            file, line = cite.rsplit(":", 1)
            if PurePosixPath(file).is_absolute() or ".." in PurePosixPath(file).parts:
                return match[0]
            url = link_template.format(url=source_url.rstrip("/"), commit=commit,
                                       file=quote(file, safe="/"), line=line)
            return f'<a class="citation" href="{html.escape(url, quote=True)}">{match[0]}</a>'

        rendered = re.sub(r"<code>([^<>]+:\d+)</code>", citation, rendered)
    valid = model.citations() if model and commit == model.meta.get("source_commit") else set()
    rendered = compact_evidence(rendered, valid)
    rendered = fold_source_details(rendered)
    rendered = _remove_route_tables(rendered)
    from .reading_cleanup import compact_tables, fold_scope_notices, promote_coverage
    rendered = promote_coverage(fold_scope_notices(compact_tables(rendered, question_edits=coverage_question_edits)))

    def table_wrapper(match: re.Match) -> str:
        table = match[0]
        # Navigation choices must remain visible without horizontal scrolling.
        routes = any(f'<th>{heading}</th>' in table for heading in ('지금 확인할 내용', '시작할 문서'))
        head = re.search(r"<thead>(.*?)</thead>", table, re.S)
        labels = [html.escape(html.unescape(re.sub(r"<[^>]+>", "", cell)).strip(), quote=True)
                  for cell in re.findall(r"<th[^>]*>(.*?)</th>", head[1], re.S)] if head else []
        if routes:
            classes = 'table-scroll reading-routes'
        elif len(labels) >= 3:
            # 휴대폰에서는 세 열 이상 표를 행마다 열 이름이 붙은 묶음으로 쌓아, 가로로 밀지 않고 읽게 한다(reading.css).
            classes = 'table-scroll stack'

            def row(match: re.Match) -> str:
                cells = iter(labels)
                return re.sub(r"<td(?=[\s>])", lambda _: f'<td data-label="{next(cells, "")}"', match[0])

            table = re.sub(r"<tr>.*?</tr>", row, table, flags=re.S)
        else:
            classes = 'table-scroll'
        return f'<div class="{classes}" tabindex="0" role="region" aria-label="표">{table}</div>'

    rendered = re.sub(r"<table>.*?</table>", table_wrapper, rendered, flags=re.S)
    return rendered, md.toc, md.toc_tokens

