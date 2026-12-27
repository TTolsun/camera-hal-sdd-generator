"""Bounded reading context and immutable definition/declaration pairs for contract review."""
import hashlib
import os
from functools import lru_cache
from itertools import chain
from pathlib import PurePosixPath
import re
import subprocess


_FENCE = re.compile(r'(?ms)^ {0,3}(?P<mark>\x60{3,}|~{3,})(?P<lang>[^\n]*)\n.*?^ {0,3}(?P=mark)[ \t]*$')
_HEADING = re.compile(r'^#{1,6}\s', re.M)
_LIST = re.compile(r'^\s*\d+[.)]\s')
_FIGURE = re.compile(r'그림|도해|다이어그램|\b(?:figure|diagram)\b', re.I)


def _plain(text):
    return ' '.join(text.replace('\x60', '').split())


def _blocks(body):
    """Keep fenced examples out of the paragraph and numbered-list index."""
    blocks = []

    def prose(start, end):
        for item in re.compile(r'(?m)^[^\n]+').finditer(body, start, end):
            line = item.group().strip()
            if not line:
                continue
            if _HEADING.match(line):
                kind = 'heading'
            elif _LIST.match(line):
                kind = 'step'
            elif line.startswith(('<', '|', '{:', '![', '---')):
                kind = 'boundary'
            else:
                kind = 'paragraph'
            if (kind == 'paragraph' and blocks and blocks[-1][0] == kind
                    and item.start() == blocks[-1][2] + 1):
                blocks[-1] = (kind, blocks[-1][1], item.end())
            else:
                blocks.append((kind, item.start(), item.end()))

    start = 0
    for fence in _FENCE.finditer(body):
        prose(start, fence.start())
        kind = 'figure' if fence['lang'].strip().lower() == 'mermaid' else 'boundary'
        blocks.append((kind, fence.start(), fence.end()))
        start = fence.end()
    prose(start, len(body))
    return [(kind, body[lo:hi]) for kind, lo, hi in blocks]


def _related(text, candidate):
    if candidate.startswith(('근거 원문:', 'Sources:', 'Source:')):
        return False
    if re.search(r'경우|하면|때만|먼저|단,|다만|이때|따라서|이후|그러나|여기서|'
                 r'\b(?:if|when|unless|before|after|only|otherwise|however)\b', candidate, re.I):
        return True
    names = set(re.findall(r'\b[A-Za-z_]\w*[A-Z_][a-zA-Z_]*|\b[A-Z][a-zA-Z_]{3,}', text))
    return any(name in candidate for name in names)


def _nearby(blocks, text):
    needle = _plain(text)
    if not needle:
        return
    matches = [i for i, (kind, block) in enumerate(blocks)
               if kind in ('paragraph', 'step') and needle in _plain(block)]
    if len(matches) != 1:
        return
    i, = matches
    kind, block = blocks[i]
    # A claim may quote just one line from a compact Markdown list. Keep the
    # surrounding conditions without treating unordered items as ordered steps.
    if kind == 'paragraph' and len(block) <= 1200 and needle != _plain(block):
        lines = block.splitlines()
        marker = re.match(r'^ {0,3}[-+*](?=\s)', lines[0])
        if marker and len(lines) > 1 and all(
                line.startswith(marker[0]) and line[len(marker[0]):].startswith((' ', '\t'))
                for line in lines[1:]):
            yield 'bullet_list', block
    if kind == 'step':
        first = i
        while first and blocks[first - 1][0] == 'step':
            first -= 1
        if first < i:
            prior = '\n'.join(row[1] for row in blocks[first:i])
            if len(prior) <= 1200:
                yield 'prior_steps', prior
    for j in (i - 1, i + 1):
        if 0 <= j < len(blocks) and blocks[j][0] == 'paragraph' and (
                len(blocks[j][1]) <= 600 and _related(text, blocks[j][1])):
            yield blocks[j]
    # A forward reference may introduce a figure in the next subsection.
    if _FIGURE.search(block):
        direction = -1 if re.search(r'위(?:의)?\s*(?:그림|도해)|\babove\b', block, re.I) else 1
        headings = 0
        for offset in range(1, 7):
            j = i + direction * offset
            if not 0 <= j < len(blocks):
                break
            candidate = blocks[j]
            if candidate[0] == 'heading':
                headings += 1
                if headings > 1 or candidate[1].startswith(('## ', '# ')):
                    break
            if candidate[0] == 'figure':
                if len(candidate[1]) <= 4500:
                    yield candidate
                break


