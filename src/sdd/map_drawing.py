"""Render a small orthogonal component grid or an ordered message trace."""
from .figure_style import _measure, _wrap, INK, MUTED, SOFT, LINE, ACCENT

COLORS = dict(control=ACCENT, optional=MUTED, event="#5145a5", data="#006a62",
              buffer="#80540d", metadata="#305e86")


def arrow(d, x, y, end, kind, vertical=False):
    color = COLORS[kind]
    d.line(f"M{x} {y}" + (f"V{end}" if vertical else f"H{end}"),
           color, kind in ("optional", "event"))
    if vertical:
        d.line(f"M{x-5} {end-9}l5 9 5 -9", color)
        if kind == "metadata":
            d.line(f"M{x-5} {y+12}h10", color)
        if kind == "data":
            d.line(f"M{x+4} {y}V{end-10}", color)
    else:
        d.line(f"M{end-9} {y-5}l9 5 -9 5", color)
        if kind == "metadata":
            d.line(f"M{x+12} {y-5}v10", color)
        if kind == "data":
            d.line(f"M{x} {y+4}H{end-10}", color)


def single(d, x, y, label, width, size, color=INK, weight=600):
    if len(_wrap(label, width, size)) != 1:
        raise ValueError(f"Shorten map label: {label}")
    d.text(x, y, label, width, size, color, weight, True)


