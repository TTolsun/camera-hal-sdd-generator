import json
import re

import pytest

from sdd.export_site import export_site
from sdd.site_build import verify_site
from sdd.site_localization import DisplayText, display_pairs, display_strings, english_diagram, source_hash
from test_export_site import prepare


def bilingual(cfg, model):
    prepare(cfg, model)
    # Like `prepare_catalog`, hash pages before the whole-document copy and its menu are added.
    cfg.raw['site']['full_document'] = False
    out = export_site(cfg)
    cfg.raw['site']['full_document'] = True
    pages, units = {}, set()
    for path in out.rglob('*.html'):
        text = path.read_text(encoding='utf-8')
        pages[path.relative_to(out).as_posix()] = source_hash(text)
        units.update(display_strings(text))
    for entry in json.loads((out / 'assets/search.json').read_text(encoding='utf-8')):
        units.update(entry[k] for k in ('title', 'page') if re.search('[가-힣]', entry[k]))
    catalog = {'schema': 1, 'pages': pages,
               'strings': {s: 'English ' + ' '.join(re.findall(r'\{\{\d+\}\}', s)) for s in units}}
    path = cfg.root / 'english.json'
    path.write_text(json.dumps(catalog), encoding='utf-8')
    cfg.raw['site']['english_catalog'] = 'english.json'
    return out, path, catalog


def test_nested_hal_export_and_stale_deployment(tmp_cfg, sample_model, monkeypatch):
    from argparse import Namespace
    from sdd import cli

    out, _, _ = bilingual(tmp_cfg, sample_model)
    profile = tmp_cfg.root / "checks.json"
    profile.write_text(json.dumps([
        dict(section="nested/detail.html#methods", kind="prose", links=["../device.html#evidence"]),
        dict(section="device.html#evidence", kind="prose", links=["nested/detail.html#methods"]),
    ]), "utf8")
    tmp_cfg.raw["site"]["reader_checks"] = profile.name
    args = Namespace(out=out, dest=tmp_cfg.root / "published", bilingual=True, browser=False)
    monkeypatch.setattr(cli, "_cfg", lambda args: tmp_cfg)
    with pytest.raises(ValueError, match="Rebuild"):
        cli.cmd_verify_site(args)
    export_site(tmp_cfg)
    assert cli.cmd_verify_site(args) == 0
    profile.write_text("[]", "utf8")
    for command in (cli.cmd_verify_site, cli.cmd_deploy_site):
        with pytest.raises(ValueError, match="changed"):
            command(args)
    assert not args.dest.exists()


def test_bilingual_routes_search_sources_and_repeatability(tmp_cfg, sample_model):
    out, _, _ = bilingual(tmp_cfg, sample_model)
    originals = {p: p.read_bytes() for p in tmp_cfg.sdd_dir.rglob('*.md')}
    export_site(tmp_cfg)
    en = (out / 'en/nested/detail.html').read_text(encoding='utf-8')
    assert '<html lang="en">' in en
    assert 'href="../../nested/detail.html"' in en
    assert 'href="../device.html#evidence"' in en
    assert 'href="../../assets/reading.css?v=' in en
    assert 'href="../../nested/detail.md"' in en
    assert 'src="../../assets/site.js?v=' in en
    assert 'Current page' in en and 'Whole document' in en
    assert 'href="../download/pages/nested/detail.md" download="detail.en.md"' in en
    assert 'human review pending' in (out / 'en/download/pages/nested/detail.md').read_text(encoding='utf-8')
    single = (out / 'en/download/pages/nested/detail.html').read_text(encoding='utf-8')
    assert 'lang="en"' in single and 'href="../../../nested/detail.html"' in single
    assert 'href="../../../../assets/reading.css?v=' in single
    assert 'human review pending' in en
    assert en.count('class="language-selector"') == 1
    assert 'aria-disabled="true">English' not in en
    assert (out / 'device.html').read_text(encoding='utf-8').count('class="language-selector"') == 1
    assert 'href="en/device.html"' in (out / 'device.html').read_text(encoding='utf-8')
    assert (out / 'en/device.mmd').read_text() == english_diagram((out / 'device.mmd').read_text(encoding='utf-8'))
    search = json.loads((out / 'en/assets/search.json').read_text())
    assert any(x['url'].endswith('#%ED%95%9C%EA%B8%80-%EB%AA%A9%EC%B0%A8') for x in search)
    assert all(not re.search('[가-힣]', x['title']) for x in search)
    assert verify_site(out)['html_pages'] == 14  # reader pages, their print views and both whole documents
    first = {p: p.read_bytes() for p in out.rglob('*') if p.is_file()}
    export_site(tmp_cfg)
    assert all(p.read_bytes() == data for p, data in first.items())
    assert all(p.read_bytes() == data for p, data in originals.items())
    assert 'english_catalog' in json.loads((out / 'site-manifest.json').read_text())['inputs']