def _blob(root, revision, path):
    if (not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', revision or '')
            or not root.is_dir() or not path or path.startswith('/') or ':' in path
            or '\\' in path or '..' in PurePosixPath(path).parts):
        return []
    # No filesystem fallback: another checkout or an edited header is not evidence.
    result = subprocess.run(['git', '--no-replace-objects', '-C', str(root),
                             'cat-file', 'blob', revision + ':' + path],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15,
                            env={**os.environ, 'GIT_NO_LAZY_FETCH': '1'})
    return [] if result.returncode else result.stdout.decode('utf8', 'replace').splitlines()


def _supplements(claim, sources, symbols, read):
    for sid in list(claim['evidence']):
        row = sources[sid]
        if row.get('kind') == 'analysis-definition':
            continue
        start = row['line'] - 1
        for symbol in symbols.get(row['file'], ()):
            name = symbol.name
            if not name.isidentifier() or not re.search(r'(?<![A-Za-z0-9_])' + re.escape(name) + r'(?![A-Za-z0-9_])', claim['text']):
                continue
            at = symbol.def_loc.line - 1
            if start < 0 or not 0 <= at < start + len(row['text'].splitlines()) or start - at > 48:
                continue
            lines = read(row['file'])
            if not lines or at >= len(lines) or not re.search(r'\b' + re.escape(name) + r'\s*\(', lines[at]):
                continue
            if row['text'].rstrip('\n') not in '\n'.join(lines[start:start + len(row['text'].splitlines())]):
                continue
            if at < start:
                prefix = '\n'.join(lines[at:start])
                if re.search(r'^\}', prefix, re.M):
                    continue
                if len(prefix) <= 1800 and re.search(r'\b(?:return|break|throw)\b', prefix):
                    yield 'guard', row['file'], at + 1, prefix
            loc = symbol.loc
            if not loc or not loc.file.lower().endswith(('.h', '.hh', '.hpp', '.hxx')) or loc.line < 1:
                continue
            header = read(loc.file)
            snippet = '\n'.join(header[loc.line - 1:loc.line + 9])
            declaration, end, _ = snippet.partition(';')
            if (end and len(declaration) <= 900 and '{' not in declaration
                    and re.search(r'\b' + re.escape(name) + r'\s*\(', declaration.split('\n')[0])):
                yield 'declaration', loc.file, loc.line, declaration + end


def enrich(claims, sources, documents, model, root):
    """Only add source quotes to evidence. Prose and diagrams stay non-authoritative."""

    @lru_cache(None)
    def read(path):
        return _blob(root, model.meta.get('source_commit'), path)

    symbols = {}
    methods = (m for cls in model.classes.values() for m in cls.methods)
    for symbol in chain(methods, model.functions.values()):
        if symbol.def_loc:
            symbols.setdefault(symbol.def_loc.file, []).append(symbol)
    blocks = {name: _blocks(body) for name, body in documents.items()}
    notes = {}
    for claim in claims.values():
        if claim.get('evidence_domain') == 'analysis-representation':
            continue
        for kind, path, line, excerpt in _supplements(claim, sources, symbols, read):
            digest = hashlib.sha256(excerpt.encode()).hexdigest()
            sid = f'@{kind}/{path}:{line}/{digest[:12]}'
            if sid in sources and sources[sid]['text'] != excerpt:
                raise ValueError('Conflicting source context ID')
            if sid not in claim['evidence']:
                sources[sid] = dict(file=path, line=line, text=excerpt, sha256=digest)
                claim['evidence'].append(sid)
        origin = claims.get(claim.get('translation_of'), claim)
        name = origin['document']
        for kind, text in _nearby(blocks.get(name, []), origin['text']):
            digest = hashlib.sha256(text.encode()).hexdigest()[:16]
            ref = f'{name}:{kind}:{digest}'
            notes[ref] = dict(document=name, kind=kind, text=text)
            refs = claim.setdefault('reading_context', [])
            if ref not in refs:
                refs.append(ref)
    return notes
