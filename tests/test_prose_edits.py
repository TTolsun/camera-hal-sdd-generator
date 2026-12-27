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


def test_korean_prose_terms_preserve_structural_text_and_code():
    from sdd.prose_edits import ProseTerms
    words = ProseTerms({"Function": "함수", "Thread": "스레드", "manager Thread": "관리 스레드"})
    literal = "Function::run Function() myFunction FunctionPtr File.Function /Function"
    assert words.apply(literal) == literal
    md = "# Thread\n\n[Thread](#Thread) `Function`\n~~~mermaid\nThread\n~~~\n"
    assert words.apply(md + "이 Function은 manager Thread에서") == md + "이 함수는 관리 스레드에서"
    html = ('<nav><li>Thread</li></nav><h2>Thread</h2><script>"<p>Function</p>"</script>'
            '<svg><text font-weight="700">Thread</text><text font-weight="400">Function을</text></svg>'
            '<p><code>Function</code> Function이 <a href="Thread">Thread</a></p>')
    expected = html.replace("Function을", "함수를").replace("Function이", "함수가")
    assert words.apply(html, html=True) == expected
    assert words.apply(expected, html=True) == expected
    assert ProseTerms({}).apply(html, html=True) == html
    with pytest.raises(ValueError, match="prose_terms"):
        ProseTerms({"Tag": "<b>"})

def test_explanatory_parentheses_and_identifiers_in_korean_prose():
    from sdd.prose_edits import ProseTerms
    terms = ProseTerms({"Format": "포맷", "Pixel": "픽셀", "Pixel Rate": "픽셀 전송률"})
    source = "Pixel Format(픽셀의 표현 방식)과 Pixel Rate를 확인하세요."
    expected = "픽셀 포맷(픽셀의 표현 방식)과 픽셀 전송률을 확인하세요."
    assert terms.apply(source) == expected
    assert terms.apply(f"<p>{source}</p>", html=True) == f"<p>{expected}</p>"
    code = "Format() Format(value) PixelFormat Format::valid Format.h /Format"
    assert terms.apply(code) == code
    assert terms.apply("`Format(설명)`") == "`Format(설명)`"


def test_reader_labels_use_prose_terms_without_renaming_links_or_nodes():
    from sdd.prose_edits import ProseTerms
    from sdd.spelling import Spelling
    from sdd.term_edition import Reader
    words = ProseTerms({"Stream": "스트림", "Sensor": "센서"})
    html = ('<title>Stream 설정</title><summary>Sensor 연결</summary>'
            '<a href="Stream.html#Sensor"><small>다음</small>Stream 설정</a>'
            '<h2 id="Stream">Stream 설정</h2><code>Stream</code>'
            '<svg data-view="branch" aria-label="Stream 설정"><rect/>'
            '<text>Stream 설정</text><path/><title>Stream</title><text>Stream</text></svg>')
    result = Reader(html, Spelling([]), [], 'version', 'script', labels=words).result
    assert result == html.replace("Stream 설정", "스트림 설정").replace("Sensor 연결", "센서 연결")
    md = ("## Stream 설정 {#Stream}\n[Sensor 연결](Stream.md#Sensor)\n"
          "`Stream`\n~~~mermaid\n[Sensor 연결](Stream.md)\n~~~\n")
    assert words.markdown_labels(md) == md.replace("Stream 설정", "스트림 설정").replace("Sensor 연결", "센서 연결", 1)


def test_prose_terms_preserve_full_names_and_localize_parenthetical_glosses():
    from sdd.prose_edits import ProseTerms
    terms = ProseTerms({"Class": "클래스", "Pixel": "픽셀", "Format": "포맷",
                        "Frame": "프레임", "Frame Rate": "프레임 속도"},
                       full_names=["USB Video Class"])
    assert terms.apply("USB Video Class의 Class를") == "USB Video Class의 클래스를"
    assert terms.apply("Pixel Format(Pixel을 표현하는 방식)") == "픽셀 포맷(픽셀을 표현하는 방식)"
    assert terms.apply("Frame Rate를 확인합니다.") == "프레임 속도를 확인합니다."
    assert terms.apply("Format(Pixel) Format()") == "Format(Pixel) Format()"
    assert terms.apply("<p>USB Video Class의 Frame Rate</p>", html=True) == "<p>USB Video Class의 프레임 속도</p>"
