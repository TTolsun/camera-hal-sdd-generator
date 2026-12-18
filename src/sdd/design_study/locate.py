"""Rank exact occurrences as navigation hints. Only original source reaches review."""
import re

from .explore import quoted_spans


def locate(text, terms):
    matches = {}
    missing = []
    for term in terms:
        token = term.strip().split("(")[0].strip()
        hits = []
        for needle in dict.fromkeys((token, token.split("::")[-1])):
            if not needle:
                continue
            for hit in re.finditer(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", text):
                i = hit.start()
                left = text[text.rfind("\n", 0, i) + 1:i]
                tail = text[hit.end():hit.end() + 600]
                definition = re.match(r"\s*\([^;{}]*\)[^;{}]*\{", tail)
                score = 4 * bool(definition) + 2 * ("::" in left or "::" in needle)
                score -= 8 * left.lstrip().startswith(("*", "//", "/*"))
                hits.append((-score, i, needle))
            if hits:
                break
        if not hits:
            missing.append(term)
        for _, start, needle in sorted(hits)[:3]:
            matches[start] = needle
    if not matches:
        first = re.search(r"\S+", text)
        matches[first.start()] = first.group()[:64]
    return [(i, matches[i]) for i in sorted(matches)], missing


def windows(sources, picks, budget):
    if not picks or set(sources) != set(picks) or budget < 512 * len(picks):
        raise ValueError("근거 경로와 최소 발췌 예산을 확인하세요.")
    bounds, excerpts, report = {}, {}, {}
    # Return unused space from short headers and tests to larger implementations.
    for n, name in enumerate(sorted(picks, key=lambda p: len(sources[p]))):
        text = sources[name]
        hits, missing = locate(text, picks[name])
        offsets, tokens = zip(*hits)
        ranges = quoted_spans(text, tokens, budget // (len(picks) - n), list(offsets))
        excerpts[name] = "\n…\n".join(text[a:b] for a, b in ranges)
        budget -= len(excerpts[name])
        bounds[name] = ranges
        report[name] = dict(missing=missing, hits=hits, complete=ranges == [[0, len(text)]])
    return excerpts, bounds, report
