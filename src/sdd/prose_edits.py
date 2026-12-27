"""Apply reviewed Korean sentences only to matching reader text."""
from html import escape
import json
from pathlib import Path
import re

_CODE = re.compile(r'\x60([^\x60\n]+)\x60')
_MD_LITERAL = (r'\A---\n.*?^---[ \t]*$|^[ \t]*(?:\x60{3}|~~~).*?^[ \t]*(?:\x60{3}|~~~)[ \t]*$'
               r'|<!--.*?-->|<[^<>\n]+>|\]\([^\n)]*\)|https?://\S+|^\s*#+ .*?$')
_HTML_LITERAL = r'<!--.*?-->|<(script|style|pre|svg|h[1-6])\b[^>]*>.*?</\1>|<(?!code>)[^>]+>'


def _html(value):
    return _CODE.sub(r'<code>\1</code>', escape(value, quote=False))


class ProseEdits:
    """Keep edits local to the reviewed page. Downloads also include the glossary."""

    def __init__(self, path=None):
        self.path = path
        self.pages = {}
        self._cache = {}
        if not path:
            return
        pages = json.loads(path.read_bytes())
        if not isinstance(pages, dict):
            raise ValueError('Expected a map of reviewed pages')
        for name, pairs in pages.items():
            if not re.fullmatch(r'[\w-]+', name) or not isinstance(pairs, list):
                raise ValueError(f'Invalid reviewed page: {name}')
            edits = self.pages[name] = {}
            for pair in pairs:
                if not isinstance(pair, list) or len(pair) != 2:
                    raise ValueError(f'Invalid prose pair in {name}')
                old, new = pair
                if (not all(isinstance(s, str) and s.strip() and '\n' not in s
                            and s.count(chr(96)) == 2 * len(_CODE.findall(s))
                            and not re.search(r'<[a-zA-Z/]|[\[\]{}]|\]\(', _CODE.sub('', s))
                            for s in (old, new)) or old == new or old in edits
                        or _CODE.findall(old) != _CODE.findall(new)):
                    raise ValueError(f'Invalid prose edit in {name}: {old!r}')
                edits[old] = new

    def _rules(self, page, html):
        rules = {}
        for name, pairs in self.pages.items():
            if name != page and (page != 'full' or name == 'glossary'):
                continue
            for old, new in pairs.items():
                if html:
                    old, new = _html(old), _html(new)
                elif '_' in old:
                    def escaped(s):
                        return ''.join(t if i % 2 else t.replace('_', r'\_')
                                       for i, t in enumerate(re.split(r'(\x60[^\x60]+\x60)', s)))
                    rules[escaped(old)] = escaped(new)
                if rules.setdefault(old, new) != new:
                    raise ValueError(f'Conflicting prose edits: {old}')
        if not rules:
            return None, {}
        # Match whole replacements first on subsequent exports. Never cascade edits.
        alternatives = sorted(set(rules) | set(rules.values()), key=len, reverse=True)
        literal = _HTML_LITERAL if html else _MD_LITERAL
        code = r'<code>.*?</code>' if html else r'\x60+[^\x60\n]+\x60+'
        pattern = literal + '|' + '|'.join(map(re.escape, alternatives)) + '|' + code
        return re.compile(pattern, re.M | re.S), rules

    def apply(self, value, page, *, html=False):
        if not self.pages:
            return value
        key = (Path(page).stem, html)
        if key not in self._cache:
            self._cache[key] = self._rules(*key)
        pattern, rules = self._cache[key]
        if not pattern:
            return value
        return pattern.sub(lambda m: rules.get(m[0], m[0]), value)
