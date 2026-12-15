"""Rebuild reader utilities from a previous export, without importing its articles."""
from html import escape, unescape
import json
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit

from ..site_paths import owned_path


def _citation(cell, commits):
    match = re.search(r'<a class="citation" href="([^"]+)"><code>([^<]+)</code></a>', cell)
    if not match:
        return "–"
    href = unescape(match[1])
    if re.search(r"[\s\\\x00-\x1f]", href):
        return "–"
    try:
        link = urlsplit(href)
    except ValueError:
        return "–"
    revision = re.search(r"/([0-9a-f]{40}(?:[0-9a-f]{24})?)/", link.path)
    if (link.scheme not in {"https", "http"} or not link.hostname or link.username is not None
            or link.query or not revision or ".." in unquote(link.path).split("/")):
        return "–"
    commits.add(revision[1])
    return f'<a class="citation" href="{escape(href)}"><code>{escape(unescape(match[2]))}</code></a>'


def _locations(root, path, wanted, commits):
    """Read only package labels and source cells in generated symbol rows."""
    data = owned_path(root, path).read_text(encoding="utf-8")
    package = ""
    result = {}
    for match in re.finditer(r'<h2\b[^>]*>([^<]+)</h2>|<tr id="(symbol-[\w-]+)"[^>]*'
                             r'data-symbol-kind="(class|function)">(.*?)</tr>', data, re.S):
        if match[1]:
            package = unescape(match[1]) if re.fullmatch(r"[\w./+-]+", match[1]) else ""
        elif match[2] in wanted:
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", match[4], re.S)
            decl = _citation(cells[1], commits) if len(cells) > 1 else "–"
            definition = _citation(cells[2], commits) if match[3] == "function" and len(cells) > 2 else "–"
            result[match[2]] = package, match[3], decl, definition
    return result


def indexes(site: Path, lang: str):
    """Return utility page renderings, language-relative search rows and popover data."""
    root = site / {"en": "en", "ko": ""}[lang]
    en = lang == "en"
    glossary, index = ("Glossary", "Code index") if en else ("용어집", "코드 색인")
    data = owned_path(root, "assets/glossary.json").read_bytes()
    source = json.loads(owned_path(root, "assets/search.json").read_bytes())
    terms, symbols, rows = {}, {}, []
    paths = set()
    for item in source:
        path, _, anchor = item["url"].partition("#")
        if item.get("kind") == "symbol":
            if (path not in {"reader-archive/component-index.html", "component-index.html"}
                    or not re.fullmatch(r"symbol-[\w-]+", anchor) or anchor in symbols):
                raise ValueError("Invalid symbol search entry")
            paths.add(path)
            symbols[anchor] = item["title"]
        elif path == "glossary.html" and anchor.startswith("term-"):
            terms[unquote(anchor)] = item["title"]

    definitions, seen = [], set()
    for item in json.loads(data):
        key = item["id"]
        if not re.fullmatch(r"term-[\w-]+", key) or key in seen:
            raise ValueError("Invalid glossary identifier")
        seen.add(key)
        title = terms.get(key, item["term"])
        definitions.append(f'<li><strong id="{key}">{escape(title)}</strong>: {escape(item["definition"])}</li>')
        rows.append(dict(title=title, page=glossary, url="glossary.html#" + quote(key)))

    if len(paths) != 1:
        raise ValueError("Expected a single component index")
    commits = set()
    locations = _locations(root, paths.pop(), symbols, commits)
    if locations.keys() != symbols.keys() or len(commits) > 1:
        raise ValueError("Missing symbol rows or mixed source revisions")
    groups = {}
    headers = ("Symbol", "Declaration", "Definition") if en else ("코드 요소", "선언 위치", "정의 위치")
    for anchor, title in symbols.items():
        package, kind, declaration, definition = locations[anchor]
        cells = "".join(f'<td data-label="{label}">{value}</td>' for label, value in zip(
            headers, (f"<code>{escape(title)}</code>", declaration, definition), strict=True))
        groups.setdefault(package, []).append(
            f'<tr id="{anchor}" tabindex="-1" data-symbol-kind="{kind}">{cells}</tr>')
        rows.append(dict(title=title, page=index, url="component-index.html#" + anchor, kind="symbol"))
    content, toc = [], []
    if commits:
        label = "Index source revision" if en else "색인 기준 커밋"
        content.append(f'<p>{label} <code>{commits.pop()}</code></p>')
    headings = "".join(f"<th>{label}</th>" for label in headers)
    for n, (name, items) in enumerate(groups.items(), 1):
        label = escape(name or index)
        toc.append(f'<li><a href="#package-{n}">{label}</a></li>')
        content.append(f'<h2 id="package-{n}">{label}</h2><div class="table-scroll" tabindex="0">'
                       f'<table><thead><tr>{headings}</tr></thead><tbody>{"".join(items)}</tbody></table></div>')
    rendered = {
        "glossary.md": (glossary, {}, "<ul>" + "".join(definitions) + "</ul>", ""),
        "component-index.md": (index, {}, "".join(content), "<ul>" + "".join(toc) + "</ul>"),
    }
    return rendered, rows, data
