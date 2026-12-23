"""Static drawings for the author's adjacent, non-crossing process steps."""
import html
import re
import unicodedata

from .mermaid_text import _ENTITIES

BRAND, HIGHLIGHT = "#ff3e00", "#fff4ef"

_LITERAL = {entity: char for char, entity in _ENTITIES.items()}
_NODE = re.compile(r'  (v[1-9]\d*)\["([^"]+)"\]')
_EDGE = re.compile(r'  (v[1-9]\d*) -->(?:\|"([^"]+)"\|)? (v[1-9]\d*)')


def _lines(label):
    return [re.sub(r"#\d+;", lambda m: _LITERAL.get(m[0], m[0]), part).strip()
            for part in label.split("<br/>")]


def _width(lines):
    return max(sum(17 if unicodedata.east_asian_width(c) in "FW" else 11 for c in s)
               for s in lines) + 38


def _text(x, y, lines, color, weight):
    start = y - (len(lines)-1)*11 + 5
    return ''.join(f'<text x="{x}" y="{start+i*22}" fill="{color}" font-weight="{weight}">'
                   f'{html.escape(s)}</text>' for i, s in enumerate(lines))


def _layers(nodes, edges):
    """Decline jumps, cycles and crossings. Never duplicate a node to force a fit."""
    pending = [n for n in nodes if not any(b == n for _, b, _ in edges)]
    seen = set()
    layers = []
    while pending:
        if seen.intersection(pending):
            return []
        seen.update(pending)
        links = [(a, b, label) for n in pending for a, b, label in edges if a == n]
        targets = list(dict.fromkeys(b for _, b, _ in links))
        order = [targets.index(b) for _, b, _ in links]
        if order != sorted(order) or len(links) > 3:
            return []
        layers.append((pending, links))
        pending = targets
    return layers if seen == set(nodes) else []


def _centres(keys, width, pitch):
    return {key: (width + (2*i+1-len(keys))*pitch)//2 for i, key in enumerate(keys)}


def _svg(width, height, parts):
    return (f'<svg class="sdd-process" xmlns="http://www.w3.org/2000/svg" role="img" '
            f'viewBox="0 0 {width} {height}" width="{width}" text-anchor="middle" '
            'font-family="Inter, Noto Sans KR, Malgun Gothic, sans-serif" font-size="16">'
            + ''.join(parts) + '</svg>')


def _strip(nodes, layers):
    """Short sequences read across the page if they fit at normal text size."""
    parts = []
    x = 12
    h = max(len(label) for label in nodes.values())*22 + 32
    y = max(len(e[2]) for _, links in layers for e in links)*22 + 22 + h//2
    for row, links in layers:
        label = nodes[row[0]]
        w = _width(label)
        fill = "white" if links else "#08745a"
        parts.append(f'<g class="node"><rect x="{x}" y="{y-h//2}" width="{w}" height="{h}" '
                     f'rx="7" fill="{fill}" stroke="#b7cec4"/>'
                     + _text(x+w//2, y, label, "#17201e" if links else "white", 600) + '</g>')
        x += w
        if links:
            note = links[0][2]
            gap = max(64, _width(note))
            parts.append(f'<path d="M{x} {y}h{gap-2}m-7 -5l7 5 -7 5" fill="none" '
                         'stroke="#08745a" stroke-width="2"/>'
                         + _text(x+gap//2, y-11*len(note)-8, note, "#08664f", 500))
            x += gap
    return _svg(x+12, y+h//2+16, parts) if x+12 <= 792 else ""


def process_svg(source):
    lines = source.splitlines()
    if not lines or lines[0] != "flowchart TB":
        return ""
    nodes, edges = {}, []
    for line in lines[1:]:
        if m := _NODE.fullmatch(line):
            if m[1] in nodes:
                return ""
            nodes[m[1]] = _lines(m[2])
        elif m := _EDGE.fullmatch(line):
            if m[1] not in nodes or m[3] not in nodes:
                return ""
            edges.append((m[1], m[3], _lines(m[2] or "")))
        else:
            return ""
    layers = _layers(nodes, edges)
    if not edges or not layers or len(layers[0][0]) > 3:
        return ""
    if all(len(row) == 1 and len(links) <= 1 for row, links in layers):
        if strip := _strip(nodes, layers):
            return strip
    pitch = max(224, *map(_width, nodes.values()), *(_width(e[2]) for e in edges)) + 24
    width = pitch * max(max(len(row), len(links)) for row, links in layers)
    centres = {n: x for row, _ in layers for n, x in _centres(row, width, pitch).items()}
    parts = []
    y = 16
    for row, links in layers:
        h = 30 + 22*max(len(nodes[n]) for n in row)
        for n in row:
            x = centres[n]
            terminal = not any(a == n for a, _, _ in links)
            fill = "#08745a" if terminal else "#ffffff"
            parts.append(f'<g class="node"><rect x="{x-pitch//2+12}" y="{y}" width="{pitch-24}" '
                         f'height="{h}" rx="8" fill="{fill}" stroke="#b7cec4"/>'
                         + _text(x, y+h//2, nodes[n], "white" if terminal else "#17201e", 600) + '</g>')
        y += h
        if not links:
            continue
        gap = 52 + 22*max(len(label) for _, _, label in links)
        slots = _centres(range(len(links)), width, pitch)
        for i, (a, b, label) in enumerate(links):
            x, start, end = slots[i], centres[a], centres[b]
            bottom = y + gap
            parts.append(f'<path d="M{start} {y} L{x} {y+22} V{bottom-22} L{end} {bottom-12} '
                         f'v10 m-5 -6 l5 6 5 -6" fill="none" stroke="#08745a" stroke-width="2"/>')
            if any(label):
                parts.append(f'<rect x="{x-pitch//2+8}" y="{y+22}" width="{pitch-16}" '
                             f'height="{gap-44}" fill="#f3f7f5" rx="6"/>'
                             + _text(x, y+gap//2, label, "#08664f", 500))
        y += gap
    return _svg(width, y+16, parts)
