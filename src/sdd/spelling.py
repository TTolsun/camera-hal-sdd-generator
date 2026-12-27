"""Korean technical spelling rules for prose and diagrams."""
from pathlib import Path
import re

HANGUL = re.compile('[가-힣]')
COMMON = Path(__file__).with_name('common_terms.yaml')


class Spelling:
    """Only explicitly registered Korean technical forms are rewritten."""

    def __init__(self, terms, exceptions=(), forms=None):
        self.words = {}
        self.forms = forms or {}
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
            # A subject particle must not consume the start of the copula (입니다).
            if match[0] in self.forms and match[0].endswith('이') and value[match.end():].startswith(
                    ('며', '고', '면', '라', '었', '다', '므로', '지', '자', '거나')):
                name = self.words.get(match[0][:-1], match[0][:-1]) + '이'
            if name == match[0]:
                return name
            return (' ' if match.start() and value[match.start()-1].isdigit() else '') + name

        return self.pattern.sub(render, value)

    def markdown(self, value):
        # Preserve identifiers, link destinations, front matter and literal examples.
        parts = re.split(r'(\A---\n.*?^---\s*$|^[ \t]*(?:```|~~~).*?^[ \t]*(?:```|~~~)[ \t]*$|<!--.*?-->|<[^<>\n]+>|\]\([^\n)]*\)|'
                         r'\{[#.][^}]*\}|`+[^`\n]+`+|https?://\S+)', value, flags=re.M | re.S)
        for i, part in enumerate(parts):
            if i % 2 == 0:
                parts[i] = self.text(part)
            elif re.match(r'^\s*(?:\x60{3}|~~~)(mermaid|text)\s', part):
                parts[i] = self.text(part)
        return ''.join(parts)
