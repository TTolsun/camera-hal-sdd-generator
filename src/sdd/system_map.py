"""Project-neutral, evidence-bound bilingual maps. Only the projections are public."""
from hashlib import sha256
from pathlib import Path
import re

from .process_views import render_view


def evidence_changes(root, sources, edges, diagrams=None):
    """Compare exact reviewed line windows; return the affected relationship IDs."""
    root = Path(root).resolve()
    changed = set()
    for key, source in sources.items():
        path = (root / source["path"]).resolve()
        start, end = source["start"], source["end"]
        if not path.is_relative_to(root) or not 1 <= start <= end:
            raise ValueError(f"Invalid map evidence: {key}")
        lines = path.read_text("utf8").splitlines()
        part = "\n".join(lines[start-1:end])
        if not part.strip() or end > len(lines) or sha256(part.encode()).hexdigest() != source["sha256"]:
            changed.add(key)
    affected, used = [], set()
    dependencies = [(key, edge.get("proof")) for key, edge in edges.items()]
    for key, diagram in (diagrams or {}).items():
        for field in ("lead", "lesson", "note"):
            if field in diagram:
                dependencies.append((f"{key}.{field}", diagram.get("proof", {}).get(field)))
    for name, refs in dependencies:
        if not refs or not isinstance(refs, list) or set(refs) - sources.keys():
            raise ValueError(f"Missing map evidence: {name}")
        used.update(refs)
        if changed.intersection(refs):
            affected.append(name)
    if sources.keys() - used:
        raise ValueError(f"Unbound map evidence: {sorted(sources.keys() - used)}")
    return affected


def _label(pair, lang):
    if set(pair) != {"ko", "en"} or re.search("[가-힣]", pair["en"]):
        raise ValueError("Expected bilingual map label")
    text = pair[lang]
    if not text.strip() or re.search(r'[<>"|\r\n]', text):
        raise ValueError(f"Invalid map label: {text}")
    return text


def project(model, root, chapters):
    """Compile both languages from one topology; never export sources or future chapters."""
    nodes, edges = model["nodes"], model["edges"]
    if (not chapters or set(model["topics"]) != set(chapters)
            or set(model["topics"].values()) - nodes.keys()):
        raise ValueError("Incomplete chapter map")
    changed = evidence_changes(root, model["sources"], edges, model["diagrams"])
    if changed:
        raise ValueError(f"Review changed map evidence: {changed}")
    used, covered, result = set(), set(), {}
    for name, diagram in model["diagrams"].items():
        rows = diagram["edges"]
        if not rows or len(rows) != len(set(rows)) or set(rows) - edges.keys():
            raise ValueError(f"Invalid relationships in {name}")
        used.update(rows)
        groups = diagram.get("groups")
        if groups is not None:
            if (not groups or diagram.get("positions") or any(not g["edges"] for g in groups)
                    or [key for g in groups for key in g["edges"]] != rows):
                raise ValueError(f"Invalid relationship groups in {name}")
        ids = {}
        for key in rows:
            for node in (edges[key]["source"], edges[key]["target"]):
                if node not in nodes:
                    raise ValueError(f"Unknown component: {node}")
                ids.setdefault(node, f"v{len(ids)+1}")
        covered.update(ids)
        result[name] = {}
        for lang in ("ko", "en"):
            lines, roles, links = ["flowchart TB"], {}, []
            for key, ref in ids.items():
                label = _label(nodes[key]["name"], lang)
                roles[ref] = _label(nodes[key]["role"], lang)
                lines.append(f'  {ref}["{label}"]')
            for key in rows:
                edge = edges[key]
                a, b = ids[edge["source"]], ids[edge["target"]]
                lines.append(f'  {a} -->|"{_label(edge["label"], lang)}"| {b}')
                links.append([a, b, edge["kind"]])
            graph = "\n".join(lines)
            layout = {ids[k]: pos for k, pos in diagram.get("positions", {}).items()}
            view = dict(kind="structure" if layout else "trace", language=lang,
                        title=_label(diagram["title"], lang), note=_label(diagram["note"], lang),
                        sha256=sha256(graph.encode()).hexdigest(), positions=layout,
                        roles=roles, links=links,
                        legend={k: _label(v, lang) for k, v in model["legend"].items()})
            if groups:
                view["kind"] = "structure"
                view["groups"] = [dict(title=_label(g["title"], lang), count=len(g["edges"]))
                                  for g in groups]
            if "layers" in diagram:
                layers = diagram["layers"]
                frames = layers.get("frames", [])
                members = [n for frame in frames for n in frame]
                related = layers.get("related", [])
                if (groups is not None or layout or "branches" in diagram
                        or set(layers["boxes"]) != set(ids) or layers["focus"] not in ids
                        or any(not frame for frame in frames) or len(members) != len(set(members))
                        or (set(members) | set(related)) - ids.keys()
                        or set(layers.get("lanes", {})) - set(rows)):
                    raise ValueError(f"Invalid layer components in {name}")
                view.update(kind="structure", layers=dict(
                    boxes={ids[k]: box for k, box in layers["boxes"].items()},
                    bands=[[row, _label(title, lang)] for row, title in layers["bands"]],
                    frames=[[ids[n] for n in frame] for frame in frames],
                    related=[ids[n] for n in related],
                    lanes=[layers.get("lanes", {}).get(k) for k in rows],
                    focus=ids[layers["focus"]]))
            if "branches" in diagram:
                branches = diagram["branches"]
                if (layout or groups or not branches or len(set(branches)) != len(branches)
                        or set(branches) - set(rows)):
                    raise ValueError(f"Invalid failure branches: {name}")
                view["branches"] = [rows.index(k) for k in branches]
            result[name][lang] = dict(graph=graph, view=view, svg=render_view(graph, view))
    if used != edges.keys() or covered != nodes.keys():
        raise ValueError("Unmapped relationship or component")
    return result

