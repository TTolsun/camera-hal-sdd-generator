import json
from pathlib import Path

import pytest

from sdd import glossary
from sdd.config import load
from sdd.terminology import Spelling, candidates, instruction
from sdd.term_edition import Reader, index_block

ROOT = Path(__file__).resolve().parents[1]


def test_public_technical_spelling():
    cfg = load(ROOT / 'examples/libcamera/sdd.yaml')
    g = glossary.load(cfg)
    spell = Spelling(g.terms, g.exceptions, g.forms)
    assert '버퍼 → Buffer' in instruction(cfg)
    assert spell.text('프레임워크의 프레임과 버퍼를 사용합니다.') == 'Framework의 Frame과 Buffer를 사용합니다.'
    assert spell.text('문서 형식과 픽셀 형식, 화각을 확인합니다.') == '문서 형식과 Pixel Format, Field of View를 확인합니다.'
    assert spell.text('Android 프레임워크와 ISI 채널') == 'Android Framework와 ISI Channel'
    assert spell.text('30프레임, 2바이트') == '30 Frame, 2 Byte'
    assert all(t.term.isascii() for t in g.terms)
    entries = glossary.search_entries(g, '용어집')
    assert any(t['title'] == 'Buffer' and '버퍼' in t['aliases'] for t in entries)
    assert 'std::shared_ptr' in g.known()
    assert spell.text('DMABUF 방식으로 dmabuf를 공유') == 'DMABUF 방식으로 DMA-BUF를 공유'
    assert not any('형식' in row['names'] for row in glossary.data(g))


def test_literal_examples_and_mermaid():
    spell = Spelling([glossary.Term('Sensor', '빛을 받습니다.', aliases=['센서'])])
    body = '[센서](#센서) <a id="센서">센서</a>\n~~~mermaid\nA["센서"]\n~~~\n'
    literal = '~~~cpp\n// 센서\n~~~\n'
    assert spell.markdown(body + literal) == body.replace('[센서]', '[Sensor]').replace(
        '>센서<', '>Sensor<').replace('["센서"]', '["Sensor"]') + literal
    assert spell.text('광센서와 센서_id') == '광센서와 센서_id'


@pytest.mark.parametrize('entry', [
    'term: 한글', 'term: MyClass, aliases: [센서]', 'term: sensor',
    'term: MyClass, identifiers: [std::shared_ptr]',
])
def test_project_collisions(tmp_cfg, entry):
    path = glossary.glossary_file(tmp_cfg)
    path.write_text('english_terms: true\nterms:\n  - {' + entry + ', definition: 설명입니다.}\n', 'utf8')
    with pytest.raises((ValueError, RuntimeError)):
        glossary.load(tmp_cfg)


def test_source_candidates_are_not_installed(tmp_path):
    (tmp_path / 'image.h').write_text('class KnownClass;\nclass FramePool; // ISP\n', 'utf8')
    assert candidates(tmp_path, {'knownclass', 'isp'}) == {
        'FramePool': dict(count=1, file='image.h', line=2)}


def test_edition_preserves_fragment_script_and_code():
    spell = Spelling([glossary.Term('Buffer', '설명', aliases=['버퍼'])])
    source = ('<a href="#term-버퍼">버퍼</a><code>버퍼</code><code hidden>버퍼</code>'
              '<script>const x="버퍼"</script><script id="site-config">{"offlineSearch":[]}</script>')
    result = Reader(source, spell, [{'title': 'Buffer'}], 'a', 'b').result
    assert '<a href="#term-버퍼">Buffer</a><code>버퍼</code><code hidden>Buffer</code>' in result
    assert 'const x="버퍼"' in result
    assert json.loads(result.split('site-config">')[1].split('</script>')[0])['offlineSearch'][0]['title'] == 'Buffer'
    items = [dict(term='Buffer', definition='저장 공간입니다.', id='term-버퍼')]
    html = index_block('<p>바로가기: <a href="#term-a">A</a></p><ul></ul>', items, False)
    assert 'href="#term-버퍼">B' in html and 'id="term-버퍼">Buffer' in html
    md = index_block('바로가기: [A](#d1-term-a)\n\n- **A**: test\n\n## Next', items, True)
    assert '[B](#d1-term-버퍼)' in md and md.endswith('## Next')


