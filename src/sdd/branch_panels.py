"""Extra compact branch layouts for graphs that cannot use simple layers."""


def _returns(rows):
    graph = {r["refs"]: [e["target"] for e in r["routes"]] for r in rows}
    result = set()
    earlier = set()
    for source, targets in graph.items():
        earlier.add(source)
        for target in earlier.intersection(targets):
            pending, seen = [target], set()
            while pending:
                current = pending.pop()
                if current == source:
                    result.add((source, target))
                    break
                if current not in seen:
                    seen.add(current)
                    pending.extend(graph[current])
    return result


def choose(rows, wrap):
    """Prefer an exact common exit or independent outcomes over generic routes."""
    if len(rows) < 3:
        return None
    ids = [r["refs"] for r in rows]
    targets = [[e["target"] for e in r["routes"]] for r in rows]
    try:
        for row in rows:
            for v in (row["actor"], row["label"], row["detail"], *row.get("changes", [])):
                wrap(v, 304, 17)
            for e in row["routes"]:
                wrap(e["condition"], 224, 14)
    except ValueError:
        return None  # the original wider layout may fit
    if (len(ids) == 5 and len(targets[0]) == 4 and set(targets[0]) == set(ids[1:])
            and not any(targets[1:])):
        return "outcome-grid"
    if not any(targets[-2:]) and len(rows) >= 4:
        for i, pair in enumerate(targets[:-2]):
            if len(pair) != 2 or set(pair) != {ids[i+1], ids[-1]}:
                break
        else:
            return "check-chain"
    if max(map(len, targets)) <= 3:
        return "return-map" if _returns(rows) else "decision-cards"
    return None


def draw(d, rows, kind, node, height, colors):
    ink, accent, _, _, line, _ = colors
    by_id = {r["refs"]: r for r in rows}
    positions = {k: i for i, k in enumerate(by_id)}

    def tag(i):
        return chr(65 + i % 26) + (str(i // 26 + 1) if i >= 26 else "")
    actors = len({r["actor"] for r in rows}) > 1
    d.add(f'<g data-layout="{kind}">')

    def condition(edge, x, y, width):
        d.bind(edge)
        bottom = d.text(x, y, edge["condition"], width, 14, accent, 700, True)
        d.add("</g>")
        return bottom

    if kind == "outcome-grid":
        d.y = node(rows[0], 44, d.y, 704, True) + 20
        for i in (0, 2):
            edges = rows[0]["routes"][i:i+2]
            top = d.y + max(height(e["condition"], 320, 14) for e in edges) + 14
            ends = []
            for x, edge in zip((24, 408), edges):
                condition(edge, x+180, d.y+15, 320)
                ends.append(node(by_id[edge["target"]], x, top, 360, actors))
            d.y = max(ends) + 22
    elif kind == "check-chain":
        # Each test has one downward continuation and one shared destination.
        exit_id = rows[-1]["refs"]
        rail_top = None
        for i, row in enumerate(rows[:-2]):
            y = d.y
            bottom = node(row, 24, y, 360, actors or i == 0)
            leave = next(e for e in row["routes"] if e["target"] == exit_id)
            advance = next(e for e in row["routes"] if e["target"] != exit_id)
            h = height(leave["condition"], 248, 14)
            bottom = max(bottom, y+h+24)
            mid = y+18
            rail_top = rail_top or mid
            d.line(f"M384 {mid}H716m-6 -5l6 5 -6 5")
            condition(leave, 550, mid+20, 248)
            top = bottom + height(advance["condition"], 292, 14) + 34
            d.line(f"M204 {bottom}V{top-4}m-5 -6l5 6 5 -6")
            d.box(54, bottom+13, 300, top-bottom-28, "white", r=0)
            condition(advance, 204, bottom+29, 292)
            d.y = top
        d.line(f"M716 {rail_top}V{d.y-4}m-5 -6l5 6 5 -6")
        d.y = max(node(rows[-2], 24, d.y, 360, actors),
                  node(rows[-1], 408, d.y, 360, actors)) + 18
    else:
        # Letters distinguish destinations from event numbers in the source.
        returns = _returns(rows)
        for index, row in enumerate(rows):
            x = 24
            caption = dict(row, label=tag(index) + "  /  " + row["label"])
            d.y = node(caption, x, d.y, 744, actors or row == rows[0])
            routes = row["routes"]
            if len(routes) == 1 and positions[routes[0]["target"]] == index + 1:
                edge = routes[0]
                end = d.y + height(edge["condition"], 604, 14) + 38
                d.line(f"M396 {d.y}V{end-4}m-5 -6l5 6 5 -6")
                d.box(90, d.y+12, 612, end-d.y-26, "white", r=0)
                condition(edge, 396, d.y+28, 604)
                d.y = end
                continue
            if routes:
                pitch = 756 // len(routes)
                width = pitch - 12
                bottom = d.y
                for i, edge in enumerate(routes):
                    pos = positions[edge["target"]]
                    key = tag(pos)
                    if (row["refs"], edge["target"]) in returns:
                        label = "Back to " + key if d.language == "en" else key + "로 돌아감"
                    else:
                        label = "Go to " + key if d.language == "en" else key + "로 이동"
                    left = x+i*pitch
                    mid = left+width/2
                    d.line(f"M{mid} {d.y}v14m-5 -6l5 6 5 -6")
                    d.bind(edge)
                    h = height(edge["condition"], width-16, 14) + height(label, width-16, 15) + 12
                    d.box(left, d.y+18, width, h, "white", line)
                    y = d.text(mid, d.y+39, edge["condition"], width-16, 14, accent, 600, True)
                    d.text(mid, y, label, width-16, 15, ink, 700, True)
                    d.add("</g>")
                    bottom = max(bottom, d.y+18+h)
                d.y = bottom
            d.y += 20
    d.add("</g>")
