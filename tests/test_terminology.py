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
    assert spell.text('문서 형식과 픽셀 형식, 화각을 확인합니다.') == '문서 형식과 Pixel Format, Field of view를 확인합니다.'
    assert spell.text('Android 프레임워크와 ISI 채널') == 'Android framework와 ISI channel'
    assert spell.text('30프레임, 2바이트') == '30 Frame, 2 Byte'
    assert all(t.term.isascii() for t in g.terms)
    entries = glossary.search_entries(g, '용어집')
    assert any(t['title'] == 'Buffer' and '버퍼' in t['aliases'] for t in entries)
    assert 'std::shared_ptr' in g.known()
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