def chapter_rows(model, chapters, published, lang):
    """Return only released chapter routes, in book order, with localized component names."""
    if set(published) - set(chapters):
        raise ValueError("Unknown published topic")
    for topic in chapters:
        if topic in published:
            node = model["nodes"][model["topics"][topic]]
            yield [_label(node["name"], lang), *published[topic]]


def guide_bundle(model, root, chapters, titles):
    """Build a reader fragment and the companion inputs for the bilingual exporter."""
    figures = project(model, root, chapters)
    parts, views, translated, headings, strings = [], [], [], {}, {}
    seen_pages, published = set(), {}

    def text(pair):
        ko, en = _label(pair, "ko"), _label(pair, "en")
        if strings.setdefault(ko, en) != en:
            raise ValueError(f"Conflicting map translation: {ko}")
        return ko

    for name, langs in figures.items():
        if not re.fullmatch("[a-z][a-z0-9-]*", name):
            raise ValueError(f"Invalid map anchor: {name}")
        aid = "fig-" + name
        diagram = model["diagrams"][name]
        headings[aid] = diagram["title"]
        parts.extend([f"### {text(diagram['title'])} {{#{aid}}}", text(diagram["lead"]),
                      "~~~mermaid\n" + langs["ko"]["graph"] + "\n~~~"])
        lesson = diagram["lesson"]
        for ko, en in zip(lesson["ko"].splitlines(), lesson["en"].splitlines(), strict=True):
            parts.append(text(dict(ko=ko, en=en)))
        views.append(langs["ko"]["view"])
        translated.append(langs["en"]["svg"])

    for topic, spec in chapters.items():
        # Legacy lists still require both documents. A role map makes omissions explicit.
        if isinstance(spec, dict):
            roles = ("vendors", "developers")
            if not spec or spec.keys() - set(roles):
                raise ValueError(f"Invalid reader roles for {topic}")
            slots = [spec.get(role) for role in roles]
            pages = list(spec.values())
        else:
            if not isinstance(spec, list) or len(spec) != 2:
                raise ValueError(f"Expected two distinct reader routes for {topic}")
            slots = pages = spec
        if (any(not isinstance(p, str) or not re.fullmatch("[A-Za-z0-9_-]+", p) for p in pages)
                or len(set(pages)) != len(pages) or seen_pages.intersection(pages)):
            raise ValueError(f"Invalid or duplicate reader routes for {topic}")
        seen_pages.update(pages)
        if not any(key in titles for key in pages):
            continue
        links = []
        for key in slots:
            if key is None:
                links.append("—")
                continue
            if key not in titles:
                raise ValueError(f"Incomplete or invalid reader routes for {topic}")
            label = text(titles[key]["menu"])
            if re.search(r"[\[\]]", label):
                raise ValueError(f"Invalid map link label: {label}")
            links.append(f"[{label}]({key}.md)")
        published[topic] = links
    if {k for k, v in titles.items() if "menu" in v} - seen_pages:
        raise ValueError("Published reader page missing from chapter plan")
    if published:
        parts.append(text(model["table"]["tableLead"]))
        rows = [[text(model["table"]["component"]), "For Vendors", "For Developers"], ["---"] * 3]
        for topic in published:
            text(model["nodes"][model["topics"][topic]]["name"])
        rows.extend(chapter_rows(model, chapters, published, "ko"))
        parts.append("\n".join("| " + " | ".join(row) + " |" for row in rows))
    return dict(markdown="\n\n".join(parts), views=views, localized_figures=translated,
                titles=headings, links=list(headings), strings=strings)



