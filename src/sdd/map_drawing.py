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
    if "groups" in view:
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
            d.box(24, d.y, 744, 68, fill if number else "#fff4e5", LINE, 5)
            if not number:
                d.line(f"M34 {d.y-10}v44h20l-5 -5m5 5l-5 5", MUTED)
            else:
                single(d, 48, d.y+40, str(number), 32, 15, COLORS[kind], 700)
            single(d, 155, d.y+40, d.labels[a], 180, 16)
            single(d, 673, d.y+40, d.labels[b], 184, 16)
            single(d, 414, d.y+26, d.labels[key], 326, 15, COLORS[kind])
            arrow(d, 258, d.y+44, 569, kind)
            d.add("</g>")
            d.y += 76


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
            extra = 25 * (len(lines) - 1)
            single(d, 136, d.y+31+extra//2, d.labels[a], 218, 16)
            single(d, 656, d.y+31+extra//2, d.labels[b], 218, 16)
            for i, label in enumerate(lines):
                single(d, 396, d.y+19+i*25, label, 288, 15, COLORS[kind])
            arrow(d, 251, d.y+33+extra, 541, kind)
            d.add("</g>")
            d.y += 54 + extra
        offset += count
    if offset != len(links):
        raise ValueError("Incomplete relationship groups")
