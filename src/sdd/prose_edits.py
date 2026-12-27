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


class ProseTerms:
    """Project opt-in Korean wording for explanations, after reviewed edits."""

    def __init__(self, terms, *, full_names=()):
        if not isinstance(terms, dict) or any(
                not isinstance(k, str) or not re.fullmatch(r'[A-Za-z][가-힣A-Za-z ]*', k)
                or not isinstance(v, str) or not re.fullmatch(r'[가-힣]+(?: [가-힣]+)*', v)
                for k, v in terms.items()):
            raise ValueError("Invalid prose_terms")
        self.terms = terms
        names = '|'.join(map(re.escape, sorted(terms, key=len, reverse=True)))
        # Match full names before individual words (e.g. USB Video Class).
        protected = '|'.join(map(re.escape, sorted({n for n in full_names if n}, key=len, reverse=True)))
        keep = rf'(?P<full>{protected})(?![a-zA-Z0-9_])|' if protected else ''
        self.word = re.compile(
            r'[a-zA-Z_][a-zA-Z0-9_]*\([a-zA-Z0-9_.,: ]*\)|'
            r'(?<![a-zA-Z0-9_:/#.-])(?:' + keep + r'(?P<term>' + names + r')(?P<suffix>[가-힣]*)'
            r'(?![a-zA-Z0-9_:/-]|\((?![A-Za-z]*[가-힣])|\.[A-Za-z]))')

    def label(self, text):
        """Use the prose spelling for a visible label, never for its destination."""
        return self._text(text) if self.terms else text

    def diagram_labels(self, text, *, html=False):
        """Change quoted labels in the renderer's Mermaid fallback, keeping node IDs."""
        if not self.terms:
            return text
        block = (r'<code hidden>.*?</code>' if html else
                 r'^(?:~~~|\x60{3})mermaid\n.*?^(?:~~~|\x60{3})$')
        quote = '&quot;' if html else '"'
        label = re.compile(quote + r'([^\n]*?)' + quote)
        def replace(m):
            return label.sub(lambda s: quote + self.label(s[1]) + quote, m[0])
        return re.sub(block, replace, text, flags=re.M | re.S)

    def markdown_labels(self, text):
        if not self.terms:
            return text
        def replace(m):
            if not m['label']:
                return m[0]
            return m['open'] + self._outside(m['label'], r'\x60+[^\x60\n]+\x60+|<[^>]+>|\{#[^}]+\}') + m['end']
        return _LABELS.sub(replace, text)

    def _text(self, text):
        from .spelling import particle
        def replace(m):
            if m['term'] is None:
                return m[0]
            label = self.terms[m['term']]
            return label + particle(label, m['suffix'])
        return self.word.sub(replace, text)

    def apply(self, text, *, html=False):
        if not self.terms:
            return text
        if html:
            # The reader handles SVG labels and navigation separately.
            def block(m):
                if not m['body']:
                    return m[0]
                return m['open'] + self._prose(m['body']) + m['close']
            return _PARAGRAPH.sub(block, text)
        literal = _MD_LITERAL + r'|\x60+[^\x60\n]+\x60+|\[[^\]\n]+\]\([^\n)]*\)|^[-*] <a id=.*?$'
        return self._outside(text, literal)

    def _prose(self, text):
        return self._outside(text, r'<(?:code|a)\b[^>]*>.*?</(?:code|a)>|<[^>]+>|https?://[^\s<]+')

    def _outside(self, text, literal):
        parts = re.split('(' + literal + ')', text, flags=re.M | re.S)
        return ''.join(part if i % 2 else self._text(part) for i, part in enumerate(parts))


_LABELS = re.compile(
    r'^[ \t]*(?:\x60{3}|~~~).*?^[ \t]*(?:\x60{3}|~~~)[ \t]*$|<!--.*?-->|\x60+[^\x60\n]+\x60+'
    r'|(?P<open>(?P<heading>^#+ )|\[)(?P<label>[^\n]*?)(?P<end>(?(heading)$|\]\([^\n)]*\)))',
    re.S | re.M)


_PARAGRAPH = re.compile(
    r'<!--.*?-->|<(?P<skip>script|style|code|nav)\b[^>]*>.*?</(?P=skip)>'
    r'|(?P<open><(?P<tag>p|td|li)\b[^>]*>|<text [^>]*font-weight="400"[^>]*>)'
    r'(?P<body>.*?)(?P<close></(?(tag)(?P=tag)|text)>)', re.S)


class InlineCode:
    """Mark API references in reader prose for projects opting into code styling."""

    def __init__(self, names):
        if not isinstance(names, list) or not all(
                isinstance(n, str) and re.fullmatch(r'[A-Za-z_]\w*', n, re.ASCII) for n in names):
            raise ValueError('Invalid inline_identifiers')
        spellings = set(names) | {n.replace('_', r'\_') for n in names}
        alternatives = '|'.join(map(re.escape, sorted(spellings, key=len, reverse=True)))
        ident = r'[A-Za-z_][A-Za-z0-9_]*'
        # Match long options as a unit, including a simple assigned value.
        option = r'--[a-zA-Z][a-zA-Z0-9_-]*(?:=[a-zA-Z0-9_+/-]+(?:\.[a-zA-Z0-9_+-]+)*)?'
        self.token = re.compile(
            rf'(?<![\w:/#.-])(?:{option}(?![=])|{ident}(?:::{ident})+(?:\(\))?|{ident}\(\)|-E[A-Z]{{2,}}|{alternatives})'
            r'(?![\w:/-]|\.[A-Za-z]|\()', re.ASCII) if names else None

    def apply(self, text, *, html=False):
        if not self.token:
            return text
        if html:
            literal = (r'<li><strong id="(?:d\d+-)?term-.*?</li>'
                       r'|<!--.*?-->|<(script|style|pre|svg|code|a|nav|h[1-6]|title|summary)\b[^>]*>.*?</\1>'
                       r'|<[^>]+>|https?://[^\s<]+')
            template = r'<code>\g<0></code>'
        else:
            literal = _MD_LITERAL + r'|\x60+[^\x60\n]+\x60+|\[[^\]\n]+\]\([^\n)]*\)|^[-*] <a id=.*?$'
            def template(m):
                return '`' + m[0].replace(r'\_', '_') + '`'
        pieces = []
        start = 0
        for m in re.finditer(literal, text, re.M | re.S):
            pieces.extend((self.token.sub(template, text[start:m.start()]), m[0]))
            start = m.end()
        pieces.append(self.token.sub(template, text[start:]))
        return ''.join(pieces)


# Include attached particles and endings, keeping the suffix outside the code
# element so copy, search and Markdown conversion retain the original name.
_ATTACHED = re.compile(r'(?P<paren>\()?(?:<code>[^<\n]+</code>)(?(paren)\))[가-힣]+')
_PROTECTED = re.compile(
    r'<!--.*?-->|<(?P<skip>script|style|pre|svg|nav|a)\b[^>]*>.*?</(?P=skip)>'
    r'|<span class="code-unit">.*?</span>|<li><strong id="(?:d\d+-)?term-.*?</li>', re.S)


def keep_code_suffixes(text):
    """Bind short code references to Korean suffixes in exported HTML only."""
    def wrap(m):
        return '<span class="code-unit">' + m[0] + '</span>'

    parts = []
    start = 0
    for match in _PROTECTED.finditer(text):
        parts.extend((_ATTACHED.sub(wrap, text[start:match.start()]), match[0]))
        start = match.end()
    parts.append(_ATTACHED.sub(wrap, text[start:]))
    return ''.join(parts)
