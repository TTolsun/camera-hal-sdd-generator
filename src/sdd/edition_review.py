"""Prepare reviewed inputs before export. Source windows and decisions stay private."""
from copy import deepcopy
import re
from xml.etree import ElementTree

from .editorial_titles import check_title, fingerprint, inventory
from .process_views import _wrap
from .reader_rewrite import read_sources


def evidence_index(root, plan, pages, previous=None):
    """Key each decision to its actual evidence. Dependencies point to earlier topics."""
    prior = (previous or {}).get("topics", {})
    topics, affected = {}, []
    unknown = {p["topic"] for p in pages.values()} - set(plan)
    if unknown:
        raise ValueError(f"Unknown evidence topics: {unknown}")
    for slug, topic in plan.items():
        dependencies = topic["depends"]
        if set(dependencies) - topics.keys():
            raise ValueError(f"Unknown or forward prerequisite: {slug}")
        records = {}
        for key, page in pages.items():
            if page["topic"] != slug:
                continue
            windows = read_sources(root, page["sources"])
            if not windows or not page["contract"].strip():
                raise ValueError(f"Missing evidence: {key}")
            records[key] = dict(page, windows={k: fingerprint(v) for k, v in windows.items()})
        own = fingerprint([topic, records])
        inherited = fingerprint([topics[k]["digest"] for k in dependencies])
        old = prior.get(slug, {})
        if old.get("own") != own:
            affected.append([slug, "direct"])
        elif old.get("inherited") != inherited:
            affected.append([slug, "prerequisite"])
        topics[slug] = dict(plan=topic, pages=records, own=own, inherited=inherited,
                            digest=fingerprint([own, inherited]))
    affected.extend([k, "removed"] for k in prior if k not in topics)
    return dict(topics=topics, affected=affected)


def localized_header(svg, title):
    """Reuse a localized process diagram only when the new header fits its reserved rows."""
    check_title(title, set(), english=True)
    root = ElementTree.fromstring(svg)
    rows = []
    for child in list(root)[1:]:
        if child.tag.rsplit("}", 1)[-1] != "text" or child.get("font-size") != "21":
            break
        rows.append(child)
    lines = _wrap(title, 742, 21)
    if not rows or len(lines) > len(rows) or root.get("class") != "sdd-process":
        raise ValueError(f"Regenerate figure layout for {title}")
    # Keep SVG's original namespace, tag spelling and geometry.
    from html import escape
    matches = list(re.finditer(r'(<text [^>]*font-size="21"[^>]*>)[^<]*</text>', svg))
    if len(matches) < len(rows) or 'aria-label="' not in svg:
        raise ValueError("Unrecognized figure header")
    for i in reversed(range(len(rows))):
        m = matches[i]
        replacement = m[1] + escape(lines[i]) + "</text>" if i < len(lines) else ""
        svg = svg[:m.start()] + replacement + svg[m.end():]
    return re.sub('aria-label="[^"]*"', lambda _: 'aria-label="' + escape(title) + '"', svg, count=1)


def apply_titles(article, section, views, localized, titles, links, translations):
    """Use stable anchors and ordered diagram bindings, including multi-figure sections."""
    section, views = deepcopy(section), deepcopy(views)
    used, seen = set(), {"ko": set(), "en": set()}
    for key, pair in titles.items():
        for lang in seen:
            check_title(pair[lang], seen[lang], english=lang == "en")
        if key not in links or not key.startswith("svg"):
            if translations.setdefault(pair["ko"], pair["en"]) != pair["en"]:
                raise ValueError(f"Ambiguous bilingual title: {pair['ko']}")
    section["title"] = titles["@"]["ko"]
    if "nav_label" in section:
        section["nav_label"] = titles["menu"]["ko"]
        used.add("menu")
    lines = article.splitlines(keepends=True)
    fence = None
    for i, line in enumerate(lines):
        if fence:
            if line.strip() == fence:
                fence = None
        elif start := re.match(r"(```+|~~~+)", line):
            fence = start[1]
        elif match := re.fullmatch(r"(#{1,6} )(.+?)( \{#([^}]+)\})?(\r?\n)?", line):
            key = "@" if match[1] == "# " else match[4]
            if not key or key in used or key not in titles:
                raise ValueError(f"Unmapped or repeated heading: {line}")
            used.add(key)
            lines[i] = match[1] + titles[key]["ko"] + (match[3] or "") + (match[5] or "")
    figures = []
    for view, svg, key in zip(views, localized, links, strict=True):
        view["title"] = titles[key]["ko"]
        figures.append(localized_header(svg, titles[key]["en"]))
        used.add(key)
    if used != titles.keys() or "@" not in used or len(set(links)) != len(links):
        raise ValueError("Stale title or diagram mapping")
    return "".join(lines), section, views, figures


