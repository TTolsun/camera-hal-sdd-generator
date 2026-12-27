"""Compile a spelling edition of an existing, verified bilingual reader release."""
import argparse
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil

from . import glossary
from .config import load
from .site_build import MANIFEST, digest, verify_site, write_manifest
from .spelling import COMMON, HANGUL, Spelling
from .validation_stage import load_yaml


def read(path):
    return json.loads(path.read_bytes())


def encode(value):
    return json.dumps(value, ensure_ascii=False).replace('<', r'\u003c')


def catalogs(root, cfg, terms, spell):
    ko, en = [read(p / 'assets/glossary.json') for p in (root, root / 'en')]
    translations = {x['id']: x for x in en}
    if len(translations) != len(en) or len(ko) != len(en) or len({x['id'] for x in ko}) != len(ko):
        raise ValueError('Glossary IDs differ')
    bilingual = {row['term']: row['english'] for path in (COMMON, glossary.glossary_file(cfg))
                 for row in load_yaml(path)['terms'] if row.get('english')}
    by_name = {t.term: t for t in terms.terms}
    for k in ko:
        e = translations[k['id']]
        title = spell.text(k['term'])
        if title != e['term'] or HANGUL.search(title):
            raise ValueError(f"Check translation of {k['term']}: {title} / {e['term']}")
        if title in by_name:
            term = by_name[title]
            k['names'] = term.names()
            e['names'] = [n for n in e['names'] if n not in by_name or n == title]
        k.update(term=title, definition=spell.text(k['definition']))
        if title in bilingual:
            k['definition'] = by_name[title].definition
            e['definition'] = bilingual[title]
    seen = {x['term'] for x in ko}
    for name, definition in bilingual.items():
        if name in seen:
            continue
        term = by_name[name]
        key = glossary.anchor(term)
        ko.append(dict(id=key, term=name, names=term.names(), definition=term.definition))
        en.append(dict(id=key, term=name, names=[name], definition=definition))
    for items in (ko, en):
        owners = {}
        for item in items:
            if not re.fullmatch(r'term-[\w-]+', item['id']):
                raise ValueError(item['id'])
            for name in item['names']:
                if owners.setdefault(name.casefold(), item['id']) != item['id']:
                    raise ValueError(f'Ambiguous term {name}')
        if len({x['id'] for x in items}) != len(items):
            raise ValueError('Conflicting anchors')
        items.sort(key=lambda i: i['term'].casefold())
    return ko, en


def index_block(text, items, markdown):
    pattern = (r'(?m)^(바로가기|Shortcuts): \[A\]\(#(d\d+-)term-.*\n\n(?:- .*(?:\n|$))+'
               if markdown else r'<p>(바로가기|Shortcuts): <a href="#(d\d+-)?term-.*?</p>\s*<ul>.*?</ul>')
    def render(match):
        prefix = match[2] or ''
        links, rows = {}, []
        for item in items:
            name = item['term']
            letter = name[0].upper()
            key = prefix + item['id']
            definition = item['definition']
            if markdown:
                links.setdefault(letter, f'[{letter}](#{key})')
                rows.append(f'- <a id="{key}"></a>**{name}**: {definition}')
            else:
                links.setdefault(letter, f'<a href="#{key}">{letter}</a>')
                rows.append(f'<li><strong id="{key}">{escape(name)}</strong>: {escape(definition)}</li>')
        jump = match[1] + ': ' + ' · '.join(links.values())
        body = '\n'.join(rows)
        return jump + '\n\n' + body + '\n' if markdown else f'<p>{jump}</p>\n<ul>\n{body}\n</ul>'
    result, count = re.subn(pattern, render, text, flags=0 if markdown else re.S)
    if count != 1:
        raise ValueError('Expected one glossary section')
    return result


class Reader(HTMLParser):
    """Project only visible text and labels. Preserve byte spelling of tags and links."""
    def __init__(self, value, spell, search, version, script, prose_blocks=()):
        super().__init__(convert_charrefs=False)
        self.spell, self.search, self.version, self.script = spell, search, version, script
        self.block = None
        self.prose_blocks = prose_blocks
        self.changes = []
        self.offsets = [0] + [m.end() for m in re.finditer('\n', value)]
        self.feed(value)
        self.close()
        pieces, start = [], 0
        for offset, original, new in self.changes:
            assert value[offset:offset + len(original)] == original
            pieces.extend([value[start:offset], new])
            start = offset + len(original)
        self.result = ''.join(pieces) + value[start:]

    def change(self, old, new):
        if old != new:
            line, col = self.getpos()
            self.changes.append((self.offsets[line-1] + col, old, new))

    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        if tag == 'code' and 'hidden' in dict(attrs):
            return
        if tag in ('script', 'style', 'code', 'pre') and not self.block:
            self.block = 'config' if tag == 'script' and dict(attrs).get('id') == 'site-config' else tag
            if tag == 'pre' and 'mermaid' in (dict(attrs).get('class') or '').split():
                self.block = None
        updated = re.sub(r'((?:aria-label|data-label|alt|title)=")([^"]*)"',
                         lambda m: m[1] + self.spell.text(m[2]) + '"', raw)
        self.change(raw, re.sub(r'assets/site\.js\?v=\w+', 'assets/site.js?v=' + self.script, updated))

    def handle_endtag(self, tag):
        if tag == self.block or (tag == 'script' and self.block == 'config'):
            self.block = None

    def handle_data(self, data):
        if self.block == 'config':
            config = json.loads(data)
            if 'offlineSearch' in config:
                config['offlineSearch'] = self.search
            if 'terms' in config:
                config['terms'] = self.version
            self.change(data, encode(config))
        elif not self.block or (self.block == 'pre' and data.strip() in self.prose_blocks):
            self.change(data, self.spell.text(data))


