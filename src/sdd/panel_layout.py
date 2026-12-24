"""Layer small forks and joins only when the edges need no crossings."""


def layers(rows):
    parents = {r["refs"]: set() for r in rows}
    for r in rows:
        for e in r["routes"]:
            parents[e["target"]].add(r["refs"])
    levels = []
    remaining = set(parents)
    while remaining:
        level = [k for k, p in parents.items() if k in remaining and not p & remaining]
        if not level or len(level) > 3:
            return []  # cycle or a lane too narrow to read
        if levels:
            previous = levels[-1]
            if any(not parents[k].issubset(previous) for k in level):
                return []  # skip edges need named destinations
            if min(len(level), len(previous)) > 1:
                # No fan-in and fan-out in the same gap.
                if any(len(parents[k]) != 1 for k in level):
                    return []
                level.sort(key=lambda k: previous.index(next(iter(parents[k]))))
                # A shared bend height is safe only when different sources'
                # horizontal spans are disjoint, including the end points.
                spans = {}
                for i, key in enumerate(level):
                    parent = next(iter(parents[key]))
                    a = (previous.index(parent) + .5) / len(previous)
                    b = (i + .5) / len(level)
                    lo, hi = spans.get(parent, (a, a))
                    spans[parent] = (min(lo, b), max(hi, b))
                intervals = sorted(spans.values())
                if any(left[1] >= right[0] for left, right in zip(intervals, intervals[1:])):
                    return []
        levels.append(level)
        remaining.difference_update(level)
    return levels


def draw(d, lookup, levels, node, height, colors):
    """One column per target on a split, one per source on a merge."""
    _, accent, _, _, _, _ = colors
    d.add('<g data-layout="layered">')
    previous = {}
    for level in levels:
        pitch = 756 // len(level)
        centers = {key: 18 + i*pitch + pitch//2 for i, key in enumerate(level)}
        if previous:
            links = [(key, e) for key in previous for e in lookup[key]["routes"]]
            merging = len(level) == 1
            width = 756 // (len(previous) if merging else len(level)) - 26
            h = max(height(e["condition"], width, 14) for _, e in links)
            bottom = d.y + h + 52
            for key, edge in links:
                a, b = previous[key], centers[edge["target"]]
                x = a if merging else b
                bend = bottom-16 if merging else d.y+12
                d.bind(edge)
                d.line(f"M{a} {d.y}V{bend}H{b}V{bottom-3}m-5 -6l5 6 5 -6")
                if edge["condition"]:
                    d.box(x-width/2, d.y+17, width, h+2, "white", r=0)
                    d.text(x, d.y+33, edge["condition"], width, 14, accent, 600, True)
                d.add("</g>")
            d.y = bottom
        width = min(540, pitch-16)
        ends = {k: node(lookup[k], x-width/2, d.y, width, True) for k, x in centers.items()}
        d.y = max(ends.values())
        for k, y in ends.items():
            if lookup[k]["routes"] and y < d.y:
                d.line(f"M{centers[k]} {y}V{d.y}")
        previous = centers
    d.y += 16
    d.add("</g>")
