"""Offline English editions from exact, reviewed display-text catalogs.

Translate display text only: identifiers, citations, code and link anchors stay
intact. Missing text or stale page hashes abort the staged build.
"""
from __future__ import annotations

from . import site_config

import hashlib
import html
import json
import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

KOREAN = re.compile(r"[가-힣]")
ATTRIBUTES = {"aria-label", "data-label", "placeholder", "title"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def english_diagram(source: str) -> str:
    """Translate declared labels only; preserve node IDs and graph topology."""
    for match in re.finditer(r'^%% sdd:translations (.+)$', source, re.M):
        translations = json.loads(match[1])
        # Only quoted labels change. IDs and topology remain identical.
        source = re.sub(r'"([^"\n]*)"', lambda m: '"' + translations.get(m[1], m[1]) + '"',
                        source[:match.start()] + source[match.end():])
    labels = {'상속': 'inheritance', '필드 참조': 'field reference', '의존': 'dependency',
              '집합': 'aggregation', '합성': 'composition'}
    for ko, en in labels.items():
        source = source.replace('|' + ko + '|', '|' + en + '|')
    return source.replace(' · virtual 후보"|', ' · virtual candidate"|').replace(
        ' · 예약된 호출, 실행 순서는 정적으로 확인 불가"|',
        ' · dispatched method; execution order not established statically"|')


class DisplayText(HTMLParser):
    def __init__(self, translate, observe=None, *, context_observer=None, publishing=False):
        super().__init__(convert_charrefs=True)
        self.translate = translate
        self.publishing = publishing
        self.observe = observe
        self.context_observer = context_observer
        self.tree = {'raw': '', 'end': '', 'children': [], 'protected': False, 'attrs': []}
        self.stack = [self.tree]

    @property
    def output(self):
        def render(node):
            if isinstance(node, str):
                return html.escape(node, quote=False)
            children = node['children']
            raw = node['raw']
            if node['protected']:
                if node.get('tag') in {'script', 'style'}:
                    return raw + ''.join(children) + node['end']
                if node.get('mermaid'):
                    if any(isinstance(c, dict) for c in children):
                        if self.publishing:
                            raise ValueError("Inline SVG requires a localized rendering")
                        return raw + ''.join(render(c) for c in children) + node['end']
                    return raw + html.escape(english_diagram(''.join(children)), quote=False) + node['end']
                text = ''.join(c for c in children if isinstance(c, str))
                if node.get('listing') and KOREAN.search(text) and all(isinstance(c, str) for c in children):
                    return raw + html.escape(self._listing(text, node), quote=False) + node['end']
                return raw + ''.join(render(c) for c in children) + node['end']
            declared = dict(node['attrs']).get('data-sdd-label-en')
            if declared is not None:
                if (node.get('tag') != 'span' or any(not isinstance(c,str) for c in children)
                        or not declared.strip() or KOREAN.search(declared)):
                    raise ValueError('Invalid scoped diagram label translation')
                source = ''.join(children)
                if self.observe:
                    self.observe(source.strip(),source.strip(),declared.strip())
                # No global catalog unit or source-context cache is involved:
                # the source-bound graph supplies this exact row's English.
                return raw + html.escape(declared,quote=False) + node['end']
            for name, value in node['attrs']:
                if name in ATTRIBUTES and value:
                    if self.context_observer and KOREAN.search(value):
                        attrs = dict(node['attrs'])
                        attrs['data-sdd-evidence'] = json.dumps(node.get('context_evidence', []))
                        attrs['data-sdd-excerpts'] = json.dumps(node.get('context_excerpts', {}))
                        attrs['translation-unit'] = 'attribute:' + name
                        self.context_observer(value.strip(), value.strip(), {}, attrs)
                    translated = self.translate(value)
                    raw = re.sub(rf'((?<![\w-]){name}\s*=\s*)([\"\']).*?\2',
                                 lambda m: m[1] + '"' + html.escape(translated, quote=True) + '"', raw)
            rendered = [render(c) for c in children]
            # Inline elements become opaque placeholders, so translators can move
            # code identifiers and links to natural English sentence positions.
            if any(isinstance(c, str) and KOREAN.search(c) for c in children):
                tokens = {f'{{{{{i}}}}}': value for i, (c, value) in enumerate(zip(children, rendered)) if not isinstance(c, str)}
                text = ''.join(c if isinstance(c, str) else f'{{{{{i}}}}}' for i, c in enumerate(children))
                translated = self.translate(text)
                if sorted(re.findall(r'\{\{\d+\}\}', translated)) != sorted(tokens):
                    raise RuntimeError('English translation changed inline placeholders')
                if self.observe or self.context_observer:
                    def original(child):
                        return child if isinstance(child, str) else ''.join(original(c) for c in child['children'])
                    original_tokens = {f'{{{{{i}}}}}': original(c) for i, c in enumerate(children) if not isinstance(c, str)}
                    visible_tokens = {key: html.unescape(re.sub(r'<[^>]*>', '', value)) for key, value in tokens.items()}
                    resolve = lambda value, values: re.sub(r'\{\{\d+\}\}', lambda m: values[m[0]], value).strip()
                    if self.observe:
                        self.observe(text.strip(), resolve(text, original_tokens), resolve(translated, visible_tokens))
                    if self.context_observer:
                        attrs = dict(node['attrs'])
                        attrs['data-sdd-evidence'] = json.dumps(node.get('context_evidence', []))
                        attrs['data-sdd-excerpts'] = json.dumps(node.get('context_excerpts', {}))
                        self.context_observer(text.strip(), resolve(text, original_tokens), original_tokens, attrs)
                body = html.escape(translated, quote=False)
                body = re.sub(r'\{\{\d+\}\}', lambda m: tokens[m[0]], body)
            else:
                body = ''.join(rendered)
            return raw + body + node['end']
        return [render(self.tree)]

    def _listing(self, text, node):
        """Translate pseudo code written in prose. Highlighted program code never gets here."""
        source = text.strip()
        translated = self.translate(text).strip()
        shape = lambda value: [line[:len(line) - len(line.lstrip())] for line in value.split('\n')]
        if shape(translated) != shape(source):
            raise RuntimeError('English translation changed the lines of a text listing')
        if self.observe:
            self.observe(source, source, translated)
        if self.context_observer:
            attrs = dict(node['attrs'])
            attrs['data-sdd-evidence'] = json.dumps(node.get('context_evidence', []))
            attrs['data-sdd-excerpts'] = json.dumps(node.get('context_excerpts', {}))
            self.context_observer(source, source, {}, attrs)
        return text.replace(source, translated, 1)

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        protected = self.stack[-1]['protected'] or tag in {"pre", "code", "script", "style"}
        protected |= "mermaid" in (values.get("class") or "").split()
        node = {'raw': self.get_starttag_text(), 'end': '', 'children': [], 'protected': protected, 'attrs': attrs, 'tag': tag,
                'listing': tag == 'code' and self.stack[-1].get('tag') == 'pre' and not self.stack[-1].get('mermaid'),
                'mermaid': 'mermaid' in (values.get('class') or '').split()}
        if self.context_observer:
            declared = json.loads(values.get('data-sdd-evidence', '[]'))
            if not isinstance(declared, list):
                raise ValueError('Malformed translation source references')
            refs = self.stack[-1].get('context_evidence', []) + declared
            node['context_evidence'] = []
            for ref in refs:
                if ref not in node['context_evidence']:
                    node['context_evidence'].append(ref)
            declared = json.loads(values.get('data-sdd-excerpts', '{}'))
            if (not isinstance(declared, dict) or any(not isinstance(k, str)
                    or not isinstance(v, list) or not v or any(not isinstance(a, str)
                    or not re.fullmatch(r'#source-[0-9a-f]{16}', a) for a in v)
                    for k, v in declared.items())):
                raise ValueError('Malformed translation excerpt bindings')
            node['context_excerpts'] = {k: list(v) for k, v in self.stack[-1].get('context_excerpts', {}).items()}
            for cite, anchors in declared.items():
                node['context_excerpts'].setdefault(cite, []).extend(
                    a for a in anchors if a not in node['context_excerpts'].get(cite, []))
        self.stack[-1]['children'].append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag):
        if len(self.stack) > 1 and self.stack[-1]['tag'] == tag:
            self.stack.pop()['end'] = f'</{tag}>'

    def handle_data(self, data):
        self.stack[-1]['children'].append(data)

    def handle_comment(self, data):
        self.stack[-1]['children'].append({'raw': f'<!--{data}-->', 'end': '', 'children': [], 'protected': True, 'attrs': []})

    def handle_decl(self, decl):
        self.stack[-1]['children'].append({'raw': f'<!{decl}>', 'end': '', 'children': [], 'protected': True, 'attrs': []})


