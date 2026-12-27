import json
from pathlib import Path

import pytest

from sdd import glossary
from sdd.config import load
from sdd.prose_edits import ProseEdits


def test_reviewed_sentences_preserve_code_and_markup(tmp_path):
    path = tmp_path / 'reviewed.json'
    old = '완료 Signal의 발신을 확인합니다.'
    new = '완료 Signal을 보냈는지 확인합니다.'
    path.write_text(json.dumps({'intro': [[old, new], ['`open()` 호출의 결과입니다.', '`open()`의 결과입니다.']]}))
    edits = ProseEdits(path)
    literal = f'# {old}\n~~~text\n{old}\n~~~\n`{old}`'
    source = f'{literal}\n{old}\n`open()` 호출의 결과입니다.'
    expected = f'{literal}\n{new}\n`open()`의 결과입니다.'
    assert edits.apply(source, 'intro.md') == expected
    assert edits.apply(source, 'other.md') == source
    assert edits.apply(expected, 'intro.md') == expected
    fragment = f'<pre>{old}</pre><code>{old}</code><a title="{old}">{old}</a>'
    assert edits.apply(fragment, 'intro', html=True) == fragment.replace(f'>{old}</a>', f'>{new}</a>')
    assert edits.apply('<code>open()</code> 호출의 결과입니다.', 'full', html=True) == (
        '<code>open()</code>의 결과입니다.')


@pytest.mark.parametrize('new', ['`other()`를 호출합니다.', '<b>호출</b>', '`open()`\n호출'])
def test_invalid_prose_edits(tmp_path, new):
    path = tmp_path / 'bad.json'
    path.write_text(json.dumps({'guide': [['`open()` 호출', new]]}))
    with pytest.raises(ValueError):
        ProseEdits(path)


def test_public_edits_are_stable_and_scoped():
    cfg = load(Path(__file__).resolve().parents[1] / 'examples/libcamera/sdd.yaml')
    terms = glossary.load(cfg)
    assert terms.edits.pages['index']
    for page, edits in terms.edits.pages.items():
        for old, new in edits.items():
            assert terms.edits.apply(old, page) == new
            assert terms.edits.apply(new, page) == new
