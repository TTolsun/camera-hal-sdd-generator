"""Compact layouts. The captions can change, the original directed edges cannot."""
from collections import defaultdict


def draw(d, view, wrap, colors):
    ink, green, muted, soft, line, dark = colors
    rows = view["rows"]
    lookup = {r["refs"]: r for r in rows}
    if list(lookup) != [k for k in d.labels if ">" not in k] or len(rows) != len(lookup):
        raise ValueError("Changed compact event set")
    incoming = defaultdict(list)
    for r in rows:
        for edge in r["routes"]:
            if edge["refs"] != r["refs"] + ">" + edge["target"] or edge["refs"] not in d.labels:
                raise ValueError("Changed compact route")
            incoming[edge["target"]].append((r, edge))
    if view["note"] != " · ".join(view["notes"]):
        raise ValueError("Changed figure notes")
    lanes = view.get("lanes", [])
    if lanes and view.get("uml", {}).get("type") != "sequence" and lanes != list(dict.fromkeys(r["actor"] for r in rows)):
        raise ValueError("Changed lane order")

    def height(text, w, size):
        return len(wrap(text, w, size)) * (size + 11)

    def arrow(x, y, length):
        d.line(f"M{x} {y}v{length}m-5 -6l5 6 5 -6")

    def caption(edge, x, y, w):
        d.bind(edge)
        d.text(x, y, edge["condition"], w, 14, muted, 500, True)
        d.add("</g>")

    def effects(r, w, size, x=None, y=None, end=False, center=False):
        total = 0
        for i, value in enumerate([r["detail"], *r.get("changes", [])]):
            font = size if not i else 14
            if x is not None:
                color = "white" if end else (green if i else ink)
                d.text(x, y+total, value, w, font, color, 600 if i else 500, center)
            total += height(value, w, font)
        return total

    def node(r, x, y, w, actor=False):
        label = (r["actor"] + " · " if actor else "") + r["label"]
        h = height(label, w-32, 17) + effects(r, w-32, 15) + 10
        end = not r["routes"]
        d.bind(r)
        d.box(x, y, w, h, dark if end else soft, line, 12)
        dy = d.text(x+w/2, y+23, label, w-32, 17, "white" if end else dark, 700, True)
        effects(r, w-32, 15, x+w/2, dy, end, True)
        d.add("</g>")
        return y+h

    def lane_header():
        for i, actor in enumerate(lanes):
            x = 24+384*i
            d.box(x, d.y, 360, 40, dark, r=8)
            d.text(x+180, d.y+26, actor, 330, 17, "white", 700, True)
        d.y += 52

    if "uml" in view:
        from .uml_views import NOTATION
        if NOTATION.get(d.kind) != view["uml"]["type"]:
            raise ValueError("Inconsistent UML layout")
    if "uml" in view and d.kind != "branch":
        from .uml_drawing import draw as draw_uml
        draw_uml(d, view, wrap, colors, incoming)
    elif d.kind == "swimlane":
        lane_header()
        bottom = {}
        for r in rows:
            col = lanes.index(r["actor"])
            x = 24+384*col
            links = incoming[r["refs"]]
            if not links:
                top = d.y
            else:
                if len(links) != 1:
                    raise ValueError("Complex join requires a routed graph")
                parent, edge = links[0]
                y = bottom[parent["refs"]]
                mid = x+180
                cross = parent["actor"] != r["actor"]
                if cross:
                    d.line(f"M{mid+(384 if col==0 else -384)} {y+10}H{mid}")
                top = y+height(edge["condition"], 310, 14)+26
                arrow(mid, y+10 if cross else y, top-y-(10 if cross else 0)-3)
                d.box(mid-162, y+14, 324, top-y-26, "white")
                caption(edge, mid, y+31, 310)
            bottom[r["refs"]] = node(r, x, top, 360)
        d.y = max(bottom.values()) + 12
    elif d.kind == "branch":
        from . import branch_panels
        if len({(r["actor"], r["label"]) for r in rows}) != len(rows):
            raise ValueError("Ambiguous branch destination")
        if view.get("presentation") == "layered":
            from .panel_layout import layers, draw as draw_layers
            levels = layers(rows)
            if not levels:
                raise ValueError("Layered view would change routing")
            draw_layers(d, lookup, levels, node, height, colors)
        elif view.get("presentation") == "retry-comparison":
            from .panel_layout import retry_paths, draw_retry
            paths = retry_paths(rows, wrap)
            if not paths:
                raise ValueError("Retry comparison would change routing")
            draw_retry(d, lookup, paths, node, height, colors)
        elif ("presentation" not in view and "uml" in view
              and (layout := branch_panels.choose(rows, wrap))):
            branch_panels.draw(d, rows, layout, node, height, colors)
        else:
            # Arbitrary forks and joins use named destinations, never implied row ordering.
            for r in rows:
                y = d.y
                end = node(r, 24, y, 320, True)
                for edge in r["routes"]:
                    d.bind(edge)
                    target = lookup[edge["target"]]
                    d.line(f"M352 {y+18}h26m-6 -5l6 5 -6 5")
                    y = d.text(392, y+22, edge["condition"], 370, 14, muted)
                    y = d.text(392, y, target["actor"]+" · "+target["label"], 370, 16, dark, 700)+6
                    d.add("</g>")
                d.y = max(end, y) + 14
    else:
        if d.kind == "sequence":
            lane_header()
        for i, r in enumerate(rows):
            y = d.y
            if d.kind == "sequence":
                left = lanes.index(r["actor"]) == 0
                d.y = node(r, 156, y, 480)
                d.line(f"M{144 if left else 648} {y+18}v{d.y-y-32}", green)
            else:
                time = d.kind == "timeline"
                x = 82 if time else 24
                label = r["actor"] + " · " + r["label"]
                h = max(height(label, 345-(x-24), 17), effects(r, 333, 16))+19
                if time:
                    d.line(f"M48 {y}v{h}")
                    d.add(f'<circle cx="48" cy="{y+h/2}" r="7" fill="{green}"/>')
                d.bind(r)
                d.box(x, y, 768-x, h, soft if r["routes"] else dark, line, 10 if time else 19)
                d.text(x+15, y+27, label, 345-(x-24), 17, dark if r["routes"] else "white", 700)
                effects(r, 333, 16, 409, y+27, not r["routes"])
                d.add("</g>")
                d.y += h
            if r["routes"]:
                if len(r["routes"]) != 1 or i+1 == len(rows) or r["routes"][0]["target"] != rows[i+1]["refs"]:
                    raise ValueError("Cannot serialize a fork or unordered path")
                edge = r["routes"][0]
                if d.kind == "sequence":
                    left = lanes.index(r["actor"]) == 0
                    same = r["actor"] == rows[i+1]["actor"]
                    dx = 504 if left else -504
                    start = 144 if left else 648
                    if same:
                        d.line(f"M{start} {d.y}v36m-5 -6l5 6 5 -6")
                    else:
                        a = -7 if left else 7
                        d.line(f"M{start} {d.y+29}h{dx}m{a} -5l{-a} 5 {a} -5")
                    caption(edge, 396, d.y+19, 460)
                    d.y += 40
                else:
                    arrow(48 if d.kind=="timeline" else 202, d.y, 29)
                    caption(edge, 415, d.y+20, 390)
                    d.y += 32
        d.y += 10

    if not view["notes"]:
        return
    d.line(f"M24 {d.y}H768", line)
    d.y += 12
    for note in view["notes"]:
        d.add(f'<circle cx="33" cy="{d.y+12}" r="3" fill="{green}"/>')
        d.y = d.text(47, d.y+17, note, 715, 15, muted, 400) - 14
    d.y += 10