def draw(d, view):
    links = view["links"]
    kinds = list(dict.fromkeys(kind for _, _, kind in links))
    if not kinds or set(kinds) - COLORS.keys():
        raise ValueError("Unknown map relation")
    columns = len(kinds)
    widest = max(_measure(view["legend"][k], 14) for k in kinds)
    while columns > 1 and widest > 744 // columns - 44:
        columns -= 1
    width = 744 // columns
    for i, kind in enumerate(kinds):
        if i and i % columns == 0:
            d.y += 30
        x = 24 + (i % columns) * width
        arrow(d, x, d.y+12, x+35, kind)
        single(d, x+width//2+20, d.y+17, view["legend"][kind], width-44, 14, COLORS[kind])
    d.y += 42
    if "layers" in view:
        draw_layers(d, view)
    elif "groups" in view:
        draw_groups(d, view)
    elif d.kind == "structure":
        grid = view["positions"]
        if (set(grid) != set(view["roles"]) or len(set(map(tuple, grid.values()))) != len(grid)
                or any(c not in (0, 1) or r not in range(7) for c, r in grid.values())):
            raise ValueError("Invalid component positions")
        xy = {key: (x*498+24, d.y+y*126) for key, (x, y) in grid.items()}
        for key, (x, y) in xy.items():
            d.bind(dict(refs=key))
            d.box(x, y, 246, 76, SOFT, LINE)
            single(d, x+123, y+29, d.labels[key], 226, 17, INK, 700)
            single(d, x+123, y+56, view["roles"][key], 236, 14, MUTED)
            d.add("</g>")
        for a, b, kind in links:
            key = a + ">" + b
            d.bind(dict(refs=key))
            x, y = xy[a]
            if xy[b] == (x+498, y):
                arrow(d, x+246, y+42, x+496, kind)
                single(d, x+372, y+29, d.labels[key], 238, 15, COLORS[kind])
            elif xy[b] == (x, y+126):
                arrow(d, x+20, y+76, y+124, kind, True)
                single(d, x+135, y+106, d.labels[key], 220, 15, COLORS[kind])
            else:
                raise ValueError(f"Expected adjacent map components: {key}")
            d.add("</g>")
        d.y = max(y for x, y in xy.values()) + 90
    else:
        seen = set()
        for row, (a, b, kind), number in trace_rows(links, view.get("branches", [])):
            key = a + ">" + b
            refs = [key] + [k for k in (a, b) if k not in seen]
            seen.update((a, b))
            d.bind(dict(refs=" ".join(refs)))
            fill = SOFT if row % 2 else "white"
            d.box(24, d.y, 744, 52, fill if number else "#fff4e5", LINE, 5)
            if not number:
                d.line(f"M34 {d.y-8}v34h20l-5 -5m5 5l-5 5", MUTED)
            else:
                single(d, 48, d.y+32, str(number), 32, 15, COLORS[kind], 700)
            single(d, 155, d.y+32, d.labels[a], 180, 16)
            single(d, 673, d.y+32, d.labels[b], 184, 16)
            single(d, 414, d.y+21, d.labels[key], 326, 15, COLORS[kind])
            arrow(d, 258, d.y+36, 569, kind)
            d.add("</g>")
            d.y += 58


def draw_layers(d, view):
    """Draw each component once. Each link needs a clear vertical corridor."""
    layers = view["layers"]
    boxes = layers["boxes"]
    bands = layers["bands"]
    if not boxes or set(boxes) != set(view["roles"]) or layers["focus"] not in boxes:
        raise ValueError("Invalid layer coverage")
    occupied = []

    def reserve(left, top, right, bottom):
        for x, y, end, base in occupied:
            if left < end and x < right and top < base and y < bottom:
                raise ValueError(f"Overlapping layer components or routes at {left}, {top} and {x}, {y}")
        occupied.append((left, top, right, bottom))

    for row, left, right in boxes.values():
        if (any(type(v) is not int for v in (row, left, right))
                or not 0 <= row < 7 or not 24 <= left < right <= 768 or right-left < 90):
            raise ValueError("Invalid layer coordinates")
    rows = {r for r, _, _ in boxes.values()}
    starts = [r for r, _ in bands]
    if (not starts or any(type(r) is not int or r not in rows for r in starts)
            or starts != sorted(set(starts)) or rows != set(range(max(rows)+1))):
        raise ValueError("Invalid layer bands")
    top = d.y + (36 if 0 in starts else 8)
    # Only rows with wrapped names need room for a second baseline.
    heights = [44] * len(rows)
    labels = {}
    for ref, (row, left, right) in boxes.items():
        size = 20 if ref == layers["focus"] else 16
        lines = _wrap(d.labels[ref], right-left-8, size)
        if len(lines) > 2:
            raise ValueError("Shorten layer component")
        if len(lines) == 2:
            heights[row] = 56
        labels[ref] = size, lines
    # Allocate each channel for its longest adjacent label and two arrow stubs.
    # A band heading can sit beside a connector, but never behind its label.
    headings = {row: 30 + int(_measure(title, 15)) for row, title in bands}
    gaps = [50] * max(rows)
    routes = []
    for (a, b, kind), lane in zip(view["links"], layers["lanes"], strict=True):
        r, x, end = boxes[a]
        s, u, stop = boxes[b]
        left, right = max(x, u), min(end, stop)
        if lane is not None:
            lo, hi = lane
            if type(lo) is not int or type(hi) is not int or lo < left or hi > right:
                raise ValueError("Invalid layer lane")
            left, right = lo, hi
        if s <= r or right-left < 80 or kind not in ("control", "optional"):
            raise ValueError("Invalid downward layer route")
        key = a+">"+b
        lines = _wrap(d.labels[key], right-left-10, 14)
        half = max(_measure(line, 14) for line in lines) / 2 + 2
        if s == r+1:
            # Use the actual centered text span, not the full lane, when
            # deciding whether a new band needs its own heading space.
            if (left+right)//2 - half < headings.get(s, 0) + 4:
                gaps[r] = 102
            else:
                gaps[r] = max(gaps[r], min(102, 22*len(lines)+28))
        routes.append((r, s, left, right, kind, key, lines, half))
    tops = [top]
    for height, gap in zip(heights, gaps):
        tops.append(tops[-1]+height+gap)
    bottom = tops[-1]+heights[-1]+12
    boundaries = [d.y if row == 0 else tops[row-1]+heights[row-1]+8 for row in starts] + [bottom]
    for i, ((row, title), y, end) in enumerate(zip(bands, boundaries, boundaries[1:])):
        d.box(14, y, 764, end-y, ("#f1f5f9", "#fff3e9")[i % 2], LINE, 6)
        width = headings[row]-24
        reserve(24, y+3, 24+width, y+27)
        d.text(26, y+21, title, width, 15, MUTED, 700)
    for frame in layers["frames"]:
        members = [boxes[k] for k in frame]
        first, last = min(r for r, _, _ in members), max(r for r, _, _ in members)
        left, right = min(x for _, x, _ in members), max(x for _, _, x in members)
        if (any(first < r <= last for r in starts)
                or any(first <= r <= last and x < right and end > left
                       for k, (r, x, end) in boxes.items() if k not in frame)):
            raise ValueError("Invalid layer frame")
        d.box(left-3, tops[first]-5, right-left+6, tops[last]-tops[first]+heights[last]+10,
              "#e1edf9", "#567596")
    for ref, (row, left, right) in boxes.items():
        y = tops[row]
        height = heights[row]
        reserve(left, y, right, y+height)
        active = ref == layers["focus"]
        d.bind(dict(refs=ref))
        if ref in layers["related"]:
            d.box(left, y, right-left, height, "#e2f6f0", "#006a62", 25)
        else:
            d.box(left, y, right-left, height, ACCENT if active else "white", LINE)
        size, lines = labels[ref]
        for i, line in enumerate(lines):
            single(d, (left+right)//2, y+height//2+6+26*i-13*(len(lines)-1), line,
                   right-left-8, size, "white" if active else INK, 700)
        d.add("</g>")
    for r, s, left, right, kind, key, lines, half in routes:
        center = (left+right)//2
        y, target = tops[r]+heights[r], tops[s]
        reserve(center-3, y, center+3, target)
        mid = (y+target)//2
        pad = len(lines)*11+2
        if mid-pad < y+12:
            raise ValueError("Shorten layer relation")
        # Reserve the label against everything except its own connector.
        wire = occupied.pop()
        reserve(center-half, mid-pad, center+half, mid+pad)
        occupied.append(wire)
        d.bind(dict(refs=key))
        d.line(f"M{center} {y}V{mid-pad}", COLORS[kind], kind == "optional")
        arrow(d, center, mid+pad, target-2, kind, True)
        for i, line in enumerate(lines):
            single(d, center, mid-pad+18+i*22, line, right-left-10, 14, COLORS[kind])
        d.add("</g>")
    d.y = bottom+14


def trace_rows(links, branches):
    """Show each terminal alternative beside the step that can fail."""
    main = [i for i in range(len(links)) if i not in branches]
    after = {}
    for i in branches:
        if i not in range(len(links)):
            raise ValueError("Unknown branch")
        source, target, _ = links[i]
        parents = [j for j in main if links[j][1] == source]
        if len(parents) != 1 or any(target in links[j][:2] for j in main):
            raise ValueError("Expected a terminal branch with one parent step")
        after.setdefault(parents[0], []).append(i)
    for number, i in enumerate(main, 1):
        yield number, links[i], number
        for j in after.get(i, []):
            yield number, links[j], None


def draw_groups(d, view):
    """Group non-sequential relationships by boundary or responsibility."""
    links = view["links"]
    offset, seen = 0, set()
    for group in view["groups"]:
        count = group["count"]
        if type(count) is not int or count < 1 or offset + count > len(links):
            raise ValueError("Invalid relationship group size")
        d.box(24, d.y, 744, 38, SOFT, LINE, 5)
        single(d, 396, d.y+25, group["title"], 720, 17, INK, 700)
        d.y += 42
        for a, b, kind in links[offset:offset+count]:
            key = a + ">" + b
            refs = [key, *(k for k in dict.fromkeys((a, b)) if k not in seen)]
            seen.update((a, b))
            d.bind(dict(refs=" ".join(refs)))
            lines = _wrap(d.labels[key], 288, 15)
            if len(lines) > 2:
                raise ValueError(f"Shorten grouped relation: {d.labels[key]}")
            extra = 21 * (len(lines) - 1)
            single(d, 136, d.y+27+extra//2, d.labels[a], 218, 16)
            single(d, 656, d.y+27+extra//2, d.labels[b], 218, 16)
            for i, label in enumerate(lines):
                single(d, 396, d.y+16+i*21, label, 288, 15, COLORS[kind])
            arrow(d, 251, d.y+29+extra, 541, kind)
            d.add("</g>")
            d.y += 45 + extra
        offset += count
    if offset != len(links):
        raise ValueError("Incomplete relationship groups")
