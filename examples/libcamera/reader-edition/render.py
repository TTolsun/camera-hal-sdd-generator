"""Build the task-based edition from paired prose and selected, verified figures."""
import argparse
from html import escape
import tempfile
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

from sdd.chapter_lifecycle import apply_bookmarks, next_review, reconcile
from sdd.config import load
from sdd.full_document import publish
from sdd.editorial_titles import inventory
from sdd.export_site import _render_site, export_site
from sdd.figure_style import ACCENT, LINE, MUTED, _wrap
from sdd.process_views import render_view
from sdd import reading_paths
from sdd.reader_checks import check_edition
from sdd.site_build import MANIFEST, digest, verify_site, write_manifest
from sdd.site_localization import source_hash
from sdd.term_edition import compile_edition

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8', newline='\n')


def timeline(figure, language):
    """Build both localized drawings from the same sequence of handoffs."""
    lang = ('ko', 'en').index(language)
    graph, rows = ['flowchart TB'], []
    for i, step in enumerate(figure['steps'], 1):
        phase, label, detail = (step[key][lang] for key in ('phase', 'label', 'detail'))
        caption = ' · '.join((phase, label, detail)).replace('"', '#quot;')
        graph.append(f'  v{i}["{caption}"]')
        refs = f'v{i}'
        if i > 1:
            graph.append(f'  v{i-1} --> v{i}')
            refs += f' v{i-1}>v{i}'
        rows.append(dict(phase=phase, items=[dict(label=label, detail=detail, refs=refs)]))
    source = '\n'.join(graph)
    view = dict(kind='timeline', language=language, rows=rows, title=figure['title'][lang],
                note=figure['note'][lang], sha256=hashlib.sha256(source.encode()).hexdigest())
    return source, view


def add_reference(blocks, part, headings, pair, body_start):
    """Insert a labelled section link without changing the heading or existing routes."""
    reference = part['reference']
    target = reference['target']
    if target not in headings:
        raise ValueError(f'Unknown reference target: {target}')
    name, key = target.split('#')
    after = reference['after']
    if after == 'figure' and part.get('figure'):
        position = len(blocks)
    elif type(after) is int and 1 <= after <= len(part['body']):
        position = body_start + after
    else:
        raise ValueError(f'Invalid reference position: {after}')
    blocks.insert(position, f"[{pair(reference['label'])}]({name}.md#{key})")


def annotated_figure(svg, note):
    """Add a localized footnote to an archived illustration before site generation."""
    size = re.search(r'viewBox="0 0 792 ([0-9]+)"', svg.partition('>')[0])
    if not size or not svg.endswith('</svg>') or '<circle cx="33"' in svg:
        raise ValueError('Expected an unannotated 792px edition figure')
    y = int(size[1])
    lines = _wrap(note, 715, 15)
    height = y + 26 * len(lines) + 26
    body = svg[:size.start(1)] + str(height) + svg[size.end(1):-6]
    return ''.join([
        body, f'<path d="M24 {y}H768" stroke="{LINE}" stroke-width="2"/>',
        f'<circle cx="33" cy="{y+24}" r="3" fill="{ACCENT}"/>',
        *(f'<text x="47" y="{y+29+26*i}" text-anchor="start" font-size="15" '
          f'fill="{MUTED}" font-weight="400">{escape(line)}</text>'
          for i, line in enumerate(lines)),
        '</svg>',
    ])


def render_table(table, headings, pair):
    """Render paired text cells and resolve optional links to existing sections."""
    def cell(value):
        if isinstance(value, dict):
            target = value['target']
            if target not in headings:
                raise ValueError(f'Unknown reference target: {target}')
            name, key = target.split('#')
            return f"[{cell(value['label'])}]({name}.md#{key})"
        if any('|' in text for text in value):
            raise ValueError('Unexpected table delimiter')
        return pair(value)

    columns, rows = table['columns'], table['rows']
    if not columns or not rows or any(len(row) != len(columns) for row in rows):
        raise ValueError('Invalid reader table dimensions')
    lines = [[cell(value) for value in columns], ['---'] * len(columns)]
    lines.extend([cell(value) for value in row] for row in rows)
    return '\n'.join('| ' + ' | '.join(line) + ' |' for line in lines)


