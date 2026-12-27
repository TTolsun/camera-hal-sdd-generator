"""Render reviewed views of a flow graph, without accepting SVG from the author."""
from collections import Counter
from hashlib import sha256
from html import escape

from .process_svg import _lines, _NODE, _EDGE, _svg

from .figure_style import INK, ACCENT, MUTED, SOFT, LINE, DARK, _measure, _wrap


def _references(source):
    labels = {}
    lines = source.splitlines()
    if not lines or lines[0] != "flowchart TB":
        raise ValueError("Expected a reviewed flowchart TB")
    for line in lines[1:]:
        if m := _NODE.fullmatch(line):
            key, value = m[1], m[2]
        elif (m := _EDGE.fullmatch(line)) and m[1] in labels and m[3] in labels:
            key, value = m[1] + ">" + m[3], m[2] or ""
        else:
            raise ValueError(f"Unsupported figure statement: {line}")
        if key in labels:
            raise ValueError(f"Duplicate figure reference: {key}")
        labels[key] = "".join(_lines(value)) or key
    return labels


def routed_rows(labels, captions):
    """Keep graph topology independent of prose, order and pixel positions."""
    nodes = [k for k in labels if ">" not in k]
    if set(captions) != set(nodes):
        raise ValueError("Expected one caption for each graph node")
    rows = []
    for key in nodes:
        routes = []
        for edge, condition in labels.items():
            source, sep, target = edge.partition(">")
            if sep and source == key:
                if target not in captions:
                    raise ValueError("Unknown route destination")
                routes.append(dict(refs=edge, target=target, condition=condition if condition != edge else ""))
        caption = captions[key]
        rows.append(dict(refs=key, label=caption["label"], detail=caption.get("detail", ""), routes=routes))
    return rows


