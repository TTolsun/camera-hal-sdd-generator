"""Check approved evidence at its reading location, after rendering and translation."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

import html5lib

from . import reading_paths
from .reading_paths import _prose, _visible
from .site_paths import owned_path


def _words(node):
    return " ".join("".join(_prose(node)).split())


def _children(node, tag):
    return [child for child in node if child.tag == tag and _visible(child)]


def _page(path):
    tree = html5lib.parse(path.read_bytes(), override_encoding="utf-8", namespaceHTMLElements=False)
    articles = tree.findall(".//article")
    parents = {c: p for p in tree.iter() for c in p}
    if len(articles) != 1:
        raise ValueError(f"Expected one article in {path}")
    ancestor = articles[0]
    while ancestor is not None:
        if not _visible(ancestor):
            raise ValueError(f"Hidden article in {path}")
        ancestor = parents.get(ancestor)
    ids = {}
    for node in tree.iter():
        if node.get("id"):
            ids.setdefault(node.get("id"), []).append(node)
    return articles[0], ids


def _location(page, key, term):
    article, ids = page
    if len(ids.get(key, [])) != 1:
        raise ValueError(f"Missing or ambiguous anchor: {key}")
    anchor = ids[key][0]
    if _visible(anchor):
        if term:
            for listing in _children(article, "ul"):
                for item in _children(listing, "li"):
                    if anchor in _children(item, "strong"):
                        return [item]
        elif anchor in article and anchor.tag in ("h2", "h3"):
            nodes = []
            for node in article[list(article).index(anchor) + 1:]:
                if node.tag in ("h2", "h3"):
                    break
                if _visible(node):
                    nodes.append(node)
            return nodes
    raise ValueError(f"Invalid reading location: {key}")


_SVG = "{http://www.w3.org/2000/svg}"


def _labels(node):
    for child in node:
        if _visible(child):
            if child.tag == _SVG + "g":
                yield from _labels(child)
            elif child.tag == _SVG + "text":
                yield _words(child)


def _evidence(nodes, kind):
    if kind == "prose":
        return [_words(p) for p in nodes if p.tag == "p"]
    if kind == "term":
        return [_words(nodes[0])]
    if kind == "figure":
        return [" ".join(_labels(image)) for pre in nodes if pre.tag == "pre"
                for image in _children(pre, _SVG + "svg")]
    if kind == "table":
        return [" | ".join(_words(cell) for cell in _children(row, "td"))
                for block in nodes if block.tag == "div" for table in _children(block, "table")
                for body in _children(table, "tbody") for row in _children(body, "tr")]
    raise ValueError(f"Unknown reader check: {kind}")


def _links(nodes, term):
    containers = (_children(nodes[0], "small") if term
                  else [p for p in nodes if p.tag == "p"])
    return {a.get("href") for node in containers for a in _children(node, "a") if _words(a)}


def _validate(rule):
    allowed = {"section", "kind", "ko", "en", "both", "exclude", "links"}
    if not isinstance(rule, dict) or set(rule) - allowed:
        raise ValueError("Invalid reader check fields")
    if not re.fullmatch(r"[\w-]+\.html#[\w-]+", str(rule.get("section", ""))):
        raise ValueError("Invalid reader check section")
    for field in rule.keys() - {"section", "kind"}:
        values = rule[field]
        if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError(f"Invalid reader check list: {field}")
    if ("ko" in rule) != ("en" in rule) or not rule.keys() & {"ko", "both", "links"}:
        raise ValueError("Missing bilingual reader evidence")
    if "links" in rule and rule.get("kind") not in ("term", "prose"):
        raise ValueError("Only prose and definitions support reading links")


def check_edition(root: Path, path: Path, manifest: dict):
    """Bind a bilingual profile to this build only after every witness has passed."""
    data = path.read_bytes()
    fingerprint = sha256(data).hexdigest()
    if manifest["inputs"].get("reader_checks", fingerprint) != fingerprint:
        raise ValueError("Reader checks changed since the source edition")
    rules = json.loads(data)
    if not isinstance(rules, list) or not rules:
        raise ValueError("Expected a nonempty list of reader checks")
    for rule in rules:
        _validate(rule)
    for language, base in (("ko", root), ("en", root / "en")):
        @lru_cache(maxsize=None)
        def page(name):
            return _page(owned_path(base, name))

        for rule in rules:
            address = rule["section"]
            name, key = address.split("#")
            kind = rule.get("kind")
            term = kind == "term"
            nodes = _location(page(name), key, term)
            lines = _evidence(nodes, kind)
            if kind == "figure" and len(lines) != 1:
                raise ValueError(f"Expected one visible SVG in {language}/{address}")
            for value in rule.get("both", []) + rule.get(language, []):
                if not any(value == line if kind == "table" else value in line for line in lines):
                    raise ValueError(f"Recheck {language}/{address} {kind}: {value}")
            for value in rule.get("exclude", []):
                if any(value in line for line in lines):
                    raise ValueError(f"Unexpected {language}/{address} {kind}: {value}")
            for target in rule.get("links", []):
                if (not re.fullmatch(r"(?:[\w-]+\.html)?(?:#[\w-]+)?", target)
                        or target not in _links(nodes, term)):
                    raise ValueError(f"Lost link in {language}/{address}: {target}")
                filename, _, fragment = target.partition("#")
                destination = page(filename or name)
                if fragment:
                    _location(destination, fragment, filename == "glossary.html" or (term and not filename))
    manifest["inputs"]["reader_checks"] = fingerprint
    for module in (Path(__file__), Path(reading_paths.__file__)):
        manifest["engine"][module.name] = sha256(module.read_bytes()).hexdigest()