def manuscripts(book, inputs, project):
    """Create a clean active tree. No previous article is used as a chapter body."""
    pages = project / 'pages'
    pages.mkdir(parents=True)
    source = inputs / 'edited'
    prior = read(source / 'views.json')
    translated = read(inputs / 'en.json')
    documents = {p.stem: read(p) for p in (HERE / 'chapters').glob('*.json')}
    if documents.keys() != book.keys():
        raise ValueError('Every active chapter must have one paired manuscript')
    strings, sections, views, figures = {}, [], {}, {}
    current = {'glossary.html': []}

    def pair(value):
        ko, en = value
        if not all(isinstance(v, str) and v.strip() == v and v and '\n' not in v for v in value):
            raise ValueError(f'Invalid translation unit: {value}')
        # Inline literals are opaque children of the paragraph during localization.
        key, translation = ko, en
        if '`' in ko or '`' in en:
            literals = re.findall(r'`[^`]+?`', ko)
            if len(literals) != 1 or ko.count('`') != 2 or en.count('`') != 2 or literals[0] not in en:
                raise ValueError(f'Expected one matching literal: {value}')
            marker = '{{0}}' if ko.startswith('`') else '{{1}}'
            key, translation = (v.replace(literals[0], marker) for v in value)
        if re.search('[가-힣]', en) or strings.setdefault(key, translation) != translation:
            raise ValueError(f'Ambiguous translation: {value}')
        return ko

    headings = {slug + '#' + part['id']: part['title']
                for slug, doc in documents.items() for part in doc['sections']}

    def section_link(dest):
        if dest not in headings:
            raise ValueError(f'Unknown reference target: {dest}')
        name, key = dest.split('#')
        return f'[{pair(headings[dest])}]({name}.md#{key})'

    for slug, meta in book.items():
        if not re.fullmatch('[a-z0-9-]+', slug):
            raise ValueError(slug)
        rel, page = slug + '.md', slug + '.html'
        title = pair(meta['title'])
        pair(meta['menu'])
        row = dict(id=slug, output=rel, kind='manual', group=meta['group'], title=title, offline_search=True)
        if 'category' in meta:
            row.update(nav_section=pair(meta['category']), nav_label=pair(meta['menu']))
        sections.append(row)
        current[page], views[rel], figures[page] = [], [], []
        doc = documents[slug]
        blocks = ['# ' + title, pair(doc['intro'])]
        if 'overview' in meta:
            overview = next(part['figure'] for part in documents['index']['sections']
                            if part.get('figure', {}).get('anchor') == meta['overview'])
            first = next(part['figure'] for part in doc['sections'] if 'figure' in part)
            blocks.append(f"[{pair(overview['title'])}](index.md#{overview['anchor']}) · "
                          f"[{pair(first['title'])}](#{first['anchor']})\n{{: .chapter-route}}")
        if dest := doc.get('see'):
            blocks.append(section_link(dest))
        for part in doc['sections']:
            current[page].append(part['id'])
            blocks.append(f"## {pair(part['title'])} {{#{part['id']}}}")
            if not part['body']:
                raise ValueError(f"Empty section: {slug}#{part['id']}")
            body_start = len(blocks)
            blocks.extend(pair(value) for value in part['body'])
            if fig := part.get('figure'):
                if 'steps' in fig:
                    diagram, view = timeline(fig, 'ko')
                    english = render_view(*timeline(fig, 'en'))
                else:
                    key, number = fig['page'] + '.md', fig['number']
                    view = prior[key][number]
                    diagram = re.findall(r'^~~~mermaid\n(.*?)\n~~~$', (source / 'pages' / key).read_text('utf8'),
                                         re.S | re.M)[number]
                    english = translated[fig['page'] + '.html'][number]
                    if note := fig.get('english_note'):
                        english = annotated_figure(english, note)
                current[page].append(fig['anchor'])
                blocks.extend([f"### {pair(fig['title'])} {{#{fig['anchor']}}}", '~~~mermaid\n'+diagram+'\n~~~'])
                views[rel].append(view)
                figures[page].append(english)
            if 'reference' in part:
                add_reference(blocks, part, headings, pair, body_start)
            if 'after_figure_table' in part:
                if not fig:
                    raise ValueError(f'Missing figure for table: {slug}#{part["id"]}')
                table = part['after_figure_table']
                blocks.extend([pair(table['intro']), render_table(table, headings, pair)])
            if dest := part.get('see'):
                blocks.append(section_link(dest))
            if extra := part.get('follow'):
                target = extra['target']
                if target not in headings:
                    raise ValueError(f'Unknown reference target: {target}')
                name, key = target.split('#')
                blocks.append(f"[{pair(extra['label'])}]({name}.md#{key})")
            if routes := part.get('routes'):
                split = part.get('split_at')
                if split:
                    if not 0 < split < len(routes):
                        raise ValueError('Invalid route split')
                    for group, intro in zip((routes[:split], routes[split:]), part['groups'], strict=True):
                        blocks.append(pair(intro))
                        blocks.append(' · '.join(f"[{pair(book[n]['menu'])}]({n}.md)" for n in group))
                else:
                    blocks.append(' · '.join(f"[{pair(book[n]['menu'])}]({n}.md)" for n in routes))
        (pages / rel).write_text('\n\n'.join(blocks) + '\n', encoding='utf8', newline='\n')
    save(project / 'sections.yaml', dict(sections=sections))
    terms = read(source / 'terms.yaml')
    for key, value in read(HERE / 'additional-terms.json').items():
        terms['terms'].append(dict(term=key, definition=pair(value)))
        strings['{{0}}: ' + value[0]] = '{{0}}: ' + value[1]
    save(project / 'terms.yaml', terms)
    for ko, en in list(strings.items()):
        strings[ko + ' · Camera HAL SDD'] = en + ' · Camera HAL SDD'
        strings['{{0}}← ' + ko] = '{{0}}← ' + en
        strings['{{0}}' + ko + ' →'] = '{{0}}' + en + ' →'
    return current, strings, views, figures


