"""Compile small responsibility trees and time markers from reviewed bilingual rows."""
from hashlib import sha256

from .process_views import render_view
from .system_map import _label


def _tree(rows, lang):
    children = {i: [] for i in range(1, len(rows)+1)}
    nodes, links, edges = [], [], []
    for i, (parent, name, action) in enumerate(rows, 1):
        if (type(parent) is not int or not 0 <= parent < i or
                (i == 1) != (parent == 0) or bool(action) != bool(parent)):
            raise ValueError("Expected a single rooted responsibility tree")
        nodes.append(f'  v{i}["{name}"]')
        if parent:
            children[parent].append(i)
            links.append([f"v{parent}", f"v{i}", "control"])
            edges.append(f'  v{parent} -->|"{action}"| v{i}')

    # Each subtree spans exactly its own leaves, so siblings never cross.
    leaves = sum(not group for group in children.values())
    boxes = {}

    def place(i, depth, first):
        stop = first
        for child in children[i]:
            stop = place(child, depth+1, stop)
        stop = max(stop, first+1)
        boxes[f"v{i}"] = [depth, 24+756*first//leaves, 12+756*stop//leaves]
        return stop

    place(1, 0, 0)
    if len(links) < 1 or len({r[1] for r in rows}) != len(rows):
        raise ValueError("Expected distinct responsibility nodes")
    legend = "역할 관계" if lang == "ko" else "Responsibility"
    layers = dict(boxes=boxes, bands=[[0, legend]], focus="v1", lanes=[None]*len(links),
                  frames=[], related=[])
    return nodes+edges, dict(kind="structure", layers=layers, roles=dict.fromkeys(boxes, ""),
                             links=links, legend={"control": legend})


def _timeline(rows, groups):
    statements, steps = [], []
    if (not groups or any(type(n) is not int or not 1 <= n <= 3 for n in groups)
            or sum(groups) != len(rows)):
        raise ValueError("Invalid timeline alternatives")
    previous = []
    pos = 0
    for count in groups:
        items, current = [], []
        for phase, label, detail in rows[pos:pos+count]:
            pos += 1
            ref = f"v{pos}"
            current.append(ref)
            statements.append(f'  {ref}["{phase} · {label} · {detail}"]')
            for source in previous:
                statements.append(f"  {source} --> {ref}")
            refs = " ".join([ref, *(source+">"+ref for source in previous)])
            items.append(dict(refs=refs, label=label if count == 1 else phase+" · "+label,
                              detail=detail))
        steps.append(dict(phase=phase if count == 1 else "", items=items))
        previous = current
    return statements, dict(kind="timeline", rows=steps)


def _order(rows, lang):
    """Two jobs with independent readiness and FIFO notification."""
    phases = {"submit": ("장치 제출 (submit)", "Device submission (submit)"),
              "ready": ("처리 완료", "Processing complete"),
              "notify": ("완료 신호 발신", "Completion signal emitted")}
    lanes, ready, emitted, events = [], set(), [], []
    for actor, event, detail in rows:
        if event == "submit" and actor not in lanes:
            lanes.append(actor)
        elif event == "ready" and actor in lanes and actor not in ready:
            ready.add(actor)
        elif (event == "notify" and actor in ready
              and len(emitted) < len(lanes) and lanes[len(emitted)] == actor):
            emitted.append(actor)
        else:
            raise ValueError("Invalid FIFO event order")
        events.append((actor, phases[event][lang == "en"], detail))
    if len(lanes) != 2 or emitted != lanes:
        raise ValueError("Incomplete FIFO example")
    lines, view = _timeline(events, [1]*len(events))
    view.update(kind="order", lanes=lanes)
    return lines, view


def compile_illustration(pair):
    ko, en = pair["ko"], pair["en"]
    kind = ko["kind"]
    if (kind != en["kind"] or kind not in ("tree", "timeline", "order")
            or len(ko["rows"]) < 2 or len(ko["rows"]) != len(en["rows"])):
        raise ValueError("Different or unsupported illustration structure")
    result = {}
    for lang in ("ko", "en"):
        def label(a, b):
            return _label(dict(ko=a, en=b), lang)

        rows = []
        for a, b in zip(ko["rows"], en["rows"], strict=True):
            if len(a) != 3 or len(b) != 3:
                raise ValueError("Expected three fields per illustration row")
            if kind == "order" and (a[:2] != b[:2] or "groups" in pair):
                raise ValueError("Different or grouped FIFO events")
            if kind == "tree":
                if (type(a[0]) is not int or type(b[0]) is not int or a[0] != b[0]
                        or (not a[0] and (a[2] or b[2]))):
                    raise ValueError("Different responsibility parents")
                rows.append([a[0], label(a[1], b[1]), label(a[2], b[2]) if a[0] else ""])
            else:
                rows.append([label(x, y) for x, y in zip(a, b)])
        groups = pair.get("groups", [1]*len(rows))
        if kind == "order":
            lines, view = _order(rows, lang)
        else:
            lines, view = _tree(rows, lang) if kind == "tree" else _timeline(rows, groups)
        graph = "\n".join(["flowchart TB", *lines])
        view.update(language=lang, title=label(ko["title"], en["title"]),
                    note=label(ko["note"], en["note"]), sha256=sha256(graph.encode()).hexdigest())
        result[lang] = dict(graph=graph, view=view, svg=render_view(graph, view))
    return result


def insert_illustration(article, section, anchor, pair, views, english, links, titles):
    """Insert a reviewed pair in source order, before the following heading."""
    import re

    if (not re.fullmatch(r"[a-zA-Z0-9_-]+", anchor) or anchor in titles or anchor in links
            or "{#"+anchor+"}" in article
            or any(item["title"] == pair["ko"]["title"] for item in views)
            or len(views) != len(english) or len(links) != len(views)):
        raise ValueError("Duplicate illustration or stale figure inventory")
    headings = list(re.finditer(r"(?m)^#{2,3} .+ \{#([^}]+)\}$", article))
    matches = [i for i, h in enumerate(headings) if h[1] == section]
    if len(matches) != 1:
        raise ValueError("Expected one illustration section")
    index = matches[0]
    end = headings[index+1].start() if index+1 < len(headings) else len(article)
    if "~~~mermaid" in article[headings[index].end():end]:
        raise ValueError("Review existing illustration before adding another")
    position = article[:end].count("~~~mermaid\n")
    if article.count("~~~mermaid\n") != len(views):
        raise ValueError("Unmapped chapter illustration")
    figures = compile_illustration(pair)
    ko = figures["ko"]
    views.insert(position, ko["view"])
    english.insert(position, figures["en"]["svg"])
    links.insert(position, anchor)
    titles[anchor] = {lang: item["view"]["title"] for lang, item in figures.items()}
    block = f'### {ko["view"]["title"]} {{#{anchor}}}\n\n~~~mermaid\n{ko["graph"]}\n~~~'
    return article[:end].rstrip()+"\n\n"+block+"\n\n"+article[end:]
