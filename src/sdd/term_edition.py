"""Compile a spelling edition of an existing, verified bilingual reader release."""
import argparse
from hashlib import sha256
from html import escape, unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil

from . import glossary, site_config
from .config import load
from .prose_edits import InlineCode, ProseTerms, keep_code_suffixes
from .site_build import MANIFEST, digest, verify_site, write_manifest
from .spelling import COMMON, HANGUL, Spelling


def read(path):
    return json.loads(path.read_bytes())


def encode(value):
    return json.dumps(value, ensure_ascii=False).replace('<', r'\u003c')


def catalogs(root, cfg, terms, spell):
    ko, en = [read(p / 'assets/glossary.json') for p in (root, root / 'en')]
    translations = {x['id']: x for x in en}
    if len(translations) != len(en) or len(ko) != len(en) or len({x['id'] for x in ko}) != len(ko):
        raise ValueError('Glossary IDs differ')
    bilingual = {t.term: t.english for t in terms.terms if t.english}
    by_name = {t.term: t for t in terms.terms}
    lookup = {n.casefold(): t for t in terms.terms for n in t.names()}
    for k in ko:
        e = translations[k['id']]
        term = lookup.get(k['term'].casefold())
        if term and k['term'] != term.term and k['term'] in term.names()[1:] and (
                not HANGUL.search(k['term']) and term.kind == 'exact'):
            raise ValueError(f"Published term {k['term']} conflicts with alias of {term.term}")
        if term != lookup.get(e['term'].casefold()) or (not term and k['term'] != e['term']):
            raise ValueError(f"Check translation of {k['term']} / {e['term']}")
        if term:
            k.update(term=term.term, names=term.names())
            e.update(term=term.term, names=list(dict.fromkeys([term.term, *e['names']])))
        if HANGUL.search(k['term']):
            raise ValueError(k['term'])
        k['definition'] = terms.edits.apply(spell.markdown(k['definition']), 'glossary')
        if term and term.english:
            k['definition'] = term.definition
            e['definition'] = term.english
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
        published = {item['term'] for item in items}
        for item in items:
            term = by_name.get(item['term'])
            if term:
                item.update(category=term.category, entry=term.entry,
                            related=[r for r in term.related if r in published])
                if items is en:
                    # Code identifiers are searchable in both languages.
                    aliases = (name for name in term.names() if not HANGUL.search(name))
                    item['names'] = list(dict.fromkeys([*item['names'], *aliases]))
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
    pattern = (r'(?m)^(바로가기|Shortcuts): \[A\]\(#(d\d+-)term-.*\n\n(?:(?:- |  ).*(?:\n|$))+'
               if markdown else r'<p>(바로가기|Shortcuts): <a href="#(d\d+-)?term-.*?</p>\s*<ul>.*?</ul>')
    def render(match):
        prefix = match[2] or ''
        links, rows = {}, []
        en = match[1] == 'Shortcuts'
        keys = {i['term']: i['id'] for i in items}
        browse = glossary.subjects(items, en) if not prefix else ''
        for item in items:
            name = item['term']
            letter = name[0].upper()
            key = prefix + item['id']
            definition = item['definition']
            extra = glossary.connections(item, keys, en, prefix, markdown)
            if markdown:
                links.setdefault(letter, f'[{letter}](#{key})')
                rows.append(f'- <a id="{key}"></a>**{name}**: {definition}{extra}')
            else:
                links.setdefault(letter, f'<a href="#{key}">{letter}</a>')
                rows.append(f'<li><strong id="{key}">{escape(name)}</strong>: {escape(definition)}{extra}</li>')
        jump = match[1] + ': ' + ' · '.join(links.values())
        body = '\n'.join(rows)
        return jump + '\n\n' + body + '\n' if markdown else f'{browse}<p>{jump}</p>\n<ul>\n{body}\n</ul>'
    text = re.sub(r'<details class="term-subjects">.*?</details><!-- subjects-end -->', '', text, flags=re.S)
    result, count = re.subn(pattern, render, text, flags=0 if markdown else re.S)
    if count != 1:
        raise ValueError('Expected one glossary section')
    return result