def compile_edition(source, output, cfg):
    verify_site(source)
    manifest = read(source / MANIFEST)
    payload = {k: v for k, v in manifest.items() if k != 'build_id'}
    if sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest() != manifest['build_id']:
        raise ValueError('Invalid source build ID')
    owned = {p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file()}
    if owned != set(manifest['outputs']) | {MANIFEST}:
        raise ValueError('Use a standalone reader build with no unmanaged files')
    terms = glossary.load(cfg)
    if not terms.english:
        raise ValueError('Enable english_terms')
    spell = Spelling(terms.terms, terms.exceptions, terms.forms)
    catalogs_by_language = catalogs(source, cfg, terms, spell)
    if output.resolve().is_relative_to(source.resolve()) or output.exists():
        raise ValueError('Use a fresh sibling output directory')
    if any(path.is_symlink() for path in source.rglob('*')):
        raise ValueError('Symbolic links are not reader assets')
    shutil.copytree(source, output)
    js = output / 'assets/site.js'
    shutil.copyfile(Path(__file__).with_name('site_assets') / 'site.js', js)
    for lang, items in zip(('', 'en'), catalogs_by_language):
        root = output / lang
        converter = Spelling([]) if lang else spell
        data = root / 'assets/glossary.json'
        originals = {x['id']: x['definition'] for x in read(data)}
        corrections = [(originals[i['id']], i['definition']) for i in items
                       if i['id'] in originals and converter.text(originals[i['id']]) != i['definition']]
        # Korean aliases are for search, not for underlining ordinary Korean words.
        popup = [dict(item, names=[n for n in item['names'] if not HANGUL.search(n)]) for item in items]
        data.write_bytes(encode(popup).encode())
        search_file = root / 'assets/search.json'
        search = []
        for item in read(search_file):
            if item['url'].startswith('glossary.html#term-'):
                continue
            for field in ('title', 'page'):
                item[field] = converter.text(item[field])
            search.append(item)
        search.extend(dict(title=i['term'], page='Glossary' if lang else '용어집',
                           url='glossary.html#' + i['id'], aliases=i['names'][1:]) for i in items)
        search_file.write_bytes(encode(search).encode())
        prose_blocks = {block.strip() for page in root.glob('*.md')
                        for block in re.findall(r'^\x60{3}text\n(.*?)^\x60{3}', page.read_text('utf8'), re.S | re.M)}
        for path in [*root.glob('*.*'), *(root / 'download').rglob('*')]:
            if path.suffix not in ('.md', '.html'):
                continue
            md = path.suffix == '.md'
            text = path.read_text('utf8')
            for old, new in corrections:
                if md:
                    text = text.replace('**: ' + old, '**: ' + new)
                else:
                    text = text.replace('</strong>: ' + escape(old) + '</li>',
                                        '</strong>: ' + escape(new) + '</li>')
            if md:
                if 'download' in path.relative_to(root).parts:
                    for block in prose_blocks:
                        text = text.replace('\n' + block + '\n', '\n' + converter.text(block) + '\n')
                text = converter.markdown(text)
            else:
                text = Reader(text, converter, search, digest(data)[:10], digest(js)[:10], prose_blocks).result
            if path.stem in ('glossary', 'full'):
                text = index_block(text, items, md)
            path.write_bytes(text.encode())
    manifest['inputs']['terminology'] = dict(parent=manifest['build_id'], common=digest(COMMON),
                                             project=digest(glossary.glossary_file(cfg)))
    for module in ('term_edition.py', 'terminology.py', 'spelling.py', 'glossary.py'):
        manifest['engine'][module] = digest(Path(__file__).with_name(module))
    write_manifest(output, manifest, manifest['outputs'])
    return verify_site(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'output', 'config'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(compile_edition(args.source, args.output, load(args.config)))
