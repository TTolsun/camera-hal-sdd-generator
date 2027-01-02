"""Apply paired, exact editorial changes to a verified bilingual reader build."""

import argparse
from html import escape, unescape
import json
from pathlib import Path
import re
import shutil

from sdd.site_build import MANIFEST, digest, verify_site, write_manifest

EDITS = Path(__file__).with_name("topic-edits.json")


def markdown(text):
    text = re.sub(r'</?strong>', '**', text)
    return unescape(re.sub(r'<[^>]+>', '', re.sub(r'</?code>', '`', text)))


def inline(text):
    rendered = re.sub(r'`([^`]+)`', r'<code>\1</code>', escape(text, quote=False))
    rendered = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', rendered)
    rendered = rendered.replace('\n\n', '</p>\n<p>')
    return re.sub(r'(<code>[^<]+</code>[가-힣]+)', r'<span class="code-unit">\1</span>', rendered)


def once(text, before, after, file):
    if text.count(before) != 1:
        raise ValueError(f"Recheck source in {file}: {before[:80]}")
    return text.replace(before, after, 1)


def table_text(rows, md, source=False):
    if md:
        lines = ['| ' + ' | '.join(row) + ' |' for row in rows]
        return '\n'.join([lines[0], '|---|---|---|' if source else '| --- | --- | --- |', *lines[1:]])
    labels = ''.join(f'<th>{escape(label)}</th>\n' for label in rows[0])
    body = ''
    for row in rows[1:]:
        cells = ''.join(f'<td data-label="{escape(label)}">{inline(value)}</td>\n'
                        for label, value in zip(rows[0], row, strict=True))
        body += '<tr>\n' + cells + '</tr>\n'
    return '\n<thead>\n<tr>\n' + labels + '</tr>\n</thead>\n<tbody>\n' + body + '</tbody>\n'


def build(source, out, public_url, edits_file=EDITS):
    verify_site(source)
    data = json.loads(edits_file.read_bytes())
    manifest = json.loads((source / MANIFEST).read_bytes())
    if any(path.is_symlink() for path in source.rglob('*')):
        raise ValueError('Use a standalone site without symlinks')
    if out.exists() or out.resolve().is_relative_to(source.resolve()):
        raise ValueError('Use a fresh sibling directory')
    shutil.copytree(source, out)
    for lang in ('ko', 'en'):
        prefix = '' if lang == 'ko' else 'en/'
        base = out / prefix
        for chapter, edits in data['chapters'].items():
            name = Path(chapter)
            files = [name, Path('download/pages') / name, Path('download/full.html')]
            files += [f.with_suffix('.md') for f in files if (base / f.with_suffix('.md')).is_file()]
            for file in files:
                path = base / file
                if path.relative_to(out).as_posix() not in manifest['outputs']:
                    raise ValueError(f'Untracked reader file: {path}')
                text = path.read_text('utf8')
                md = file.suffix == '.md'
                for edit in edits:
                    if 'labels' in edit:
                        # Check visible labels, accessible titles and diagram source together.
                        label = edit['labels'][lang]
                        if label is None:
                            continue
                        old, new, html_count, md_count = label
                        if edit.get('cell'):
                            wrap = '| {} |' if md else '>{}</td>'
                            old, new = wrap.format(old), wrap.format(new)
                        if text.count(old) != (md_count if md else html_count):
                            raise ValueError(f'Recheck label in {file}: {old}')
                        text = text.replace(old, new)
                        continue
                    old, new = edit[lang]
                    if edit.get('keep_link'):
                        # Retain the edition-specific destination in web, print and Markdown.
                        if md:
                            old = markdown(old)
                            if 'download' in file.parts and old not in text:
                                old = old.replace('_', r'\_')
                            suffix = ' · ['
                        else:
                            old, new = '<p>' + old, '<p>' + inline(new)
                            suffix = ' · <a '
                        text = once(text, old + suffix, new + suffix, file)
                        continue
                    if md:
                        old = markdown(old)
                        if 'download' in file.parts and old not in text:
                            old = edit.get('download_source', {}).get(lang, old.replace('_', r'\_'))
                    else:
                        old, new = '<p>' + old + '</p>', inline(new)
                    if 'see' in edit:
                        dest, key, ko, en = edit['see']
                        title = ko if lang == 'ko' else en
                        target = (base / dest).read_text('utf8')
                        if f'id="{key}"' not in target:
                            raise ValueError(f'Missing destination {dest}#{key}')
                        url = dest + '#' + key
                        if file.parent == Path('download'):
                            whole = (base / 'download/full.html').read_text('utf8')
                            marker = f'id="d1-{key}"'
                            single = (base / 'download/pages' / dest).read_text('utf8')
                            if marker not in single:
                                raise ValueError(marker)
                            title_id = re.search(r'<h1[^>]*>(.*?)</h1>', target)[1]
                            block = next(s for s in whole.split('<section class="full-page"')[1:]
                                         if f'>{title_id}</h1>' in s)
                            anchor = re.search(r'id="(d\d+-' + re.escape(key) + ')"', block)[1]
                            url = '#' + anchor
                            if md and f'id="{anchor}"' not in text:
                                label = re.search(r'<h2 id="' + re.escape(key) + '">(.*?)</h2>', target)[1]
                                head = '## ' + markdown(label)
                                text = once(text, '\n' + head + '\n',
                                            f'\n## <a id="{anchor}"></a>' + markdown(label) + '\n', file)
                        elif file.parent == Path('download/pages'):
                            url = (public_url.rstrip('/') + '/' + prefix if md else '../../') + url
                        elif md:
                            url = url.replace('.html#', '.md#')
                        link = f'[{title}]({url})' if md else f'<a href="{escape(url)}">{escape(title)}</a>'
                        new += ' · ' + link
                    if not md and new:
                        new = '<p>' + new + '</p>'
                    if new:
                        text = once(text, old, new, file)
                    else:
                        text = once(text, old + ('\n\n' if md else '\n'), '', file)
                if 'table' in data and chapter == 'buffer-planes-import-vendors.html':
                    before, after = data['table'][lang]
                    if md:
                        rows = [[markdown(c) for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', r)]
                                for r in re.findall(r'<tr>(.*?)</tr>', before, re.S)]
                        if lang == 'ko':
                            rows[0][2] = '앱의 책임'
                        before = table_text(rows, True, file.parent == Path('.'))
                    text = once(text, before, table_text(after, md, file.parent == Path('.')), file)
                path.write_bytes(text.encode())
    section = 'chapter_summary' if edits_file == EDITS else edits_file.stem
    manifest['inputs'][section] = dict(parent=manifest['build_id'], edits=digest(edits_file),
                                                 compiler=digest(Path(__file__)))
    order = list(manifest['outputs'])
    write_manifest(out, manifest, order)
    manifest['outputs'] = {k: manifest['outputs'][k] for k in order}
    (out / MANIFEST).write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode())
    return verify_site(out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--public-url', default='https://ttolsun.github.io/libcamera-sdd/')
    parser.add_argument('--edits', default=EDITS.name, choices=[
        EDITS.name, 'reader-seven.json', 'first-read.json', 'whole-book.json', 'reader-goals.json'])
    args = parser.parse_args()
    print(build(args.source, args.out, args.public_url, EDITS.with_name(args.edits)))
