"""Match contiguous evidence within a single reader page, retaining source offsets."""
from functools import cached_property
import re


# Preserve literal code and operators. Only a continued Markdown block quote
# can lose its repeated marker. Never erase ordinary spaces between words.
_TOKENS = re.compile(
    r"(?m)^[ ]{0,3}(?P<fence>`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^[ ]{0,3}(?P=fence)[ \t]*$|\Z)"
    r"|(?P<code>`+)[\s\S]*?(?P=code)|(?P<space>[ \t\r\n]+)")
_MARKER = re.compile(r" {0,3}>[ \t]")
_PARTICLE = re.compile(r"(?<!\w)([가-힣]+)([은는이가])(?= \S)")
_SWAP = {"은": "이", "이": "은", "는": "가", "가": "는"}


def _layout(text):
    """Return searchable prose, original boundary offsets and literal ranges."""
    chunks, offsets, literals = [], [], []
    pos = 0
    for m in _TOKENS.finditer(text):
        if m.start() < pos:
            continue
        chunks.append(text[pos:m.start()])
        offsets.extend(range(pos, m.start()))
        pos = m.end()
        if not m["space"]:
            literals.append((len(offsets), len(offsets) + len(m[0])))
            chunks.append(m[0])
            offsets.extend(range(m.start(), pos))
            continue
        if m[0].count("\n") == 1 and text.startswith("> ", pos):
            start = text.rfind("\n", 0, m.start()) + 1
            if _MARKER.match(text, start, m.start()):
                pos += 2
        chunks.append(" ")
        offsets.append(m.start())
    chunks.append(text[pos:])
    offsets.extend(range(pos, len(text) + 1))
    return "".join(chunks), offsets, literals


class PageQuotes:
    def __init__(self, page):
        self.page = page

    @cached_property
    def layout(self):
        return _layout(self.page)

    def _match(self, kind, start, end):
        return dict(kind=kind, start=start, end=end, source=self.page[start:end])

    def match(self, quote):
        if not quote.strip():
            return dict(kind="missing")
        start = self.page.find(quote)
        if start >= 0:
            return self._match("exact", start, start + len(quote))

        needle = _layout(quote.strip())[0]
        if result := self._find(needle):
            return result

        # Allow a single topic/subject swap after a complete Korean word.
        # Require a matching final consonant and context after the particle.
        for m in _PARTICLE.finditer(needle):
            final = (ord(m[1][-1]) - ord("가")) % 28
            if bool(final) != (m[2] in "은이"):
                continue
            i = m.start(2)
            candidate = needle[:i] + _SWAP[m[2]] + needle[i + 1:]
            if result := self._find(candidate, m):
                return result
        return dict(kind="unmatched")

    def _find(self, needle, particle=None):
        text, offsets, literals = self.layout
        start = text.find(needle)
        while start >= 0:
            end = start + len(needle)
            # A partial excerpt inside literal code must match verbatim.
            partial = any(a < start < b or a < end < b for a, b in literals)
            if not partial:
                if particle is None:
                    return self._match("layout", offsets[start], offsets[end])
                prefix = start + particle.start()
                i = start + particle.start(2)
                if (not prefix or not re.match(r"\w", text[prefix - 1])) and not any(
                        a <= i < b for a, b in literals):
                    return self._match("particle", offsets[start], offsets[end])
            start = text.find(needle, start + 1)
        return None

    def verify(self, quotes):
        return [self.match(q) for q in quotes] or [dict(kind="missing")]


def supported(checks):
    return bool(checks) and all(c["kind"] in {"exact", "layout", "particle"} for c in checks)


def summary(results):
    groups = {kind: [] for kind in ("layout", "particle", "missing", "unmatched")}
    for path, row in results.items():
        for item in row["answers"] + row["attributions"]:
            for check in item["quote_checks"]:
                kind = check["kind"]
                if kind in groups and path not in groups[kind]:
                    groups[kind].append(path)
    return groups
