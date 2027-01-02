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
    # The full copula is natural after both vowels and consonants.
    if match[0] in ('며', '이며'):
        return '이며' + suffix[match.end():]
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
                                 + r')(?![a-zA-Z0-9_:/-]|\((?![가-힣])|\\_|\.[a-zA-Z])', re.ASCII | re.I)
        self.inflected = re.compile(r'(?<![A-Za-z0-9_:/])(' + _choices(self.readings)
                                   + r')([가-힣]+)', re.I | re.ASCII)
        self.quoted = re.compile(r'(?<![A-Za-z0-9_:/])(' + _choices(self.readings)
                                 + r")(['’”\"」』]|\*\*|__)([가-힣]+)", re.I | re.ASCII)
        self.contexts = []
        contextual_names = set()
        for term in terms:
            if not isinstance(term.contexts, dict):
                raise ValueError(f'Invalid contexts for {term.term}')
            for noun, rule in term.contexts.items():
                if (not isinstance(noun, str) or not re.fullmatch('[가-힣]+', noun)
                        or not isinstance(rule, dict) or not (rule.get('left') or rule.get('right'))
                        or set(rule) - {'left', 'right', 'except_left', 'except_right'}
                        or any(not isinstance(v, list) or not all(isinstance(w, str) and w.strip()
                                                                  for w in v) for v in rule.values())):
                    raise ValueError(f'Invalid noun context for {term.term}')
                if noun in contextual_names:
                    raise ValueError(f'Ambiguous noun context: {noun}')
                contextual_names.add(noun)
                pattern = re.compile(r'(?<![가-힣A-Za-z0-9_])' + noun
                                     + r'(?=(?:에서|에는|부터|까지|에도|으로|이나|이라면|이라는|이며|이고|들에|마다|보다|별|[이을은과도의에만])?(?![가-힣A-Za-z0-9_]))')
                self.contexts.append((pattern, term.term, rule))
        self.words = {}
        for term in terms:
            for name in term.aliases:
                if HANGUL.search(name):
                    if self.words.setdefault(name, term.term) != term.term:
                        raise ValueError(f'Ambiguous spelling: {name}')
        for phrase, replacement in (forms or {}).items():
            if self.words.setdefault(phrase, replacement) != replacement:
                raise ValueError(f'Ambiguous inflection: {phrase}')
        # Allow inline spelling repairs only for explicitly reviewed multi-word labels.
        self.inline_labels = {k: v for k, v in (forms or {}).items()
                              if ' ' in k and k.isascii() and k.casefold() == v.casefold()}
        self.continuations = {}
        for key, value in (forms or {}).items():
            label, sep, rest = key.partition(' ')
            if sep and label.isascii() and value.startswith(label + ' '):
                self.continuations.setdefault(label, {})[' ' + rest] = value[len(label):]
        if contextual_names.intersection(self.words):
            raise ValueError('A contextual noun must not also be an unconditional spelling')
        for phrase in exceptions:
            self.words[phrase] = phrase
        alternatives = '|'.join(map(re.escape, sorted(self.words, key=len, reverse=True)))
        self.pattern = re.compile(r'(?<![A-Za-z_가-힣])(?:' + (alternatives or '(?!)') + r')(?![A-Za-z0-9_])')

    def text(self, value):
        def defines(match, name):
            # Keep the Korean explanation in "요청 객체인 Request" and
            # "촬영 요청을 Request라고 …" instead of naming the term twice.
            if not HANGUL.search(match[0]) or not name.isascii():
                return False
            label = re.escape(name.split()[0])
            return bool(re.match(r"(?:인 |(?:을|를) )" + label + r"(?![A-Za-z0-9_])", match.string[match.end():]))

        def render(match):
            name = self.words[match[0]]
            if name == match[0] or defines(match, name):
                return match[0]
            return (' ' if match.start() and value[match.start()-1].isdigit() else '') + name

        value = self.pattern.sub(render, value)
        for pattern, replacement, rule in self.contexts:
            window = 2 + max(len(word) for words in rule.values() for word in words)
            def contextual(m):
                left = m.string[max(0, m.start()-window):m.start()]
                right = m.string[m.end():m.end()+window]
                def before(key):
                    return any(left.endswith(w + ' ') and
                               (len(left) == len(w)+1 or not left[-len(w)-2].isalnum())
                               for w in rule.get(key, ()))
                def after(key):
                    return right.startswith(tuple(rule.get(key, ())))
                if before('except_left') or after('except_right') or defines(m, replacement):
                    return m[0]
                return replacement if before('left') or after('right') else m[0]
            value = pattern.sub(contextual, value)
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
        value = self.quoted.sub(lambda m: m[1] + m[2] + self.after(m[1], m[3]), value)
        return self.inflected.sub(lambda m: m[1] + self.after(m[1], m[2]), value)

    def after(self, label, suffix):
        for key, value in self.continuations.get(label, {}).items():
            if suffix.startswith(key):
                suffix = value + suffix[len(key):]
                break
        return particle(self.readings.get(label.casefold()), suffix)

    def mermaid(self, source):
        # Only touch label payloads. Node IDs, directives and link URLs are literal.
        def line(s):
            if s.lstrip().startswith(('%%', 'click ', 'style ', 'classDef ', 'linkStyle ')):
                return s
            return re.sub(r'"([^"\n]+)"|\|([^"\n|]+)\||\[([^"\n\]]+)\]',
                          lambda m: m[0][0] + self.text(m[m.lastindex]) + m[0][-1], s)
        return ''.join(line(s) for s in source.splitlines(keepends=True))

    def markdown(self, value):
        # Preserve identifiers, link destinations, front matter and literal examples.
        parts = re.split(r'(\A---\n.*?^---\s*$|^[ \t]*(?:```|~~~).*?^[ \t]*(?:```|~~~)[ \t]*$|<!--.*?-->|<[^<>\n]+>|\]\([^\n)]*\)|'
                         r'\{[#.][^}]*\}|`+[^`\n]+`+|https?://\S+)', value, flags=re.M | re.S)
        for i, part in enumerate(parts):
            if i % 2 == 0:
                if i and parts[i-1].startswith(chr(96)):
                    part = self.after(parts[i-1].strip(chr(96)), part)
                parts[i] = self.text(part)
            elif part.startswith(chr(96)) and part.strip(chr(96)) in self.inline_labels:
                name = part.strip(chr(96))
                parts[i] = part.replace(name, self.inline_labels[name])
            elif part.startswith('](') and '[' in parts[i-1] and i+1 < len(parts):
                label = parts[i-1].rsplit('[', 1)[1]
                parts[i+1] = self.after(label, parts[i+1])
            elif re.match(r'^\s*(?:\x60{3}|~~~)(mermaid|text)\s', part):
                if 'mermaid' in part.splitlines()[0]:
                    parts[i] = self.mermaid(part)
                elif HANGUL.search(part):
                    # An English text fence may be literal tool output.
                    parts[i] = self.text(part)
        return ''.join(parts)