def display_strings(document: str) -> list[str]:
    """Collect translatable units for authoring a catalog without an LLM service."""
    found = set()
    def collect(value):
        if KOREAN.search(value):
            found.add(value.strip())
        return value
    parser = DisplayText(collect)
    parser.feed(document)
    parser.output
    return sorted(found)


def display_pairs(document: str, catalog: dict[str, str]) -> list[dict[str, str]]:
    """Resolve current display units with the same inline tokens as English output.

    Entries not rendered in this document are never treated as its translations.
    Code identifiers and translated link labels remain visible to contract review.
    """
    found = []
    parser = DisplayText(lambda value: catalog.get(value.strip(), value),
                         lambda key, source, translated: found.append(dict(key=key, source=source, translated=translated)))
    parser.feed(document)
    parser.output
    return found


def source_hash(document: str) -> str:
    return hashlib.sha256(document.encode("utf-8")).hexdigest()


def selector(document: str, rel: str, english: bool, *, bilingual=True) -> str:
    current = "en/" + rel if english else rel
    ko = posixpath.relpath(rel, posixpath.dirname(current) or ".")
    en = posixpath.relpath("en/" + rel, posixpath.dirname(current) or ".")
    links = ""
    for lang, href, label, selected in [('ko', ko, '한국어', not english), ('en', en, 'English', english)]:
        if lang == 'en' and not bilingual:
            links += '<span lang="en" aria-disabled="true">English <small>준비 중</small></span>'
            continue
        active = ' aria-current="true"' if selected else ''
        links += f'<a lang="{lang}" hreflang="{lang}" href="{html.escape(href, quote=True)}"{active}>{label}</a>'
    control = ('<details class="language-selector"><summary aria-label="'
               + ('Choose language' if english else '언어 선택') + '">'
               + ('English' if english else '한국어') + ' ▾</summary><nav>' + links + '</nav></details>')
    alternates = ''.join(f'<link rel="alternate" hreflang="{lang}" href="{html.escape(href, quote=True)}">'
                         for lang, href in [('ko', ko), ('en', en)])
    if not bilingual:
        alternates = ""
    return document.replace('<div class="header-actions">', '<div class="header-actions">' + control, 1).replace('</head>', alternates + '</head>', 1)