@pytest.mark.parametrize(('reading', 'before', 'after'), [
    ('버퍼', '을', '를'), ('스레드', '은', '는'), ('스트림', '를', '을'),
    ('커널', '으로', '로'), ('커널', '로부터', '로부터'), ('펑션', '나', '이나'),
    ('펑션', '며', '이며'), ('펑션', '면', '이면'), ('펑션', '로서', '으로서'),
    ('펑션', '라는', '이라는'), ('아이에스피', '이라도', '라도'),
    ('프레임 레이트', '이라면', '라면'), ('프레임 레이트', '이', '가'),
    ('셰어드 포인터', '과', '와'), ('할', '는', '은'),
    ('버퍼', '입니다', '입니다'), ('버퍼', '이므로', '이므로'),
    ('버퍼', '이나마', '이나마'), ('', '가', '가'),
])
def test_particles(reading, before, after):
    from sdd.spelling import particle
    assert particle(reading, before + ' 확인') == after + ' 확인'


def test_casing_and_code_boundaries():
    from sdd.spelling import canonical
    assert canonical('field of view', 'concept') == 'Field of View'
    assert canonical('v4l2', 'acronym') == 'V4L2'
    assert canonical('std::shared_ptr', 'exact') == 'std::shared_ptr'
    terms = [glossary.Term('Buffer', '설명', kind='concept', pronunciation='버퍼'),
             glossary.Term('ISP', '설명', kind='acronym', pronunciation='아이에스피')]
    spell = Spelling(terms)
    literal = '~~~text\nFound registered buffer\n~~~'
    assert spell.markdown(literal) == literal
    assert spell.text('buffer을 isp이 씁니다.') == 'Buffer를 ISP가 씁니다.'
    assert spell.text(r'buffer\_ buffer() obj.buffer /buffer/a my_buffer') == r'buffer\_ buffer() obj.buffer /buffer/a my_buffer'
    assert spell.markdown(chr(96) + 'Buffer' + chr(96) + '은') == chr(96) + 'Buffer' + chr(96) + '는'
    assert Reader('<code>Buffer</code>은', spell, [], '', '').result == '<code>Buffer</code>는'


def test_project_readings_and_relationships(tmp_cfg):
    path = glossary.glossary_file(tmp_cfg)
    path.write_text('english_terms: true\nreadings: {Buffer: 버펄}\nterms:\n'
                    '  - {term: flow map, kind: concept, definition: 테스트, related: [Buffer]}\n', 'utf8')
    g = glossary.load(tmp_cfg)
    assert Spelling(g.terms).text('Buffer를') == 'Buffer을'
    doc = glossary.page(g)
    assert 'Flow Map' in doc and '[Buffer](#term-buffer)' in doc
    path.write_text(path.read_text('utf8').replace('[Buffer]', '[Missing]'), 'utf8')
    with pytest.raises(ValueError, match='related'):
        glossary.load(tmp_cfg)


def test_review_inventory():
    import yaml
    base = ROOT / 'examples/libcamera'
    review = yaml.safe_load((base / 'validation/term-review-9b18b442.yaml').read_bytes())
    g = glossary.load(load(base / 'sdd.yaml'))
    assert len({i['name'] for i in review['items']}) == len(review['items']) == 82
    for item in review['items']:
        assert item['reason'] and item['windows']
        if item['decision'] in ('add', 'alias'):
            assert item['name'] in g.known()
    assert all(t.pronunciation and t.category for t in g.terms)


def test_public_error_codes_keep_their_meaning():
    g = glossary.load(load(ROOT / 'examples/libcamera/sdd.yaml'))
    rows = {t.term: t for t in g.terms}
    assert 'EXDEV' not in rows['errno'].names()
    assert rows['EXDEV'].entry == 'Camera::queueRequest'
    assert 'VIDIOC_QBUF' in rows['QBUF'].names()
    assert 'NDEBUG' in rows['ASSERT'].related