@pytest.mark.parametrize('failure', ['source', 'missing', 'placeholder', 'schema'])
def test_translation_failure_preserves_published_site(tmp_cfg, sample_model, failure):
    out, path, catalog = bilingual(tmp_cfg, sample_model)
    export_site(tmp_cfg)
    before = {p: p.read_bytes() for p in out.rglob('*') if p.is_file()}
    if failure == 'source':
        source = tmp_cfg.sdd_dir / 'device.md'
        source.write_text(source.read_text(encoding='utf-8') + '\nChanged English context.\n', encoding='utf-8')
    elif failure == 'missing':
        catalog['strings'] = {}
    elif failure == 'placeholder':
        key = next(k for k in catalog['strings'] if '{{' in k)
        catalog['strings'][key] = 'Missing inline evidence'
    else:
        catalog['schema'] = 2
    path.write_text(json.dumps(catalog), encoding='utf-8')
    with pytest.raises(RuntimeError, match='English'):
        export_site(tmp_cfg)
    assert all(p.read_bytes() == data for p, data in before.items())


def test_inline_translation_can_reorder_links_but_cannot_inject_markup():
    text = '<p><code>foo&lt;T&gt;</code>를 <a href="x#고정">확인</a>하세요.</p><pre>원문 &amp; code</pre><script>{"x":"a&b"}</script>'
    strings = {'확인': 'check', '{{0}}를 {{2}}하세요.': '{{2}} {{0}} <script>bad</script>'}
    parser = DisplayText(lambda s: strings[s])
    parser.feed(text)
    result = ''.join(parser.output)
    assert '<a href="x#고정">check</a> <code>foo&lt;T&gt;</code>' in result
    assert '&lt;script&gt;bad&lt;/script&gt;' in result
    assert '<pre>원문 &amp; code</pre>' in result
    assert '<script>{"x":"a&b"}</script>' in result


LISTING = '<div class="highlight"><pre><span></span><code>반복:\n    match() 호출\n</code></pre></div>'


def test_plain_text_listing_is_translated_and_reviewed_as_one_unit():
    english = 'Repeat:\n    call match() <now>'
    assert display_strings(LISTING) == ['반복:\n    match() 호출']
    assert display_pairs(LISTING, {'반복:\n    match() 호출': english}) == [
        dict(key='반복:\n    match() 호출', source='반복:\n    match() 호출', translated=english)]
    parser = DisplayText(lambda s: s.replace(s.strip(), english))
    parser.feed(LISTING)
    assert ''.join(parser.output) == LISTING.replace('반복:\n    match() 호출', 'Repeat:\n    call match() &lt;now&gt;')


@pytest.mark.parametrize('english', ['Repeat: call match()', 'Repeat:\ncall match()', 'Repeat:\n    call\n    match()'])
def test_listing_translation_keeps_lines_and_indentation(english):
    parser = DisplayText(lambda s: s.replace(s.strip(), english))
    parser.feed(LISTING)
    with pytest.raises(RuntimeError, match='lines of a text listing'):
        parser.output


@pytest.mark.parametrize('document', [
    '<pre><span></span><code><span class="c1">// 한국어 주석</span>\n<span class="n">run</span>();</code></pre>',
    '<pre class="mermaid"><code>한국어</code></pre>',
    '<p><code>한국어</code></p>',
])
def test_program_code_and_inline_code_stay_as_written(document):
    assert display_strings(document) == []


@pytest.mark.parametrize('mermaid', ['https://example.test/mermaid.mjs?a=1&b=2', 'assets/mermaid.mjs'])
def test_mermaid_asset_resolution(tmp_cfg, sample_model, mermaid):
    out, path, catalog = bilingual(tmp_cfg, sample_model)
    # Catalog binding includes the Mermaid setting; refresh it deliberately.
    tmp_cfg.raw['site'].pop('english_catalog')
    tmp_cfg.raw['site']['mermaid'] = mermaid
    tmp_cfg.raw['site']['full_document'] = False
    export_site(tmp_cfg)
    catalog['pages'] = {p.relative_to(out).as_posix(): source_hash(p.read_text(encoding='utf-8')) for p in out.rglob('*.html')}
    path.write_text(json.dumps(catalog), encoding='utf-8')
    tmp_cfg.raw['site']['english_catalog'] = 'english.json'
    tmp_cfg.raw['site']['full_document'] = True
    export_site(tmp_cfg)
    en = (out / 'en/index.html').read_text(encoding='utf-8')
    config = json.loads(re.search(r'id="site-config" type="application/json">(.*?)</script>', en)[1])
    assert config['mermaid'] == (mermaid if mermaid.startswith('https:') else '../' + mermaid)


