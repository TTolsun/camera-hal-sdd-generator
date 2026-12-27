"""Project vocabulary, Korean prose spelling and review candidates."""
import argparse
from collections import Counter
import json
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


def instruction(cfg):
    from .glossary import load
    terms = load(cfg)
    if not terms.english:
        return ''
    pairs = Spelling(terms.terms, forms=terms.forms).words
    return ('\n설명은 한국어로 쓰고 제목·본문·표·그림의 전문 용어는 영어로 통일하세요. '
            '일상어와 코드 식별자는 그대로 두세요. 다음은 전문 의미에 한정한 표기입니다.\n'
            + ', '.join(f'{a} → {b}' for a, b in pairs.items()))


def candidates(root, known):
    """Report unfamiliar source identifiers with sample locations. Never auto-approve."""
    found = {}
    for path in sorted(root.rglob('*')):
        if path.suffix not in {'.h', '.hpp', '.cpp', '.cc', '.c', '.aidl'} or path.is_symlink():
            continue
        for number, line in enumerate(path.read_text('utf8', errors='replace').splitlines(), 1):
            for word in re.findall(r'\b(?:[A-Z][A-Z_0-9]+|[A-Z][a-z0-9]+[A-Z]\w*)\b', line):
                if word.casefold() not in known:
                    item = found.setdefault(word, dict(count=0, file=path.relative_to(root).as_posix(), line=number))
                    item['count'] += 1
    return found


def main():
    from .config import load
    from .glossary import load as vocabulary, prose
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('source', type=Path)
    parser.add_argument('manuscripts', type=Path)
    parser.add_argument('--baseline', type=Path)
    args = parser.parse_args()
    if not args.source.is_dir() or not args.manuscripts.is_dir():
        parser.error('source and manuscripts must be directories')
    glossary = vocabulary(load(args.config))
    known = {n.casefold() for n in glossary.known()}
    previous = json.loads(args.baseline.read_bytes())['candidates'] if args.baseline else {}
    found = candidates(args.source, known)
    spell = Spelling(glossary.terms, glossary.exceptions, glossary.forms)
    pages, mentions = {}, Counter()
    for path in sorted(args.manuscripts.rglob('*.md')):
        raw = path.read_text('utf8')
        mentions.update(sorted(set(re.findall('[A-Za-z_][A-Za-z0-9_]*', raw)) & found.keys()))
        body = re.sub(r'<[^>]+>', ' ', prose(raw))
        hits = Counter(m[0] for m in spell.pattern.finditer(body) if spell.words[m[0]] != m[0])
        if hits:
            pages[path.relative_to(args.manuscripts).as_posix()] = hits
    print(json.dumps(dict(candidates=found, new=sorted(found.keys() - previous.keys()),
                          mentioned=dict(mentions.most_common()), spellings=pages), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