class Reader(HTMLParser):
    """Project only visible text and labels. Preserve byte spelling of tags and links."""
    def __init__(self, value, spell, search, version, script, prose_blocks=(), labels=None):
        super().__init__(convert_charrefs=False)
        self.spell, self.search, self.version, self.script = spell, search, version, script
        self.block = self.inline = None
        self.tag = None
        self.labels = labels
        self.in_svg = False
        self.label_tag = None
        self.diagram_header = False
        self.role = None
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
        self.inline = None
        self.tag = tag
        if tag in ('svg', 'title'):
            self.role = None
        if tag == 'svg':
            self.in_svg = True
            self.diagram_header = 'data-view' in dict(attrs)
        elif tag == 'path':
            self.diagram_header = False
        if not self.in_svg and tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'a', 'summary', 'title'):
            self.label_tag = tag
        raw = self.get_starttag_text()
        if tag == 'code' and 'hidden' in dict(attrs):
            return
        if tag in ('script', 'style', 'code', 'pre') and not self.block:
            self.block = 'config' if tag == 'script' and dict(attrs).get('id') == 'site-config' else tag
            if tag == 'pre' and 'mermaid' in (dict(attrs).get('class') or '').split():
                self.block = None
        updated = re.sub(r'((?:aria-label|data-label|alt|title)=")([^"]*)"',
                         lambda m: m[1] + self.spell.text(m[2]) + '"', raw)
        if self.labels and tag == 'svg' and self.diagram_header:
            updated = re.sub(r'aria-label="([^"]*)"', lambda m: 'aria-label="' + self.labels.label(m[1]) + '"', updated)
        if self.script is not None:
            updated = re.sub(r'assets/site\.js\?v=\w+', 'assets/site.js?v=' + self.script, updated)
        self.change(raw, updated)

    def handle_endtag(self, tag):
        self.tag = None
        if tag == self.label_tag:
            self.label_tag = None
        if tag == 'svg':
            self.in_svg = False
            self.diagram_header = False
            self.role = None
        if tag == self.block or (tag == 'script' and self.block == 'config'):
            self.block = None

    def handle_data(self, data):
        if self.block == 'code':
            self.inline = self.spell.inline_labels.get(data, data)
            self.change(data, self.inline)
        if self.block == 'config':
            config = json.loads(data)
            if 'offlineSearch' in config:
                config['offlineSearch'] = self.search
            if 'terms' in config and self.version is not None:
                config['terms'] = self.version
            self.change(data, encode(config))
        elif not self.block or (self.block == 'pre' and data.strip() in self.prose_blocks):
            original = data
            if self.inline:
                data = self.spell.after(self.inline, data)
                self.inline = None
            rendered = self.spell.text(data)
            # Some diagrams repeat the first part of the full node title
            # in a separate lane heading. Keep that heading in context.
            if self.tag == 'title' and ' · ' in original:
                self.role = (original.partition(' · ')[0], rendered.partition(' · ')[0])
            if self.tag == 'text' and self.role and original == self.role[0]:
                rendered = self.role[1]
            if self.labels and (self.label_tag or self.in_svg):
                rendered = self.labels.label(rendered)
            self.change(original, rendered)
            self.inline = rendered if self.tag in ('a', 'em', 'strong', 'span') else None


def fit_nodes(html):
    """Wrap long multi-word labels inside a single, fixed-height SVG node."""
    def fit(match):
        rect, text, label = match.groups()
        if not label.isascii() or ' ' not in label or '&' in label:
            return match[0]
        def number(tag, key):
            value = re.search(r' ' + key + r'="([\d.]+)"', tag)
            return float(value[1]) if value else 0
        size, width = number(text, 'font-size'), number(rect, 'width')
        if not size or not width or number(rect, 'height') < 3 * size:
            return match[0]
        limit = (width - 12) / (size * .56)
        if len(label) <= limit:
            return match[0]
        split = min((i for i, c in enumerate(label) if c == ' '), key=lambda i: abs(i-len(label)/2))
        if max(split, len(label)-split-1) > limit:
            return match[0]
        x = number(text, 'x')
        return (f'{rect}{text}<tspan x="{x:g}" dy="-0.6em">{label[:split]} </tspan>'
                f'<tspan x="{x:g}" dy="1.2em">{label[split+1:]}</tspan></text>')
    return re.sub(r'(<rect [^>]+/>)(<text [^>]*text-anchor="middle"[^>]*>)([^<]+)</text>(?=</g>)',
                  fit, html)