def localize_site(cfg, out: Path, *, localized_figures=None) -> None:
    catalog_path = cfg.site.english_catalog
    if not catalog_path:
        return
    if cfg.site.require_approval:
        raise RuntimeError('English translations have no human approval ledger; site.require_approval blocks publication')
    catalog = json.loads((cfg.root / catalog_path).read_text(encoding='utf-8'))
    if catalog.get('schema') != 1 or not isinstance(catalog.get('strings'), dict):
        raise RuntimeError('Invalid English catalog schema')
    strings = catalog['strings']
    def translate(value):
        key = value.strip()
        if not KOREAN.search(key):
            return value
        translated = strings.get(key)
        if not isinstance(translated, str) or not translated.strip() or KOREAN.search(translated):
            raise RuntimeError(f'English translation missing: {key[:160]}')
        return value[:len(value) - len(value.lstrip())] + translated + value[len(value.rstrip()):]

    pages = sorted(out.rglob('*.html'))
    if any(p.relative_to(out).parts[0] == 'en' for p in pages):
        raise RuntimeError('The en/ path is reserved for English editions')
    expected = {p.relative_to(out).as_posix(): source_hash(p.read_text(encoding='utf-8')) for p in pages}
    if catalog.get('pages') != expected:
        raise RuntimeError('English catalog source hashes changed; review translations before publishing')
    english_terms, terms_version = None, None
    terms_path = out / 'assets/glossary.json'
    if terms_path.exists():
        # The in-page term popover reads names and definitions from this file, not from the HTML.
        terms = json.loads(terms_path.read_text(encoding='utf-8'))
        owners = {}
        for item in terms:
            item.update(term=translate(item['term']), definition=translate(item['definition']),
                        names=[translate(name) for name in item['names']])
            for name in item['names']:
                # Two terms with one English name would show the wrong meaning in the English popover.
                other = owners.setdefault(name.casefold(), item['id'])
                if other != item['id']:
                    raise RuntimeError(f'English glossary name is shared by two terms: {name} ({other}, {item["id"]})')
        english_terms = json.dumps(terms, ensure_ascii=False)
        # English pages fetch the translated data under their own hash, like the Korean pages do.
        terms_version = hashlib.sha256(english_terms.encode('utf-8')).hexdigest()[:10]
    for path in pages:
        rel = path.relative_to(out).as_posix()
        original = path.read_text(encoding='utf-8')
        original = re.sub(r'<details class="language-selector">.*?</details>', '', original, count=1, flags=re.S)
        figures = list((localized_figures or {}).get(rel, []))
        markers = {}
        def reserve(match):
            marker = f'<!--sdd-local-figure-{len(markers)}-->'
            if marker in original or len(markers) >= len(figures):
                raise ValueError("Missing localized figure or conflicting marker")
            svg = figures[len(markers)]
            if KOREAN.search(svg) or not svg.startswith("<svg "):
                raise ValueError("Invalid localized figure")
            markers[marker] = '<pre class="mermaid">' + svg + '</pre>'
            return marker
        display = re.sub(r'<pre class="mermaid">\s*<svg\b.*?</pre>', reserve, original, flags=re.S)
        if len(markers) != len(figures):
            raise ValueError("Unmatched localized figures")
        parser = DisplayText(translate, publishing=True)
        parser.feed(display)
        english = ''.join(parser.output).replace('<html lang="ko">', '<html lang="en">', 1)
        for marker, rendered in markers.items():
            if english.count(marker) != 1:
                raise ValueError("Lost localized figure position")
            english = english.replace(marker, rendered)
        # English HTML routes retain their relative structure. Assets and original
        # downloads remain shared with Korean pages, including local Mermaid chunks.
        def shared(match):
            attr, value = match[1], html.unescape(match[2])
            parts = urlsplit(value)
            if parts.scheme or parts.netloc or not parts.path or parts.path.endswith(('.html', '.mmd')):
                return match[0]
            target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), parts.path))
            href = posixpath.relpath(target, posixpath.dirname('en/' + rel))
            if parts.query:
                href += '?' + parts.query
            if parts.fragment:
                href += '#' + parts.fragment
            return f'{attr}="{html.escape(href, quote=True)}"'
        english = re.sub(r'(href|src)="([^"]+)"', shared, english)
        # Standalone, script-free documents also support translated search.
        if re.search(r'<script\b', english, re.I):
            data, body = site_config.read(english, rel)
            data['language'] = 'en'
            for entry in data.get('offlineSearch', []):
                if entry.get('kind') != 'symbol':
                    entry['title'] = translate(entry['title'])
                entry['page'] = translate(entry['page'])
            if 'terms' in data and terms_version:
                data['terms'] = terms_version
            if not urlsplit(data['mermaid']).scheme and not data['mermaid'].startswith('/'):
                data['mermaid'] = '../' + data['mermaid']
            english = site_config.replace(english, body, data)
        english = english.replace('<article>', '<p class="translation-note">English translation · human review pending. Review states below refer to the Korean source.</p><article>', 1)
        dest = out / 'en' / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(selector(english, rel, True), encoding='utf-8', newline='\n')
        path.write_text(selector(original, rel, False), encoding='utf-8', newline='\n')
    search = json.loads((out / 'assets/search.json').read_text(encoding='utf-8'))
    for entry in search:
        if entry.get('kind') != 'symbol':
            entry['title'] = translate(entry['title'])
        entry['page'] = translate(entry['page'])
    dest = out / 'en/assets/search.json'
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(search, ensure_ascii=False), encoding='utf-8')
    if english_terms is not None:
        (out / 'en/assets/glossary.json').write_text(english_terms, encoding='utf-8')
    for source in sorted(out.rglob('*.mmd')):
        dest = out / 'en' / source.relative_to(out)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(english_diagram(source.read_text(encoding='utf-8')), encoding='utf-8', newline='\n')



if __name__ == '__main__':
    from .localization_cli import main
    main()
