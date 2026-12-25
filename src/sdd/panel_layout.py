"""Lay out small decisions only when the edges need no crossings."""


def retry_paths(rows):
    """Two alternatives feeding one operation, with optional one-sided bypass."""
    if len(rows) not in (5, 6):
        return None
    targets = {r["refs"]: {e["target"] for e in r["routes"]} for r in rows}
    for row in rows:
        labels = {"".join(e["condition"].casefold().split()) for e in row["routes"]}
        if ("" in labels or len(labels) != len(row["routes"])
                or len(targets[row["refs"]]) != len(row["routes"])):
            return None
    roots = set(targets).difference(*targets.values())
    ends = [k for k, ts in targets.items() if not ts]
    if len(roots) != 1 or len(ends) != 1:
        return None
    root, = roots
    end, = ends
    choices = [e["target"] for r in rows if r["refs"] == root for e in r["routes"]]
    if len(choices) != 2 or not set(choices) <= targets.keys():
        return None
    a, b = choices
    shared = targets[a] & targets[b]
    if len(shared) != 1:
        return None
    common, = shared
    if (len({root, a, b, common, end}) != 5
            or targets.get(common) != {a, b, end}):
        return None
    bypass = None
    if len(rows) == 6:
        if len(targets[b]) > len(targets[a]):
            a, b = b, a
        extra = set(targets) - {root, a, b, common, end}
        if len(extra) != 1:
            return None
        bypass, = extra
        if targets[bypass] != {a, end}:
            return None
    if targets[b] != shared or targets[a] != (shared | ({bypass} if bypass else set())):
        return None
    # A label that fits a full-width destination may not fit a comparison.
    from .process_views import _wrap
    try:
        for row in rows:
            for edge in row["routes"]:
                _wrap(edge["condition"], 152, 14)
            for value in (row["actor"], row["label"], row["detail"], *row.get("changes", [])):
                _wrap(value, 260, 17)
    except ValueError:
        return None
    return root, a, b, bypass, common, end


def draw_retry(d, lookup, paths, node, height, colors):
    """Keep each action once. Lettered destinations replace crossing back edges."""
    _, accent, muted, _, line, dark = colors
    root, a, b, bypass, common, end = paths
    actors = len({r["actor"] for r in lookup.values()}) > 1
    d.add('<g data-layout="retry-comparison">')

    def link(src, dst, x, y, bottom, width):
        edge = next(e for e in lookup[src]["routes"] if e["target"] == dst)
        d.bind(edge)
        d.line(f"M{x} {y}V{bottom-3}m-5 -6l5 6 5 -6")
        h = height(edge["condition"], width, 14)
        top = (y+bottom-h)/2
        d.box(x-width/2, top, width, h, "white", r=0)
        d.text(x, top+17, edge["condition"], width, 14, accent, 700, True)
        d.add("</g>")

    def gap(keys, width):
        return 38 + max(height(e["condition"], width, 14)
                        for k in keys for e in lookup[k]["routes"])

    def repeat(src, x, y, width):
        for e in lookup[src]["routes"]:
            if e["target"] == end:
                continue
            letter = "A" if e["target"] == a else "B"
            target = ("Back to " + letter if d.language == "en" else letter + "로 돌아감")
            h = height(e["condition"], width-140, 14) + 16
            d.bind(e)
            d.box(x, y, width, h, "white", line)
            d.text(x+12, y+25, e["condition"], width-140, 14, muted, 600)
            d.text(x+width-62, y+25, target, 110, 14, dark, 700, True)
            d.add("</g>")
            y += h + 6
        return y

    y = node(lookup[root], 80, d.y, 632, True)
    top = y + gap([root], 310)
    bottoms = {}
    for key, x, label in [(a, 24, "A"), (b, 408, "B")]:
        link(root, key, x+180, y, top, 310)
        row = lookup[key]
        action = (row['actor'] + ' · ' if actors else '') + row['label']
        bottoms[key] = node(dict(row, label=label+'  /  '+action), x, top, 360)
    top = max(bottoms.values()) + gap([a, b], 154)
    if bypass:
        link(a, bypass, 116, bottoms[a], top, 154)
    link(a, common, 356 if bypass else 204, bottoms[a], top, 154)
    link(b, common, 588, bottoms[b], top, 154)
    blocks = [(bypass, 24, 292), (common, 332, 436)] if bypass else [(common, 24, 744)]
    bottoms = {}
    for key, x, width in blocks:
        y = node(lookup[key], x, top, width, actors)
        bottoms[key] = repeat(key, x, y+6, width)
    top = max(bottoms.values()) + gap(bottoms, 244)
    for key, x, width in blocks:
        link(key, end, x+width/2, bottoms[key], top, 244)
    d.y = node(lookup[end], 80, top, 632, actors) + 16
    d.add("</g>")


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
