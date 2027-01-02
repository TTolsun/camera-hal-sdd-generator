"""Check approved evidence at its reading location, after rendering and translation."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import posixpath
import re

from . import reader_markup
from .reader_markup import article, prose, visible
from .site_paths import owned_path


def _words(node):
    return " ".join("".join(prose(node)).split())


def _children(node, tag):
    return [child for child in node if child.tag == tag and visible(child)]


def _page(path):
    tree, body = article(path)
    ids = {}
    for node in tree.iter():
        if node.get("id"):
            ids.setdefault(node.get("id"), []).append(node)
    return body, ids


def _location(page, key, term):
    article, ids = page
    if len(ids.get(key, [])) != 1:
        raise ValueError(f"Missing or ambiguous anchor: {key}")
    anchor = ids[key][0]
    if visible(anchor):
        if term is not False:
            for listing in _children(article, "ul"):
                for item in _children(listing, "li"):
                    if anchor in _children(item, "strong"):
                        return [item]
        if term is not True and anchor in article and anchor.tag in ("h2", "h3"):
            nodes = []
            for node in article[list(article).index(anchor) + 1:]:
                if node.tag in ("h2", "h3"):
                    break
                if visible(node):
                    nodes.append(node)
            return nodes
    raise ValueError(f"Invalid reading location: {key}")


_SVG = "{http://www.w3.org/2000/svg}"


def _labels(node):
    for child in node:
        if visible(child):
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


def _inline_links(node):
    for child in node:
        if visible(child):
            if child.tag == "a" and _words(child):
                yield child.get("href")
            elif child.tag in {"strong", "em", "span"}:
                yield from _inline_links(child)


def _links(nodes, term):
    containers = (_children(nodes[0], "small") if term
                  else [p for p in nodes if p.tag == "p"])
    return {href for node in containers for href in _inline_links(node)}


_PAGE = r"(?:[\w-][\w.-]*/)*[\w-][\w.-]*\.html"


def _destination(name, target):
    """Resolve the exact rendered relative URL under the current language root."""
    if not re.fullmatch(rf"(?:(?:\.\.?/)*{_PAGE})?(?:#[\w.-]+)?", target):
        raise ValueError(f"Invalid reader link: {target}")
    relative, _, fragment = target.partition("#")
    dest = posixpath.normpath(posixpath.join(posixpath.dirname(name), relative)) if relative else name
    if dest.startswith("../") or dest.lower().startswith("en/"):
        raise ValueError(f"Reader link outside language root: {target}")
    return dest, fragment


def _validate(rule, bilingual):
    allowed = {"section", "kind", "ko", "en", "both", "exclude", "links"}
    if not isinstance(rule, dict) or set(rule) - allowed:
        raise ValueError("Invalid reader check fields")
    address = rule.get("section")
    if (not isinstance(address, str) or not re.fullmatch(rf"{_PAGE}#[\w.-]+", address)
            or address.lower().startswith("en/")):
        raise ValueError("Invalid reader check section")
    for field in rule.keys() - {"section", "kind"}:
        values = rule[field]
        if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError(f"Invalid reader check list: {field}")
    if ("en" in rule) != (bilingual and "ko" in rule) or not rule.keys() & {"ko", "both", "links"}:
        raise ValueError("Missing or inconsistent reader evidence for selected languages")
    if "links" in rule and rule.get("kind") not in ("term", "prose"):
        raise ValueError("Only prose and definitions support reading links")


def check_edition(root: Path, path: Path, manifest: dict):
    """A list always requires both languages. Korean-only releases opt in explicitly."""
    data = path.read_bytes()
    fingerprint = sha256(data).hexdigest()
    if manifest["inputs"].get("reader_checks", fingerprint) != fingerprint:
        raise ValueError("Reader checks changed since the source edition")
    rules = json.loads(data)
    languages = ("ko", "en")
    if isinstance(rules, dict):
        if set(rules) != {"languages", "checks"} or rules["languages"] != ["ko"]:
            raise ValueError("Expected a bilingual list or a Korean-only reader profile")
        if any((root / "en").rglob("*.html")) or any(
                name.startswith("en/") and name.endswith(".html") for name in manifest.get("outputs", {})):
            raise ValueError("A bilingual site requires bilingual reader checks")
        languages, rules = ("ko",), rules["checks"]
    if not isinstance(rules, list) or not rules:
        raise ValueError("Expected a nonempty list of reader checks")
    for rule in rules:
        _validate(rule, "en" in languages)
    for language in languages:
        base = root if language == "ko" else owned_path(root, language)

        @lru_cache(maxsize=None)
        def page(name):
            path = owned_path(base, name)
            if not path.is_file() or path != base.resolve() / name:
                raise ValueError(f"Missing or redirected reader page: {language}/{name}")
            return _page(path)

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
                if target not in _links(nodes, term):
                    raise ValueError(f"Lost link in {language}/{address}: {target}")
                filename, fragment = _destination(name, target)
                destination = page(filename)
                if fragment:
                    _location(destination, fragment, term=None)
    manifest["inputs"]["reader_checks"] = fingerprint
    for module in (Path(__file__), Path(reader_markup.__file__)):
        manifest["engine"][module.name] = sha256(module.read_bytes()).hexdigest()


def profile_path(cfg):
    name = cfg.site.reader_checks
    if not isinstance(name, str) or not name.strip():
        raise ValueError("site.reader_checks must name a project-relative JSON file")
    return owned_path(cfg.root, name)


def verify_configured(cfg, root):
    """Check a staged site against the current project before verification or deployment."""
    if cfg.site.reader_checks is None:
        return None
    manifest = json.loads((root / "site-manifest.json").read_bytes())
    if "reader_checks" not in manifest["inputs"]:
        raise ValueError("Rebuild this site with the configured reader checks")
    check_edition(root, profile_path(cfg), manifest)
    return manifest["build_id"]
