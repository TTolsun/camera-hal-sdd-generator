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


def boundary_hits(text, hits, limit):
    """Find omitted policy statements, not proof of their applicability."""
    positions, tokens = zip(*hits)
    original = quoted_spans(text, tokens, limit, list(positions))
    if len(text) <= limit:
        return [], original
    # Keep a small number of complete statements, including both ends of a
    # named limit. Never drop an original anchor to make room for a hint.
    candidates = []
    constants = {}
    for match in re.finditer(r"(?m)^[^\n]{1,180}$", text):
        line = match.group().strip()
        if not line:
            continue
        start = match.start() + match.group().index(line)
        defined = re.search(r"\b(\w+)\s*=\s*\d+[uUlL]*\s*;", line)
        if defined and re.search(r"\b(?:const|constexpr|final)\b", line):
            constants[defined[1]] = (start, line)
        if re.search(r"\b(?:min|max|clamp)\s*\(|\.size\(\)\s*/", line):
            score = 0
        elif re.search(r"\b(?:if|while)\s*\(.*\s[<>]", line):
            score = 2
        elif line.startswith(("*", "//")) and re.search(
                r"\b(?:workaround|older|separately|reject|fallback|LTS)\b", line, re.I):
            score = 1
        else:
            continue
        refs = [constants[t] for t in re.findall(r"\w+", line) if t in constants]
        candidates.append((score if not refs else -1, start, [(start, line), *refs]))
    extra = {}
    ranges = original
    for _, _, group in sorted(candidates)[:32]:
        if all(any(a <= i and i + len(s) <= b for a, b in ranges) for i, s in group):
            continue
        trial = dict(extra)
        trial.update(group)
        if len(trial) > 6 or sum(map(len, trial.values())) > limit // 8:
            continue
        anchors = hits + list(trial.items())
        try:
            proposed = quoted_spans(text, [s for _, s in anchors], limit, [i for i, _ in anchors])
        except ValueError:
            continue
        # For distant statements, reserve narrow slices instead of distributing
        # the entire budget evenly over every new match.
        if sum(max(0, min(b, y) - max(a, x)) for a, b in original for x, y in proposed) < limit * .70:
            small = [[max(0, i - 48), min(len(text), i + len(s) + 48)] for i, s in trial.items()]
            remaining = limit - sum(b - a + 3 for a, b in small)
            if remaining < limit * .70:
                continue
            try:
                primary = quoted_spans(text, tokens, remaining, list(positions))
            except ValueError:
                continue
            proposed = []
            for a, b in sorted(primary + small):
                if proposed and a <= proposed[-1][1] + 3:
                    proposed[-1][1] = max(proposed[-1][1], b)
                else:
                    proposed.append([a, b])
        # Don't trade away too much surrounding context on an existing match.
        retained = sum(max(0, min(b, y) - max(a, x)) for a, b in original for x, y in proposed)
        if retained >= sum(b - a for a, b in original) * .70:
            extra, ranges = trial, proposed
        if len(extra) == 6:
            break
    return sorted(extra.items()), ranges


def windows(sources, picks, budget):
    if not picks or set(sources) != set(picks) or budget < 512 * len(picks):
        raise ValueError("근거 경로와 최소 발췌 예산을 확인하세요.")
    bounds, excerpts, report = {}, {}, {}
    # Return unused space from short headers and tests to larger implementations.
    for n, name in enumerate(sorted(picks, key=lambda p: len(sources[p]))):
        text = sources[name]
        hits, missing = locate(text, picks[name])
        boundaries, ranges = boundary_hits(text, hits, budget // (len(picks) - n))
        excerpts[name] = "\n…\n".join(text[a:b] for a, b in ranges)
        budget -= len(excerpts[name])
        bounds[name] = ranges
        report[name] = dict(missing=missing, hits=hits, boundaries=boundaries, complete=ranges == [[0, len(text)]])
    return excerpts, bounds, report