def test_translation_does_not_inherit_human_approval(tmp_cfg, sample_model):
    from sdd.site_localization import localize_site
    out, _, _ = bilingual(tmp_cfg, sample_model)
    tmp_cfg.raw['site']['require_approval'] = True
    with pytest.raises(RuntimeError, match='no human approval ledger'):
        localize_site(tmp_cfg, out)


def test_english_route_collision_is_rejected(tmp_cfg, sample_model):
    from sdd.site_localization import localize_site
    out, _, _ = bilingual(tmp_cfg, sample_model)
    (out / 'en').mkdir()
    (out / 'en/index.html').write_text('<p>Existing document</p>')
    with pytest.raises(RuntimeError, match='reserved'):
        localize_site(tmp_cfg, out)


def test_diagram_translation_preserves_topology():
    source = 'flowchart LR\n a["상속"]\n a -.->|상속| b\n a -.->|"stop() · 예약된 호출, 실행 순서는 정적으로 확인 불가"| b'
    en = english_diagram(source)
    assert 'a["상속"]' in en
    assert 'a -.->|inheritance| b' in en
    assert '"stop() · dispatched method; execution order not established statically"' in en


def test_stacked_table_column_labels_are_translated():
    text = '<table><tbody><tr><td data-label="책임 &quot;주석&quot;">값</td><td data-label="">x</td></tr></tbody></table>'
    strings = {'책임 "주석"': 'Role "comment"', '값': 'value'}
    parser = DisplayText(lambda s: strings[s])
    parser.feed(text)
    result = ''.join(parser.output)
    assert '<td data-label="Role &quot;comment&quot;">value</td>' in result
    assert '<td data-label="">x</td>' in result
def test_scoped_figure_proof_labels_keep_distinct_native_meanings():
    from sdd.site_localization import DisplayText, display_pairs, display_strings, display_pairs
    document = ('<p>반환</p><table><tr><td><span data-sdd-label-en="Return the request">반환</span></td></tr>'
                '<tr><td><span data-sdd-label-en="Return ownership &amp; keep &lt;Buffer&gt;">반환</span></td></tr></table>')
    assert display_strings(document) == ['반환']
    parser = DisplayText(lambda value:'Generic return')
    parser.feed(document)
    rendered = ''.join(parser.output)
    assert '<p>Generic return</p>' in rendered
    assert '>Return the request</span>' in rendered
    assert '>Return ownership &amp; keep &lt;Buffer&gt;</span>' in rendered
    pairs = display_pairs(document,{'반환':'Generic return'})
    assert [p['translated'] for p in pairs] == ['Generic return','Return the request','Return ownership & keep <Buffer>']


@pytest.mark.parametrize('tag,value,body',[('span','','반환'),('span','반환','반환'),
    ('div','Return','반환'),('span','Return','<b>반환</b>')])
def test_invalid_scoped_figure_labels_fail_closed(tag,value,body):
    from sdd.site_localization import DisplayText
    parser = DisplayText(lambda value:value)
    parser.feed(f'<{tag} data-sdd-label-en="{value}">{body}</{tag}>')
    with pytest.raises(ValueError,match='scoped diagram'):
        parser.output


def test_localization_rejects_missing_settings_on_scripted_page(tmp_cfg, sample_model):
    from sdd.site_localization import localize_site

    out, path, catalog = bilingual(tmp_cfg, sample_model)
    page = out / 'index.html'
    source = re.sub(r'<script id="site-config".*?</script>', '', page.read_text(encoding='utf-8'), flags=re.S)
    assert '<script defer' in source and 'id="site-config"' not in source
    page.write_text(source, encoding='utf-8')
    catalog['pages']['index.html'] = source_hash(source)
    path.write_text(json.dumps(catalog), encoding='utf-8')
    with pytest.raises(ValueError, match='missing or incomplete site-config'):
        localize_site(tmp_cfg, out)