def source_revision(source):
    commit = subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
    if subprocess.check_output(
            ['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain', '--untracked-files=no'],
            cwd=source):
        raise ValueError('Tracked source edits are outside the reviewed revision')
    return commit


def edition_inputs(commit, assets):
    repo = HERE.parents[2]
    roots = {key: repo / key for key in ('style', 'templates', 'prompts')}
    roots.update(config=HERE.parent / 'config', mermaid=assets)
    dependencies = {name: {p.relative_to(folder).as_posix(): digest(p)
                           for p in sorted(folder.rglob('*')) if p.is_file()}
                    for name, folder in roots.items()}
    dependencies['sdd.yaml'] = digest(HERE.parent / 'sdd.yaml')
    return dict(source=commit, book=digest(HERE / 'book.json'),
                dependencies=hashlib.sha256(json.dumps(dependencies, sort_keys=True).encode()).hexdigest(),
                reading_paths=digest(HERE / 'reading-paths.json'),
                reader_checks=digest(HERE / 'reader-checks.json'),
                lifecycle=digest(HERE / 'chapter-changes.json'), renderer=digest(Path(__file__)),
                terms=digest(HERE / 'additional-terms.json'), profile=digest(HERE / 'profile.json'),
                chapters={p.stem: digest(p) for p in sorted((HERE / 'chapters').glob('*.json'))})