def reading_sections(root, items, spell, terms, section_routes=None):
    """Choose a section where the reader actually encounters this term."""
    sections = []
    for path in sorted(root.glob('*.html')):
        if path.stem == 'glossary':
            continue
        article = path.read_text('utf8').partition('<article>')[2].partition('</article>')[0]
        for key, heading, content in re.findall(
                r'<h2 id="([^"]+)">(.*?)</h2>(.*?)(?=<h2 |$)', article, re.S):
            title = unescape(re.sub('<[^>]*>', '', heading))
            plain = unescape(re.sub('<[^>]*>', ' ', content))
            sections.append((path.name + '#' + key, title, plain))
    for item in items:
        if not (item.get('entry') or item.get('related')):
            continue
        target = terms.get(item['term'])
        if target and target.section:
            destination = (section_routes or {}).get(target.section, target.section)
            title = next((label for url, label, _ in sections if url == destination), None)
            if not title:
                raise ValueError(f'Missing glossary section: {target.section}')
            item['section'] = [destination, spell.text(title)]
            continue
        pattern = re.compile(glossary.BEFORE + re.escape(item['term']) + glossary.AFTER, re.I)
        matches = [(bool(pattern.search(title)), len(pattern.findall(body)), url, title)
                   for url, title, body in sections if pattern.search(title) or pattern.search(body)]
        if matches:
            _, _, url, title = max(matches)
            item['section'] = [url, spell.text(title)]


def without_page_terms(text: str) -> str:
    """Drop legacy generated disclosures, including expanded print copies."""
    return re.sub(r'<details (?:open )?class="page-terms">(?:(?!<details\b).)*?</details>\n?',
                  '', text, flags=re.S)


def inline_term_css(published: bytes, current: bytes) -> bytes:
    """Replace only the term rules, preserving the reader's theme."""
    marker = b'/* First-use glossary'
    if marker not in current:
        return published
    block = current[current.index(marker):].split(b'\n\n', 1)[0]
    return re.sub(rb'/\* (?:Glossary terms:|First-use glossary).*?(?=\r?\n\r?\n|\Z)',
                  lambda _: block, published, count=1, flags=re.S)


def refresh_glossary_css(published: bytes, current: bytes) -> bytes:
    """Keep the edition's own palette, including themes appended by export_site."""
    published = inline_term_css(published, current)
    marker = b'/* Term subject navigation */'
    rules = current.split(marker, 1)[1]
    base, _, tail = published.partition(marker)
    # Older readers placed the theme before the glossary. New exports append
    # theme assets after the compact glossary block, separated by a blank line.
    boundary = re.search(rb'\r?\n[ \t]*\r?\n', tail)
    if boundary:
        base = base.rstrip() + b'\n\n' + tail[boundary.end():]
    return base.rstrip() + b'\n' + marker + rules


def reader_text(text, code, prose, *, md=False):
    """Shared final pass for direct exports and reviewed bilingual editions."""
    if prose:
        text = prose.apply(text, html=not md)
        text = prose.diagram_labels(text, html=not md)
    text = code.apply(text, html=not md)
    return keep_code_suffixes(text) if prose and not md else text


def format_export(out, terms):
    """Apply project terms after translation, before downloads and PDF creation."""
    if not (terms.prose_terms or terms.inline_identifiers):
        return
    code = InlineCode(terms.inline_identifiers)
    prose = ProseTerms(terms.prose_terms, full_names=(t.full for t in terms.terms))
    spell = Spelling([])
    search_file = out / 'assets/search.json'
    search = read(search_file)
    if prose.terms:
        for row in search:
            if not row['url'].startswith('glossary.html#'):
                for field in ('title', 'page'):
                    if field in row:
                        row[field] = prose.label(row[field])
        search_file.write_bytes(encode(search).encode())
    for path in out.rglob('*'):
        if path.suffix not in ('.html', '.md') or path.stem == 'glossary':
            continue
        rel = path.relative_to(out)
        if 'assets' in rel.parts:
            continue
        ko = rel.parts[0] != 'en'
        text = path.read_text('utf8')
        md = path.suffix == '.md'
        if ko and prose.terms:
            text = (prose.markdown_labels(text) if md else
                    Reader(text, spell, search, None, None, labels=prose).result)
        path.write_bytes(reader_text(text, code, prose if ko else None, md=md).encode())