class _Drawing:
    language = "ko"

    def __init__(self, source, view):
        self.language = view.get("language", "ko")
        self.labels = _references(source.replace(" <br/>", " ") if view.get("routing") == "source" else source)
        self.used = Counter()
        self.parts = []
        self.add = self.parts.append
        self.kind = view["kind"]
        lines = _wrap(view["title"], 742, 21)
        if len(lines) > 2:
            raise ValueError("Shorten the figure heading")
        bottom = self.text(24, 37, view["title"], 742, 21, INK, 700)-5
        self.line(f"M24 {bottom}H768", LINE)
        self.y = bottom+18
        if "summary" in view:
            lines = _wrap(view["summary"], 706, 17)
            self.box(24, self.y, 744, 28*len(lines)+18, SOFT)
            self.y = self.text(42, self.y+28, view["summary"], 706, 17, DARK, 600) + 6

    def text(self, x, y, value, width, size=16, color=INK, weight=500, center=False):
        align = "middle" if center else "start"
        for line in _wrap(value, width, size):
            self.add(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
                     f'fill="{color}" font-weight="{weight}">{escape(line)}</text>')
            y += size+11
        return y

    def line(self, path, color=ACCENT, dashed=False):
        dash = ' stroke-dasharray="5 5"' if dashed else ""
        self.add(f'<path d="{path}" stroke="{color}" fill="none" stroke-width="2" '
                 f'stroke-linejoin="round" stroke-linecap="round"{dash}/>')

    def box(self, x, y, w, h, fill, stroke="none", r=9):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" '
                 f'fill="{fill}" stroke="{stroke}"/>')

    def bind(self, item):
        refs = item["refs"].split()
        if not refs or any(k not in self.labels for k in refs):
            raise ValueError(f"Unknown figure references: {refs}")
        self.used.update(refs)
        title = escape(" · ".join(self.labels[k] for k in refs))
        self.add(f'<g class="node" data-refs="{escape(" ".join(refs))}"><title>{title}</title>')

    def band(self, label):
        if len(_wrap(label, 716, 16)) != 1:
            raise ValueError("Shorten the phase label")
        self.box(24, self.y, 744, 37, SOFT)
        self.text(39, self.y+24, label, 716, 16, DARK, 700)
        self.y += 48

    def card(self, item, x, y, w, h):
        self.bind(item)
        strong = item.get("tone") == "accent"
        soft = item.get("tone") == "soft"
        fill = ACCENT if strong else SOFT if soft else "white"
        self.box(x, y, w, h, fill, LINE, 20 if self.kind == "state" else 9)
        end = self.text(x+16, y+27, item["label"], w-32, 17,
                        "white" if strong else DARK if soft else INK, 700)
        if item.get("detail"):
            self.text(x+16, end, item["detail"], w-32, 16, "white" if strong else MUTED)
        self.add("</g>")

    def cards(self, items, left=24, right=768):
        if not 1 <= len(items) <= 3:
            raise ValueError("Use one to three parallel outcomes")
        w = (right-left+16)//len(items)-16
        h = 20 + max(28*len(_wrap(t["label"], w-32, 17)) +
                     (27*len(_wrap(t["detail"], w-32, 16)) if t.get("detail") else 0)
                     for t in items)
        for i, item in enumerate(items):
            self.card(item, left+i*(w+16), self.y, w, h)
        self.y += h+12

    def sequence(self, view):
        left, right = view["lanes"]
        for x, label in [(140, left), (652, right)]:
            self.box(x-116, self.y, 232, 42, DARK)
            self.text(x, self.y+27, label, 216, 17, "white", 700, True)
        self.y += 52
        for row in view["rows"]:
            if "band" in row:
                self.band(row["band"])
                continue
            self.bind(row)
            reverse = row["from"] == "right"
            if row["from"] not in ("left", "right"):
                raise ValueError("Expected left or right sender")
            x, d = (652, -1) if reverse else (140, 1)
            y = self.text(396, self.y+19, row["label"], 476, 17, INK, 700, True)-10
            if row.get("detail"):
                y = self.text(396, y+10, row["detail"], 476, 16, MUTED, 500, True)-10
            for rail in (140, 652):
                self.line(f"M{rail} {self.y-10}V{y+15}", LINE, True)
            self.box(x-5, y-5, 10, 10, ACCENT, r=5)
            if row.get("local"):
                self.line(f"M{x} {y-18}h{-d*34}v18h{d*34}m{-d*7} -5l{d*7} 5 {-d*7} 5")
            else:
                self.line(f"M{x} {y}h{d*512}m{-d*8} -6l{d*8} 6 {-d*8} 6", ACCENT, reverse)
            self.add("</g>")
            self.y = y+25

    def transitions(self, view):
        if view.get("routing") == "source":
            return self.routed(view["rows"])
        previous = []
        loops = []
        for row in view["rows"]:
            if "band" in row:
                self.band(row["band"])
                previous = []
                continue
            items = row["items"]
            margin = 60 if self.kind == "branch" else 24
            width = 792-2*margin
            xs = [margin+(2*i+1)*width//(2*len(items)) for i in range(len(items))]
            if previous:
                y = self.y-12
                for x in previous:
                    self.line(f"M{x} {y}v14", MUTED)
                self.line(f"M{min(xs+previous)} {y+14}H{max(xs+previous)}", MUTED)
                for x in xs:
                    self.line(f"M{x} {y+14}v14m-5 -6l5 6 5 -6", MUTED)
                self.y += 17
            if row.get("loop") == "start":
                if self.kind != "branch" or len(loops) >= 2:
                    raise ValueError("Invalid loop start")
                loops.append(self.y+20)
            self.cards(items, margin, 792-margin)
            if row.get("loop") == "end":
                if not loops or self.kind != "branch":
                    raise ValueError("Unmatched loop")
                start = loops.pop()
                rail = 747 if loops else 762
                self.line(f"M732 {self.y-32}H{rail}V{start}H732m7 -5l-7 5 7 5")
            previous = [x for x, item in zip(xs, items) if not item.get("terminal")]
        if loops:
            raise ValueError("Unclosed loop")

    def routed(self, rows):
        captions = {r["refs"]: r for r in rows}
        if rows != routed_rows(self.labels, captions):
            raise ValueError("Figure route differs from source")
        numbers = {key: f"{i:02}" for i, key in enumerate(captions, 1)}
        branch = self.kind == "branch"
        longest = max((_measure(word, size) for row in rows if row["routes"]
                       for key, size in (("label", 17), ("detail", 16))
                       for word in row[key].split()), default=0)
        split = min(380, max(272, int(longest)+1))
        right = 587-split
        for row in rows:
            y = self.y
            key = row["refs"]
            routes = row["routes"]
            # Numbers identify nodes, never an implicit execution order.
            width = split if routes else 684
            title = numbers[key] + "  " + row["label"]
            left = 28*len(_wrap(title, width, 17))
            if row["detail"]:
                left += 27*len(_wrap(row["detail"], width, 16))
            heights = [max(46, 14 + 27*len(_wrap(r["condition"], right, 16)))
                       if r["condition"] else 46 for r in routes]
            height = max(left+24, sum(heights))
            self.bind(row)
            self.box(24, y, split+32 if routes else 744, height, SOFT if routes else DARK,
                     LINE, 8 if branch else 20)
            end = self.text(40, y+28, title, width, 17, DARK if routes else "white", 700)
            if row["detail"]:
                self.text(40, end, row["detail"], width, 16, MUTED if routes else "white")
            self.add("</g>")
            top = y
            for route, h in zip(routes, heights):
                self.bind(route)
                mid = top+h//2
                self.box(split+72, top, 696-split, h-3, "white", LINE)
                if route["condition"]:
                    self.text(split+83, top+24, route["condition"], right, 16, INK)
                target = route["target"]
                self.line(f"M676 {mid}h26m-6 -5l6 5 -6 5")
                self.box(710, mid-17, 48, 32, ACCENT, r=7 if branch else 16)
                self.text(734, mid+5, numbers[target], 44, 16, "white", 700, True)
                self.add("</g>")
                top += h
            self.y += height+12

    def timeline(self, view):
        for i, row in enumerate(view["rows"], 1):
            y = self.y
            alternatives = not row["phase"] and len(row["items"]) > 1
            self.cards(row["items"], 70 if alternatives else 182)
            if i < len(view["rows"]):
                self.line(f"M41 {y+23}V{self.y+23}", LINE)
            self.box(25, y+7, 32, 32, ACCENT, r=16)
            self.text(41, y+29, str(i), 30, 16, "white", 700, True)
            if alternatives:
                continue
            if len(_wrap(row["phase"], 108, 16)) != 1:
                raise ValueError("Shorten the time marker")
            self.text(69, y+29, row["phase"], 108, 16, DARK, 700)

    def order(self, view):
        lanes = view["lanes"]
        if len(lanes) != 2 or len(set(lanes)) != 2:
            raise ValueError("Expected two FIFO lanes")
        for x, name in zip((62, 142), lanes):
            if len(_wrap(name, 68, 17)) != 1:
                raise ValueError("Shorten the FIFO lane name")
            self.text(x, self.y+18, name, 68, 17, DARK, 700, True)
        self.y += 32
        for i, row in enumerate(view["rows"], 1):
            y = self.y+24
            self.cards(row["items"], 202)
            if i < len(view["rows"]):
                for x in (62, 142):
                    self.line(f"M{x} {y}V{self.y+24}", LINE)
            x = 62 + 80*lanes.index(row["phase"])
            self.line(f"M{x} {y}H194")
            self.box(x-17, y-17, 34, 34, ACCENT, r=17)
            self.text(x, y+6, str(i), 32, 16, "white", 700, True)

    def swimlane(self, view):
        left, right = view["lanes"]
        for x, name in [(24, left), (424, right)]:
            self.box(x, self.y, 344, 45, DARK)
            self.text(x+172, self.y+29, name, 320, 17, "white", 700, True)
        self.y += 55
        for row in view["rows"]:
            if "band" in row:
                self.band(row["band"])
                continue
            if "scope" in row:
                self.cards(row["scope"])
                continue
            if "left" not in row and "right" not in row:
                raise ValueError("Expected a lane")
            start = self.y
            ends = []
            for lane, x in [("left", 24), ("right", 424)]:
                self.y = start
                if lane in row:
                    self.cards([row[lane]], x, x+344)
                    ends.append(self.y)
            self.y = max(ends)
            if row.get("transfer"):
                if len(ends) != 2:
                    raise ValueError("Missing receiver")
                self.line(f"M369 {start+24}h53m-7 -5l7 5 -7 5")
            if len(ends) == 1:
                x = 424 if "left" in row else 24
                self.box(x, start, 344, self.y-start-12, "#f5f8f7")

    def render(self, view):
        methods = {"sequence": self.sequence, "state": self.transitions, "order": self.order,
                   "branch": self.transitions, "timeline": self.timeline, "swimlane": self.swimlane}
        if self.kind in ("structure", "trace"):
            from .map_drawing import draw as draw_map
            methods[self.kind] = lambda data: draw_map(self, data)
        if self.kind not in methods:
            raise ValueError("Unknown process view")
        if self.kind in ("swimlane", "sequence"):
            if len(view["lanes"]) != 2 or any(len(_wrap(t, 216, 17)) != 1 for t in view["lanes"]):
                raise ValueError("Expected two short lane names")
        if view.get("compact"):
            from .compact_drawing import draw
            draw(self, view, _wrap, (INK, ACCENT, MUTED, SOFT, LINE, DARK))
        else:
            methods[self.kind](view)
        if self.used != Counter(self.labels.keys()):
            raise ValueError("Figure must cover each node and edge exactly once")
        bottom = self.y
        if not view.get("compact"):
            self.y += 6
            self.line(f"M24 {self.y}H768", LINE)
            bottom = self.text(24, self.y+30, view["note"], 742, 16, MUTED, 400)
        height = bottom+6
        background = f'<rect width="792" height="{height}" fill="white"/>'
        return _svg(792, height, [background, *self.parts]).replace(
            '<svg ', f'<svg data-view="{self.kind}" aria-label="{escape(view["title"])}" ', 1)


def render_view(source, view):
    if not isinstance(view, dict) or sha256(source.encode()).hexdigest() != view.get("sha256"):
        raise ValueError("Figure source changed. Review its presentation before publication.")
    try:
        return _Drawing(source, view).render(view)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"Invalid figure view: {error}") from error
