"""Detect reader-facing text diagrams, including those flattened to quotations."""
from html import unescape
from html.parser import HTMLParser
import re


# Keep ordinary operators (C++ ptr->field, comparisons, CLI options) intact.
_ARROW = re.compile(r"(?:-{2,}|={2,})>|<(?:-{2,}|={2,})|(?<=\s)(?:->|<-|=>)(?=\s)|[→←⇒⇐]|[─━]+[▶►>]")
_VERTICAL = re.compile(r"(?m)^\s*[|│]\s*\n\s*[vV↓▼]\s*$")
_BOX = re.compile(r"(?:\+[-=]{2,}\+|[┌┐└┘├┤┬┴┼╭╮╯╰][─━]{2,}|[─━]{2,}[┐┘┤╮╯])")
_GRAPH = re.compile(r"^\s*(?:flowchart|graph)\s+(?:TB|TD|BT|LR|RL)\s*$|^\s*(?:sequenceDiagram|stateDiagram-v2)\s*$")


def _check(lines, name, *, quoted=False, block=False):
    arrows = 0
    if _VERTICAL.search("\n".join(lines)):
        raise ValueError(f"Unrendered text diagram in {name}: vertical arrow")
    for value in lines:
        line = value.strip()
        if not line:
            continue
        # Table cells, links and separate before/after values aren't one path.
        parts = re.split(r" · |</li>|\]\(|(?<!\\)\|", line)
        matches = max((_ARROW.findall(part) for part in parts), key=len)
        # A symlink listing and a trailing return type can each use a short
        # arrow. Don't combine independent records into a multi-line diagram.
        record = re.search(r"\s->\s+(?:\.{0,2}/|\S+/)|\)\s*->\s*[\w:<>]+[;{]", line)
        if not block:
            arrows = 0
        if not (record and len(matches) == 1):
            arrows += len(matches)
        if (_BOX.search(line) or _GRAPH.match(line) or line in ("↓", "▼")
                or any(len(m) >= 3 or m.startswith(("─", "━")) for m in _ARROW.findall(line))
                or arrows >= 2 or (quoted and arrows and any(len(m) > 1 for m in matches))
                or (quoted and line.count(" != ") >= 2)):
            raise ValueError(f"Unrendered text diagram in {name}: {line[:100]}")


def check_markdown(text, name):
    """Check before layout. Only a real Mermaid fence may contain raw graphs."""
    fence = None
    text = re.sub(r"<!--.*?-->", lambda m: "\n"*m[0].count("\n"), text, flags=re.S)
    block = []
    vertical = False
    for number, raw in enumerate(text.splitlines(), 1):
        line = unescape(raw.strip()).replace(r"\>", ">").replace(r"\<", "<")
        if fence:
            if line.rstrip(fence[0]) == "" and len(line) >= len(fence):
                if language in ("", "text", "plain", "plaintext"):
                    _check(block, f"{name}:{number}", block=True)
                block = []
                fence = None
            else:
                block.append(line)
            continue
        opening = re.match(r"^(\x60{3,}|~{3,})(.*)$", line)
        if opening:
            fence, language = opening[1], opening[2].strip().lower()
            vertical = False
            continue
        value = line.lstrip("> ")
        if vertical and value in ("v", "V", "↓", "▼"):
            raise ValueError(f"Unrendered text diagram in {name}:{number}: vertical arrow")
        vertical = value in ("|", "│")
        _check([value], f"{name}:{number}", quoted=line.startswith(">"))
    if fence and language == "mermaid":
        raise ValueError(f"Unclosed Mermaid diagram in {name}")
    if fence and language in ("", "text", "plain", "plaintext"):
        _check(block, name, block=True)


class _ReaderText(HTMLParser):
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.ignored = self.quote = self.pre = 0
        self.rendered = self.source = False
        self.program = False
        self.parts = []

    def flush(self):
        if not self.program:
            _check("".join(self.parts).splitlines(), self.name,
                   quoted=self.quote and not self.pre, block=bool(self.pre))
        self.parts.clear()

    def handle_starttag(self, tag, attrs):
        if tag == "pre":
            self.rendered = False
        if tag == "svg" and self.pre and dict(attrs).get("data-view"):
            self.rendered = True
        if tag == "code" and self.pre and self.rendered and "hidden" in dict(attrs):
            self.source = True
        if tag == "code" and self.pre:
            self.program = any(c.startswith("language-") and c not in
                               ("language-text", "language-plain", "language-plaintext", "language-mermaid")
                               for c in dict(attrs).get("class", "").split())
        if tag in ("script", "style", "svg", "template"):
            self.ignored += 1
        elif not self.ignored:
            if tag in ("pre", "blockquote", "p", "br", "li", "td", "div", "a"):
                self.flush()
            self.quote += tag == "blockquote"
            self.pre += tag == "pre"

    def handle_endtag(self, tag):
        if tag == "code" and self.pre:
            self.flush()
            self.program = False
            self.source = False
        if tag in ("script", "style", "svg", "template"):
            self.ignored -= 1
        elif not self.ignored:
            if tag in ("pre", "blockquote", "p", "li", "td", "div", "a"):
                self.flush()
            self.quote -= tag == "blockquote"
            self.pre -= tag == "pre"

    def handle_data(self, data):
        if not self.ignored and not self.source:
            self.parts.append(data)


def check_html(text, name):
    parser = _ReaderText(name)
    parser.feed(text)
    parser.close()
    parser.flush()