def compile_edition(source, output, cfg, *, section_routes=None):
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
    code = InlineCode(terms.inline_identifiers)
    prose = ProseTerms(terms.prose_terms, full_names=(term.full for term in terms.terms))
    catalogs_by_language = catalogs(source, cfg, terms, spell)
    if output.resolve().is_relative_to(source.resolve()) or output.exists():
        raise ValueError('Use a fresh sibling output directory')
    if any(path.is_symlink() for path in source.rglob('*')):
        raise ValueError('Symbolic links are not reader assets')
    shutil.copytree(source, output)
    js = output / 'assets/site.js'
    js.write_bytes(site_config.viewer_script())
    css = output / 'assets/reading.css'
    current_css = (Path(__file__).with_name('site_assets') / 'reading.css').read_bytes()
    css.write_bytes(refresh_glossary_css(css.read_bytes(), current_css))
    css_version = digest(css)[:10]
    for lang, items in zip(('', 'en'), catalogs_by_language):
        root = output / lang
        converter = Spelling([]) if lang else spell
        reading_sections(root, items, converter, {t.term: t for t in terms.terms}, section_routes)
        if not lang:
            for item in items:
                if item.get('section'):
                    item['section'][1] = prose.label(item['section'][1])
        data = root / 'assets/glossary.json'
        originals = {x['id']: x['definition'] for x in read(data)}
        headings = {x['term']: i['term'] for x in read(data) for i in items
                    if i['id'] == x['id'] and i['term'] != x['term']}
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
                if not lang:
                    item[field] = prose.label(item[field])
            search.append(item)
        search.extend(dict(title=i['term'], page='Glossary' if lang else '용어집',
                           url='glossary.html#' + i['id'], aliases=i['names'][1:]) for i in items)
        search_file.write_bytes(encode(search).encode())
        prose_blocks = {block.strip() for page in root.glob('*.md')
                        for block in re.findall(r'^\x60{3}text\n(.*?)^\x60{3}', page.read_text('utf8'), re.S | re.M)
                        if HANGUL.search(block)}
        for path in [*root.glob('*.*'), *(root / 'download').rglob('*')]:
            if path.suffix not in ('.md', '.html'):
                continue
            md = path.suffix == '.md'
            text = path.read_text('utf8')
            for old, new in headings.items():
                text = text.replace('**' + old + '**:', '**' + new + '**:') if md else text.replace(
                    '<strong>' + escape(old) + '</strong>:', '<strong>' + escape(new) + '</strong>:')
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
                if not lang:
                    text = prose.markdown_labels(text)
            else:
                text = without_page_terms(text)
                text = re.sub(r'assets/reading\.css\?v=\w+', 'assets/reading.css?v=' + css_version, text)
                text = Reader(text, converter, search, digest(data)[:10], digest(js)[:10], prose_blocks,
                              labels=None if lang else prose).result
                if not lang:
                    text = fit_nodes(text)
            if path.stem in ('glossary', 'full'):
                text = index_block(text, items, md)
            if not lang:
                text = terms.edits.apply(text, path.stem, html=not md)
            if path.stem != 'glossary':
                text = reader_text(text, code, None if lang else prose, md=md)
            path.write_bytes(text.encode())
    manifest['inputs']['terminology'] = dict(parent=manifest['build_id'], common=digest(COMMON),
                                             project=digest(glossary.glossary_file(cfg)))
    if terms.edits.path:
        manifest['inputs']['terminology']['reviewed_prose'] = digest(terms.edits.path)
    for module in ('prose_edits.py', 'term_edition.py', 'terminology.py', 'spelling.py', 'glossary.py'):
        manifest['engine'][module] = digest(Path(__file__).with_name(module))
    if cfg.site.reader_checks is not None or 'reader_checks' in manifest['inputs']:
        from .reader_checks import check_edition
        from .site_paths import owned_path
        if cfg.site.reader_checks is None:
            raise ValueError("Missing reader checks for the source edition")
        check_edition(output, owned_path(cfg.root, cfg.site.reader_checks), manifest)
    write_manifest(output, manifest, manifest['outputs'])
    return verify_site(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'output', 'config'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(compile_edition(args.source, args.output, load(args.config)))