def reviewed_digest(stage, titles, links, groups=()):
    """Bind rendered names to reviewed IDs before handing off only a digest to CI."""
    actual = inventory(stage)
    if (not titles or links.keys() != titles.keys()
            or set(actual["ko"]) - {"glossary.html"} - {key + ".html" for key in titles}):
        raise ValueError("Missing title or figure map")
    for lang, pages in actual.items():
        for page in pages.values():
            if [s for tag, _, s in page["menu"] if tag == "summary"] != [g[lang] for g in groups]:
                raise ValueError(f"Unreviewed menu groups in {lang}")
            for tag, url, label in page["menu"]:
                if tag != "a":
                    continue
                path, _, anchor = url.partition("#")
                key = path.removesuffix(".html")
                if key == "glossary" and key not in titles:
                    expected_label = pages[path]["headings"][0][2]
                else:
                    entry = titles[key]
                    expected_label = entry[anchor or ("menu" if "menu" in entry else "@")][lang]
                if label != expected_label:
                    raise ValueError(f"Unreviewed menu entry: {url}")
        for key, expected in titles.items():
            name = key + ".html"
            page = pages[name]
            rows = [(anchor or "@", text) for _, anchor, text in page["headings"]]
            if len(dict(rows)) != len(rows) or any(not h[1] for h in page["headings"][1:]):
                raise ValueError(f"Repeated heading ID: {key}")
            values = dict(rows)
            for anchor, label in zip(links[key], page["figures"], strict=True):
                if values.setdefault(anchor, label) != label:
                    raise ValueError(f"Figure and heading disagree: {key}#{anchor}")
            for other in pages.values():
                if other["menu"] or "menu" in expected:
                    urls = [url for tag, url, _ in other["menu"] if tag == "a"]
                    if urls.count(name) != 1:
                        raise ValueError(f"Expected one reviewed menu entry for {name}")
            if "menu" in expected:
                values["menu"] = expected["menu"][lang]
            if values != {anchor: pair[lang] for anchor, pair in expected.items()}:
                raise ValueError(f"Unreviewed title in {lang}/{name}")
    return fingerprint(actual)


def verify_extension(previous, stage, changed):
    """Guard incremental publication. A chapter addition must not invalidate old links.

    Compare the downloadable articles and embedded drawings, not the whole HTML page:
    all pages legitimately receive new navigation links when adding a chapter.
    """
    before, after = inventory(previous), inventory(stage)
    old, new = set(before["ko"]), set(after["ko"])
    if old - new:
        raise ValueError(f"Removed pages: {sorted(old - new)}")
    allowed = set(changed)
    if allowed - new or new - old - allowed:
        raise ValueError("Review scope does not match the publication")
    for lang, folder in (("ko", ""), ("en", "en")):
        for name in sorted(old):
            origin, candidate = before[lang][name], after[lang][name]
            def anchors(page):
                return [key for level, key, _ in page["headings"] if level != "h1"]
            prior, current = anchors(origin), anchors(candidate)
            if (not set(prior).issubset(current) or len(set(current)) != len(current)
                    or "" in current):
                raise ValueError(f"Missing or repeated anchor in {lang}/{name}")
            if name in allowed:
                continue
            def article(root):
                base = root / folder
                md = base / "download" / "pages" / (name[:-5] + ".md")
                html = (base / name).read_text("utf8")
                drawings = re.findall(r"<svg\b[^>]*\bdata-view=.*?</svg>", html, re.S)
                return md.read_bytes(), drawings
            if (origin["headings"] != candidate["headings"]
                    or origin["figures"] != candidate["figures"]
                    or article(previous) != article(stage)):
                raise ValueError(f"Unreviewed article or figure change: {lang}/{name}")
    return sorted(new - old)


def main():
    import argparse
    from pathlib import Path
    from .state_io import read_json, save
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    check = modes.add_parser("titles")
    check.add_argument("--groups", type=Path)
    extension = modes.add_parser("extension")
    extension.add_argument("previous", type=Path)
    extension.add_argument("stage", type=Path)
    extension.add_argument("--changed", action="append", default=[])
    for key in ("stage", "titles", "links"):
        check.add_argument(key, type=Path)
    evidence = modes.add_parser("evidence")
    for key in ("source", "plan", "pages", "out"):
        evidence.add_argument(key, type=Path)
    evidence.add_argument("--previous", type=Path)
    args = parser.parse_args()
    if args.mode == "extension":
        for name in verify_extension(args.previous, args.stage, args.changed):
            print(name)
    elif args.mode == "titles":
        print(reviewed_digest(args.stage, read_json(args.titles), read_json(args.links),
                              read_json(args.groups) if args.groups else ()))
    else:
        save(args.out, evidence_index(args.source, read_json(args.plan), read_json(args.pages),
                                     read_json(args.previous) if args.previous else None))


if __name__ == "__main__":
    main()
