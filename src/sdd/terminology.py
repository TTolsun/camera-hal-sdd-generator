"""Project vocabulary, Korean prose spelling and review candidates."""
import argparse
from collections import Counter
from itertools import zip_longest
import json
from pathlib import Path
import re

from .spelling import Spelling


def instruction(cfg):
    from .glossary import load
    if not hasattr(cfg, 'paths'):  # Standalone prompt previews have no project.
        return ''
    terms = load(cfg)
    if not terms.english:
        return ''
    pairs = Spelling(terms.terms, forms=terms.forms).words
    return ('\n설명은 한국어로 쓰고 제목·본문·표·그림의 전문 용어는 영어로 통일하세요. '
            '일반 전문 용어는 Title Case, 약어는 대문자, 코드 식별자와 고유명사는 공식 표기를 쓰세요. '
            '영어 용어를 넣은 뒤 문장을 다시 읽고, 누가 무엇을 하는지 한국어 서술어로 풀어 쓰세요. '
            '영어 명사에 한국어 접미사를 붙이지 말고 일반 설명은 자연스러운 한국어로 풀어 쓰세요. 메뉴·제목·본문에서 같은 뜻의 일반 명사는 프로젝트가 정한 한국어 표기로 통일하고, 같은 뜻의 영어와 한국어를 번갈아 쓰지 마세요. 공식 코드 이름과 상태값은 보존하세요. '
            '예를 들어 “완료 신호 발신 시점 확인”은 “언제 완료 신호를 보내는지 확인하세요”로 씁니다. 약어의 정식 명칭은 통째로 유지하세요. '
            '긴 문장을 나눌 때 조건과 예외, 실패한 뒤의 상태를 해당 동작 바로 옆에 두세요. '
            '조사는 한국어 발음에 맞추세요. 일상어와 코드 식별자는 그대로 두세요. 다음은 전문 의미에 한정한 표기입니다.\n'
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
    pages, mentions, particles = {}, Counter(), {}
    pending = {}
    # Use the same renderer for diagrams, headings and prose. Code, Markdown
    # destinations and the English edition are outside the Korean display rules.
    if glossary.english:
        from .term_edition import Reader
        for path in sorted(args.manuscripts.rglob('*')):
            rel = path.relative_to(args.manuscripts)
            if 'en' in rel.parts or path.suffix not in ('.md', '.html', '.mmd'):
                continue
            raw = path.read_text('utf8')
            if path.suffix == '.html':
                content = re.sub(r'<script\b.*?</script>', lambda m: '\n' * m[0].count('\n'), raw, flags=re.S)
                rendered = Reader(content, spell, [], '', '').result
                # Asset version changes are unrelated to typography.
                content = re.sub(r'assets/site\.js\?v=\w+', 'assets/site.js?v=', content)
            else:
                content = raw
                rendered = spell.markdown(raw) if path.suffix == '.md' else spell.mermaid(raw)
            if path.suffix != '.mmd':
                rendered = glossary.edits.apply(rendered, path.stem, html=path.suffix == '.html')
            if rendered != content:
                pending[rel.as_posix()] = [n for n, pair in enumerate(zip_longest(
                    content.splitlines(), rendered.splitlines()), 1) if pair[0] != pair[1]]
    missing_readings = [t.term for t in glossary.terms if not t.pronunciation]
    for path in sorted(args.manuscripts.rglob('*.md')):
        if 'en' in path.relative_to(args.manuscripts).parts:
            continue
        raw = path.read_text('utf8')
        mentions.update(sorted(set(re.findall('[A-Za-z_][A-Za-z0-9_]*', raw)) & found.keys()))
        body = re.sub(r'<[^>]+>', ' ', prose(raw))
        hits = Counter(m[0] for m in spell.pattern.finditer(body) if spell.words[m[0]] != m[0])
        wrong = Counter(m[0] for m in spell.inflected.finditer(body) if spell.after(m[1], m[2]) != m[2])
        if wrong:
            particles[path.relative_to(args.manuscripts).as_posix()] = wrong
        if hits:
            pages[path.relative_to(args.manuscripts).as_posix()] = hits
    print(json.dumps(dict(candidates=found, new=sorted(found.keys() - previous.keys()),
                          mentioned=dict(mentions.most_common()), spellings=pages,
                          particles=particles, pending_lines=pending, missing_readings=missing_readings), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
