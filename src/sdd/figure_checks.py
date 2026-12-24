"""Detect reader-facing text diagrams, including those flattened to quotations."""
from html import unescape
from html.parser import HTMLParser
import re


# Keep ordinary operators (C++ ptr->field, comparisons, CLI options) intact.
_ARROW = re.compile(r"(?:-{2,}|={2,})>|<(?:-{2,}|={2,})|(?<=\s)(?:->|<-|=>)(?=\s)")
_BOX = re.compile(r"(?:\+[-=]{2,}\+|[┌┐└┘├┤┬┴┼╭╮╯╰][─━]{2,}|[─━]{2,}[┐┘┤╮╯])")
_GRAPH = re.compile(r"^\s*(?:flowchart|graph)\s+(?:TB|TD|BT|LR|RL)\s*$|^\s*(?:sequenceDiagram|stateDiagram-v2)\s*$")


def _check(lines, name, *, prose, quoted=False):
    arrows = 0
    for value in lines:
        line = value.strip()
        if not line:
            continue
        matches = _ARROW.findall(line)
        arrows += len(matches)
        if (_BOX.search(line) or _GRAPH.match(line)
                or any(len(m) >= 3 for m in matches)
                or (prose and (arrows >= 2 or (quoted and matches)))
                or (quoted and line.count(" != ") >= 2)):
            raise ValueError(f"Unrendered text diagram in {name}: {line[:100]}")


def check_markdown(text, name):
    """Check before layout. Only a real Mermaid fence may contain raw graphs."""
    fence = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = unescape(raw.strip()).replace(r"\>", ">").replace(r"\<", "<")
        if fence:
            if line.rstrip(fence[0]) == "" and len(line) >= len(fence):
                fence = None
            elif language != "mermaid":
                _check([line], f"{name}:{number}", prose=language in ("", "text", "plain"))
            continue
        opening = re.match(r"^(\x60{3,}|~{3,})(.*)$", line)
        if opening:
            fence, language = opening[1], opening[2].strip().lower()
            continue
        _check([line.lstrip("> ")], f"{name}:{number}", prose=True, quoted=line.startswith(">"))
    if fence and language == "mermaid":
        raise ValueError(f"Unclosed Mermaid diagram in {name}")


class _ReaderText(HTMLParser):
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.ignored = self.quote = self.pre = 0
        self.rendered = self.source = False
        self.parts = []

    def flush(self):
        _check("".join(self.parts).splitlines(), self.name, prose=not self.pre, quoted=self.quote)
        self.parts.clear()

    def handle_starttag(self, tag, attrs):
        if tag == "pre":
            self.rendered = False
        if tag == "svg" and self.pre and dict(attrs).get("data-view"):
            self.rendered = True
        if tag == "code" and self.pre and self.rendered and "hidden" in dict(attrs):
            self.source = True
        if tag in ("script", "style", "svg", "template"):
            self.ignored += 1
        elif not self.ignored:
            if tag in ("pre", "blockquote", "p", "br", "li", "td", "div"):
                self.flush()
            self.quote += tag == "blockquote"
            self.pre += tag == "pre"

    def handle_endtag(self, tag):
        if tag == "code":
            self.source = False
        if tag in ("script", "style", "svg", "template"):
            self.ignored -= 1
        elif not self.ignored:
            if tag in ("pre", "blockquote", "p", "li", "td", "div"):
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
