"""Compile reviewed routes from overview components to chapter illustrations."""
import re

from .editorial_titles import fingerprint


def _plain(text):
    if (not isinstance(text, str) or not text.strip() or text != text.strip()
            or re.search(r"[\r\n<>\[\]|`]", text)):
        raise ValueError(f"Invalid reading route text: {text!r}")
    return text


def route_fingerprint(model, page, route, target):
    """Bind every displayed endpoint, its role and the legend to the review."""
    graph = model["diagrams"][route["guide"]]
    edges = [model["edges"][e] for e in graph["edges"]]
    nodes = {edge[k]: model["nodes"][edge[k]] for edge in edges for k in ("source", "target")}
    return fingerprint([page, route, graph, edges, nodes, model["legend"], target])


def compile_routes(model, titles, links, routes, reviewed):
    """Return Markdown and translation units. Require an independent chapter inventory."""
    pages = {k for k, v in titles.items() if "menu" in v}
    if not pages or pages != routes.keys() or pages != reviewed.keys():
        raise ValueError("Missing or unexpected reading routes")
    articles, strings = {}, {}
    for page in sorted(pages):
        route = routes[page]
        guide, node, detail = (route[k] for k in ("guide", "node", "detail"))
        if not all(re.fullmatch(r"[a-zA-Z0-9_-]+", key) for key in (guide, node, detail)):
            raise ValueError("Unsafe reading route")
        graph = model["diagrams"][guide]
        edges = [model["edges"][e] for e in graph["edges"]]
        if not any(node in (e["source"], e["target"]) for e in edges):
            raise ValueError(f"Absent overview component on {page}")
        if (detail not in titles[page] or links[page].count(detail) != 1
                or "fig-"+guide not in links["index"]
                or titles["index"]["fig-"+guide] != graph["title"]):
            raise ValueError(f"Missing illustration on {page}")
        target = titles[page][detail]
        component = model["nodes"][node]["name"]
        if route_fingerprint(model, page, route, target) != reviewed[page]:
            raise ValueError(f"Review changed reading route on {page}")

        def unit(pair):
            ko, en = _plain(pair["ko"]), _plain(pair["en"])
            if re.search("[가-힣]", en) or strings.setdefault(ko, en) != en:
                raise ValueError(f"Conflicting reading route translation on {page}")
            return ko

        label = unit({lang: graph["title"][lang]+" · "+component[lang] for lang in ("ko", "en")})

        def prose(field):
            pair = route[field].copy()
            terms = route.get("identifiers", [])
            used = sorted((t for t in terms if t in pair["ko"]), key=pair["ko"].index)
            slot = 0
            for term in used:
                if (not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", term)
                        or any(text.count(term) != 1 for text in pair.values())):
                    raise ValueError(f"Ambiguous code identifier on {page}")
                before = pair["ko"].split(term)[0]
                marker = "{{%d}}" % (slot + int(bool(before) and not before.endswith("}}")))
                slot = int(marker[2:-2])+1
                pair = {lang: text.replace(term, marker) for lang, text in pair.items()}
            unit(pair)
            text = route[field]["ko"]
            for term in used:
                text = text.replace(term, f"`{term}`")
            return text

        articles[page] = dict(
            intro=(f"**{prose('question')}**\n\n"
                   f"[{label}](index.md#fig-{guide}) · [{unit(target)}](#{detail})\n"
                   "{: .chapter-route}"),
            detail=detail, decision=prose("decision"))
    return articles, strings


def apply_route(article, route):
    """Keep the original opening and put the decision next to its diagram."""
    heading, split, body = article.partition("\n## ")
    if not heading.startswith("# ") or not split or "{: .chapter-route}" in article:
        raise ValueError("Expected a chapter with one route insertion point")
    target = "{#" + route["detail"] + "}\n"
    if body.count(target) != 1:
        raise ValueError("Missing or duplicate illustration target")
    before, _, after = body.partition(target)
    section = re.split(r"(?m)^#{2,3} ", after, maxsplit=1)[0]
    opening = "~~~mermaid\n"
    if section.count(opening) != 1:
        raise ValueError("Expected a single illustration at reading route target")
    body = before + target + after.replace(opening, route["decision"]+"\n\n"+opening, 1)
    return heading.rstrip() + "\n\n" + route["intro"] + "\n" + split + body


def verify_section_reviews(inventory, decisions, issues, additions):
    """Require a reason for every scoped question and a remedy for blocking gaps."""
    if not inventory or inventory.keys() != decisions.keys():
        raise ValueError("Changed chapter review scope")
    required = set()
    for item in issues:
        page, anchor = item["page"], item["id"]
        if (anchor not in inventory.get(page, {}) or not item["reason"].strip()
                or item["severity"] not in ("Critical", "Major", "Minor", "Query")):
            raise ValueError("Invalid section finding")
        if item["severity"] in ("Critical", "Major"):
            required.add((page, anchor))
    for page, sections in inventory.items():
        if not sections or sections.keys() != decisions[page].keys():
            raise ValueError(f"Changed section inventory: {page}")
        for anchor, source in sections.items():
            decision = decisions[page][anchor]
            if (not decision["reason"].strip() or decision["input"] != fingerprint(source)
                    or decision["status"] not in ("keep", "add", "table", "omit")):
                raise ValueError(f"Incomplete section decision: {page}#{anchor}")
            if decision["status"] == "add":
                required.add((page, anchor))
            elif (page, anchor) in required:
                raise ValueError(f"Unresolved section finding: {page}#{anchor}")
    if required != set(additions):
        raise ValueError("Unreviewed or missing chapter illustrations")
    for page, anchor in required:
        if fingerprint(additions[page, anchor]) != decisions[page][anchor].get("reviewed"):
            raise ValueError(f"Changed chapter illustration: {page}#{anchor}")
