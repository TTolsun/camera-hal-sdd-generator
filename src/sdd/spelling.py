"""Korean technical spelling rules for prose and diagrams."""
from pathlib import Path
import re

HANGUL = re.compile('[가-힣]')
COMMON = Path(__file__).with_name('common_terms.yaml')


# Keep spelling decisions separate from the Korean reading of the label.
_PARTICLES = (
    ('으로', '로'), ('은', '는'), ('이', '가'), ('을', '를'), ('과', '와'),
    ('이나', '나'), ('이라도', '라도'), ('이라는', '라는'), ('이라면', '라면'),
    ('이라고', '라고'), ('이라서', '라서'), ('이며', '며'), ('이면', '면'),
    ('이든', '든'), ('이란', '란'), ('이랑', '랑'), ('이든지', '든지'),
)
_PAIRS = {word: pair for pair in _PARTICLES for word in pair}
_SUFFIX = re.compile('(?:' + '|'.join(sorted(_PAIRS, key=len, reverse=True))
                     + r')(?=(?:부터|만|도|서|써|는|의|까지|에|라도|밖에|든지)*(?![가-힣]))')


def particle(reading, suffix):
    """Select a postposition from the final Hangul syllable, including ㄹ + 로."""
    match = _SUFFIX.match(suffix)
    if not match or not reading:
        return suffix
    consonant, vowel = _PAIRS[match[0]]
    final = (ord(reading[-1]) - ord('가')) % 28
    ending = consonant if final and not (final == 8 and vowel == '로') else vowel
    return ending + suffix[match.end():]


def canonical(name, kind):
    if kind == 'exact':
        return name
    if kind == 'acronym':
        return name.upper()
    if kind != 'concept':
        raise ValueError(f'Unknown term kind: {kind}')
    def title(m):
        word = m[0]
        if m.start() and word.lower() in {'of', 'in', 'to', 'for', 'and', 'or', 'on', 'the'}:
            return word.lower()
        if word.isupper() or any(c.isupper() for c in word[1:]):
            return word
        return word.capitalize()
    return re.sub(r'[A-Za-z][A-Za-z0-9]*', title, name)


def _choices(names):
    return '|'.join(map(re.escape, sorted(names, key=len, reverse=True))) or '(?!)'



class Spelling:
    """Only explicitly registered Korean technical forms are rewritten."""

    def __init__(self, terms, exceptions=(), forms=None):
        self.readings = {}
        self.concepts = set()
        self.display = {}
        self.literal_aliases = set()
        for term in terms:
            for name in [term.term, *term.aliases]:
                if HANGUL.search(name):
                    continue
                key = name.casefold()
                if name != term.term and name.isupper():
                    self.literal_aliases.add(name)
                if term.kind == 'concept' or (term.kind == 'acronym' and len(name) >= 3):
                    self.concepts.add(key)
                if term.pronunciation:
                    self.readings[key] = term.pronunciation
                if term.kind != 'exact' or name == term.term:
                    self.display[key] = term.term
        self.labels = re.compile(r'(?<![a-zA-Z0-9_./:-])(?:' + _choices(self.display)
                                 + r')(?![a-zA-Z0-9_:/(-]|\\_|\.[a-zA-Z])', re.ASCII | re.I)
        self.inflected = re.compile(r'(?<![A-Za-z0-9_:/])(' + _choices(self.readings)
                                   + r')([가-힣]+)', re.I | re.ASCII)
        self.words = {}
        for term in terms:
            for name in term.aliases:
                if HANGUL.search(name):
                    if self.words.setdefault(name, term.term) != term.term:
                        raise ValueError(f'Ambiguous spelling: {name}')
        for phrase, replacement in (forms or {}).items():
            if self.words.setdefault(phrase, replacement) != replacement:
                raise ValueError(f'Ambiguous inflection: {phrase}')
        for phrase in exceptions:
            self.words[phrase] = phrase
        alternatives = '|'.join(map(re.escape, sorted(self.words, key=len, reverse=True)))
        self.pattern = re.compile(r'(?<![A-Za-z_가-힣])(?:' + (alternatives or '(?!)') + r')(?![A-Za-z0-9_])')

    def text(self, value):
        def render(match):
            name = self.words[match[0]]
            if name == match[0]:
                return name
            return (' ' if match.start() and value[match.start()-1].isdigit() else '') + name

        value = self.pattern.sub(render, value)
        if not self.display:
            return value
        def label(m):
            old = m[0]
            if old in self.literal_aliases:
                return old
            name = self.display[old.casefold()]
            # Mixed case is significant for code and products. Short all-caps
            # labels must not turn ordinary English words into abbreviations.
            return name if old == name or old.casefold() in self.concepts else old
        value = self.labels.sub(label, value)
        return self.inflected.sub(lambda m: m[1] + self.after(m[1], m[2]), value)

    def after(self, label, suffix):
        return particle(self.readings.get(label.casefold()), suffix)

    def markdown(self, value):
        # Preserve identifiers, link destinations, front matter and literal examples.
        parts = re.split(r'(\A---\n.*?^---\s*$|^[ \t]*(?:```|~~~).*?^[ \t]*(?:```|~~~)[ \t]*$|<!--.*?-->|<[^<>\n]+>|\]\([^\n)]*\)|'
                         r'\{[#.][^}]*\}|`+[^`\n]+`+|https?://\S+)', value, flags=re.M | re.S)
        for i, part in enumerate(parts):
            if i % 2 == 0:
                if i and parts[i-1].startswith(chr(96)):
                    part = self.after(parts[i-1].strip(chr(96)), part)
                parts[i] = self.text(part)
            elif re.match(r'^\s*(?:\x60{3}|~~~)(mermaid|text)\s', part):
                if 'mermaid' in part.splitlines()[0]:
                    parts[i] = re.sub(r'"([^"\n]+)"', lambda m: '"' + self.text(m[1]) + '"', part)
                elif HANGUL.search(part):
                    # An English text fence may be literal tool output.
                    parts[i] = self.text(part)
        return ''.join(parts)