def test_edition_cannot_replace_a_published_label_by_an_alias(tmp_path):
    from sdd.term_edition import catalogs
    t = glossary.Term('errno', '오류 번호', aliases=['EXDEV'])
    for base in (tmp_path, tmp_path / 'en'):
        (base / 'assets').mkdir(parents=True)
        (base / 'assets/glossary.json').write_text(json.dumps([
            dict(id='term-exdev', term='EXDEV', names=['EXDEV'], definition='Error')
        ]), 'utf8')
    with pytest.raises(ValueError, match='EXDEV'):
        catalogs(tmp_path, None, glossary.Glossary([t], set(), True), Spelling([t]))


def test_context_sensitive_nouns_and_technical_forms():
    g = glossary.load(load(ROOT / 'examples/libcamera/sdd.yaml'))
    spell = Spelling(g.terms, g.exceptions, g.forms)
    for source, expected in [
        ('촬영 요청을 대기열에 넣고 요청 상태를 확인합니다.', 'Request를 Queue에 넣고 Request 상태를 확인합니다.'),
        ('요청을 Queue에 넣습니다.', 'Request를 Queue에 넣습니다.'),
        ('대기 중인 요청이 취소됩니다.', '대기 중인 Request가 취소됩니다.'),
        ('삭제 요청이 처리되고 종료 요청 처리도 끝납니다.', '삭제 요청이 처리되고 종료 요청 처리도 끝납니다.'),
        ('역할 요청이 거절되어도 Buffer를 요청합니다.', '역할 요청이 거절되어도 Buffer를 요청합니다.'),
        ('main path와 self path, 비트 깊이를 확인합니다.', 'Main Path와 Self Path, Bit Depth를 확인합니다.'),
        ("'Resource Cost'을 확인합니다.", "'Resource Cost'를 확인합니다."),
        ('**버퍼**을 [Stream](#stream)로', '**Buffer**를 [Stream](#stream)으로'),
        ('Object이며 Macro이며', 'Object이며 Macro이며'),
        ('영상을 캡처하는 앱은', '영상을 Capture하는 Application은'),
        ('Pipeline handler(이하 Handler)', 'Pipeline Handler(이하 Handler)'),
        ('`prepared` 신호는 Fence 신호와 다릅니다.', '`prepared` Signal은 Fence 신호와 다릅니다.'),
        ('`rkisp1`과 `streamOff`, `pipeline handler`', '`rkisp1`과 `streamOff`, `Pipeline Handler`'),
    ]:
        assert spell.markdown(source) == expected
        assert spell.markdown(expected) == expected
    html = '<a href="#stream">Stream</a>로 <code>prepared</code> 신호는 <strong>버퍼</strong>을'
    assert Reader(html, spell, [], '', '').result == (
        '<a href="#stream">Stream</a>으로 <code>prepared</code> Signal은 <strong>Buffer</strong>를')


def test_diagram_spelling_keeps_ids_and_wraps_long_labels():
    from sdd.term_edition import fit_nodes
    g = glossary.load(load(ROOT / 'examples/libcamera/sdd.yaml'))
    spell = Spelling(g.terms, g.exceptions, g.forms)
    raw = 'buffer[요청 상태] -->|취소된 요청을| app["앱은"]\nclick app "https://example.org/buffer"'
    assert spell.mermaid(raw) == ('buffer[Request 상태] -->|취소된 Request를| app["Application은"]\n'
                                  'click app "https://example.org/buffer"')
    svg = ('<svg><g><title>요청 · Pending 확인</title><text>요청</text></g>'
           '<g><rect width="142" height="56"/><text x="100" text-anchor="middle" font-size="16">'
           'Python 앱</text></g></svg>')
    result = fit_nodes(Reader(svg, spell, [], '', '').result)
    assert '<text>Request</text>' in result
    assert result.count('<tspan') == 2
    assert fit_nodes(result) == result


def test_context_conflicts_fail():
    term = glossary.Term('Request', '설명', contexts={'요청': {'left': ['대기']}})
    with pytest.raises(ValueError, match='contextual noun'):
        Spelling([term], forms={'요청': 'Request'})
    with pytest.raises(ValueError, match='Invalid noun context'):
        Spelling([glossary.Term('Request', '설명', contexts={'요청': {'right': '등록'}})])