def render(source, assets, output):
    # Do not reserve the requested path until all languages and downloads pass.
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.edition-') as stage:
        result = Path(stage) / 'result'
        _render(source, assets, result)
        result.rename(output)


def _render(source, assets, output):
    repo = HERE.parents[2]
    commit = source_revision(source)
    edition = edition_inputs(commit, assets)
    book = read(HERE / 'book.json')
    change = read(HERE / 'chapter-changes.json')
    archive = HERE / 'inputs.zip'
    if commit != book['source'] or digest(archive) != book['archive_sha256']:
        raise ValueError('Different source revision or illustration archive')
    output.mkdir(parents=True)
    inputs, project = output / 'inputs', output / 'project'
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(inputs)
    current, strings, views, figures = manuscripts(book['chapters'], inputs, project)
    redirects, aliases = reconcile(change['previous'], current, change['decisions'])
    routes = {name + '#' + key: d['page'] + '#' + value for name, d in redirects.items()
              for key, value in d['fragments'].items()}
    routes.update({name + '#' + key: name + '#' + value for name, table in aliases.items()
                   for key, value in table.items()})
    profile = read(HERE / 'profile.json')
    profile['paths'].update({k: str(repo / k) for k in ('style', 'templates', 'prompts')})
    profile['source'].update(root=str(source), compile_commands=str(source / 'build/compile_commands.json'))
    profile['site'].update(mermaid_dir=str(assets))
    (project / 'config').mkdir()
    save(project / 'sdd.yaml', profile)
    cfg = load(project / 'sdd.yaml', require_explicit_cli=True)
    cfg.set_figure_views(views)
    preview = output / 'preview'
    _render_site(cfg, preview)
    catalog = read(inputs / 'catalog.json')
    catalog['pages'] = {p.name: source_hash(p.read_text('utf8')) for p in preview.glob('*.html')}
    catalog['strings'].update(strings)
    save(project / 'catalog.json', catalog)
    cfg.raw['site']['english_catalog'] = 'catalog.json'
    # Make downloads once, after the last glossary, link and wording edits.
    settings = cfg.site
    cfg.raw['site']['full_document'] = False
    original = output / 'original'
    export_site(cfg, original, include_source_commit=False, localized_figures=figures)
    final = output / 'finalizing'
    compile_edition(original, final, load(HERE.parent / 'sdd.yaml'), section_routes=routes)
    apply_bookmarks(final, change['previous'], current, change['decisions'])
    if settings.full_document:
        entries = [('', '', name + '.md') for name in book['chapters']]
        entries.insert(1, ('', '', 'glossary.md'))
        publish(final, entries,
                site_title=settings.title, source_commit=commit, public_url=settings.public_url)
    tasks = HERE / 'reading-paths.json'
    samples = reading_paths.reading_samples(final, read(tasks))
    manifest = read(final / MANIFEST)
    check_edition(final, HERE / 'reader-checks.json', manifest)
    manifest['engine']['reading_paths.py'] = digest(Path(reading_paths.__file__))
    manifest['inputs']['edition'] = edition
    write_manifest(final, manifest, [p.relative_to(final).as_posix() for p in final.rglob('*')
                                    if p.is_file() and p != final / MANIFEST])
    verify_site(final)
    inventory(final, redirects=redirects)
    if source_revision(source) != commit:
        raise ValueError('Source changed during rendering')
    if edition_inputs(commit, assets) != edition or digest(archive) != book['archive_sha256']:
        raise ValueError('Edition inputs changed during rendering')
    save(output / 'reading-samples.json', samples)
    save(output / 'next-review.json', next_review(change['previous'], current, change['decisions']))
    save(output / 'relocations.json', redirects)
    save(output / 'reading-pages.json', ['index.html','glossary.html'] +
         [k for k in current if k not in ('index.html','glossary.html')])
    final.rename(output / 'site')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'assets', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    render(args.source.resolve(), args.assets.resolve(), args.output.resolve())
