"""Visible reading content shared by publication checks and reader samples."""
import re

import html5lib


def visible(node):
    """Reject explicit hiding in generated markup. Check the stylesheet in a browser."""
    return (node.get("hidden") is None and node.get("aria-hidden", "").lower() != "true"
            and not re.search(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b",
                              node.get("style", ""), re.I))


def prose(node):
    yield node.text or ""
    for child in node:
        if child.tag in {"code", "span", "strong", "em"} and visible(child):
            yield from prose(child)
        else:
            yield " "
        yield child.tail or ""


def article(path):
    tree = html5lib.parse(path.read_bytes(), override_encoding="utf-8", namespaceHTMLElements=False)
    articles = tree.findall(".//article")
    if len(articles) != 1:
        raise ValueError(f"Expected one article in {path.name}")
    parents = {child: parent for parent in tree.iter() for child in parent}
    ancestor = articles[0]
    while ancestor is not None:
        if not visible(ancestor):
            raise ValueError(f"Hidden article in {path.name}")
        ancestor = parents.get(ancestor)
    return tree, articles[0]