def main():
    import argparse
    from .state_io import read_json, save

    parser = argparse.ArgumentParser(description="Compile reviewed bilingual component maps")
    parser.add_argument("model", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("chapters", type=Path, help="JSON object keyed by chapter ID")
    parser.add_argument("output", type=Path)
    parser.add_argument("--titles", type=Path, help="Reviewed title inventory of released pages")
    parser.add_argument("--routes", type=Path, help="Overview components and chapter decisions")
    parser.add_argument("--route-review", type=Path, help="Independent chapter route fingerprints")
    parser.add_argument("--figure-links", type=Path, help="Reviewed figure anchors by chapter")
    parser.add_argument("--design-root", type=Path, help="Snapshot of reviewed design inputs")
    parser.add_argument("--inventory", type=Path, help="Independent design and relation inventory")
    parser.add_argument("--decisions", type=Path, help="Disposition of each inventory item")
    parser.add_argument("--requirements", type=Path, help="Reviewed view order, routes and digests")
    parser.add_argument("--book-plan", type=Path, help="Concept owners, tasks and prerequisites")
    args = parser.parse_args()
    inputs = read_json(args.model), args.source, read_json(args.chapters)
    if args.book_plan:
        from .book_plan import validate_plan
        inventory = {key: list(pages.values()) if isinstance(pages, dict) else pages
                     for key, pages in inputs[2].items()}
        validate_plan(read_json(args.book_plan), inventory)
    if args.requirements:
        from .map_scope import verify_requirements
        verify_requirements(inputs[0], read_json(args.requirements), args.source)
    scope = args.design_root, args.inventory, args.decisions
    if any(scope):
        if not all(scope):
            parser.error("--design-root, --inventory and --decisions must be supplied together")
        from .map_scope import verify_scope
        verify_scope(args.design_root, read_json(args.inventory), read_json(args.decisions),
                     inputs[0], inputs[2])
    route_inputs = args.routes, args.route_review, args.figure_links
    if any(route_inputs) and not (all(route_inputs) and args.titles):
        parser.error("Routes require --titles, --routes, --route-review and --figure-links")
    titles = read_json(args.titles) if args.titles else None
    output = guide_bundle(*inputs, titles) if args.titles else project(*inputs)
    if args.routes:
        from .chapter_routes import compile_routes
        links = read_json(args.figure_links)
        if links["index"] != output["links"]:
            raise ValueError("Changed overview illustration order")
        articles, strings = compile_routes(inputs[0], titles, links, read_json(args.routes),
                                          read_json(args.route_review))
        output["chapter_routes"] = articles
        for key, value in strings.items():
            if output["strings"].setdefault(key, value) != value:
                raise ValueError(f"Conflicting chapter translation: {key}")
    save(args.output, output)


if __name__ == "__main__":
    main()
