"""Keep reviewed answers reachable after a book is shortened or reorganized."""
from pathlib import Path
import re

import html5lib

from .editorial import READER_GOALS
from .site_paths import owned_path


def _visible(node):
    """Reject explicit hiding in generated markup. Check the stylesheet in a browser."""
    return (node.get("hidden") is None and node.get("aria-hidden", "").lower() != "true"
            and not re.search(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b",
                              node.get("style", ""), re.I))


def _prose(node):
    yield node.text or ""
    for child in node:
        if child.tag in {"code", "span", "strong", "em"} and _visible(child):
            yield from _prose(child)
        else:
            yield " "
        yield child.tail or ""


def _sections(path):
    """Only visible article prose can witness an answer, never navigation or figures."""
    tree = html5lib.parse(path.read_bytes(), override_encoding="utf-8", namespaceHTMLElements=False)
    articles = tree.findall(".//article")
    if len(articles) != 1:
        raise ValueError(f"Expected one article in {path.name}")
    parents = {child: parent for parent in tree.iter() for child in parent}
    ancestor = articles[0]
    while ancestor is not None:
        if not _visible(ancestor):
            raise ValueError(f"Hidden article in {path.name}")
        ancestor = parents.get(ancestor)
    sections = {}
    section = None
    for node in articles[0]:
        if node.tag == "h2":
            key = node.get("id")
            if not key or key in sections or not _visible(node):
                raise ValueError(f"Missing or duplicate heading in {path.name}")
            section = sections[key] = ([], set())
        elif section and node.tag == "p" and _visible(node):
            prose, links = section
            links.update(link.get("href") for link in node.findall("a")
                         if _visible(link) and "".join(_prose(link)).strip())
            # Never accept a link label or the hidden contents of an inline element.
            line = " ".join("".join(_prose(node)).split())
            if line:
                prose.append(line)
    return sections


def reading_samples(root: Path, paths: dict, languages=("ko", "en")):
    """Validate a reviewed route, then return blind reading inputs without answer keys.

    Each path starts in a real section. Crossing a chapter boundary requires a
    link from the source section. A surviving bookmark alone cannot pass.
    """
    if set(paths) != set(READER_GOALS) or not languages or not set(languages) <= {"ko", "en"}:
        raise ValueError("Review the complete set of reader goals")
    samples = {}
    for lang in languages:
        base = root if lang == "ko" else root / lang
        chapters = {}
        samples[lang] = {}
        for goal, task in paths.items():
            trail = {}
            previous, links = None, set()
            question = task["question"].get(lang)
            if not isinstance(question, str) or not question.strip() or not task["steps"]:
                raise ValueError(f"Missing reading task: {lang}/{goal}")
            for step in task["steps"]:
                address = step["section"]
                if not re.fullmatch(r"[\w-]+\.html#[\w-]+", address) or address in trail:
                    raise ValueError(f"Invalid section in {goal}: {address}")
                name, key = address.split("#")
                if name not in chapters:
                    chapters[name] = _sections(owned_path(base, name))
                if previous and previous != name and address not in links:
                    raise ValueError(f"Lost link in {lang}/{goal}: {previous} -> {address}")
                if key not in chapters[name]:
                    raise ValueError(f"Lost section in {lang}/{goal}: {address}")
                paragraphs, links = chapters[name][key]
                evidence = step.get(lang)
                if not isinstance(evidence, list) or not evidence:
                    raise ValueError(f"Missing evidence for {lang}/{goal}: {address}")
                for phrase in evidence:
                    if not isinstance(phrase, str) or not phrase.strip() or not any(phrase in p for p in paragraphs):
                        raise ValueError(f"Recheck answer in {lang}/{goal}: {address} ({phrase!r})")
                trail[address] = paragraphs
                previous = name
            samples[lang][goal] = dict(question=question, passages=trail)
    return samples


def main():
    """Prepare independent reading material from a verified export."""
    import argparse
    import json
    from .site_build import verify_site

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("paths", type=Path)
    args = parser.parse_args()
    verify_site(args.site)
    samples = reading_samples(args.site, json.loads(args.paths.read_bytes()))
    print(json.dumps(samples, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
