import pytest

from sdd.reader_projection import forward_page, split_sections


def test_bilingual_illustrations_follow_their_blocks():
    doc = '# Intro\n## First {#a}\n~~~mermaid\nx\n~~~\n## Next {#b}\n~~~mermaid\ny\n~~~'
    lead, parts = split_sections(doc, [1, 2], ['one', 'two'])
    assert lead.strip() == '# Intro'
    assert parts['b'].views == [2] and parts['b'].english == ['two']
    with pytest.raises(ValueError):
        split_sections(doc, [1, 2], ['one'])
    with pytest.raises(ValueError):
        split_sections(doc.replace('#b', '#a'), [1, 2], ['one', 'two'])


def test_old_bookmarks_stay_in_language_and_on_site():
    html = forward_page('ko', 'new.html', {'old': 'new'}, 'start')
    assert 'new.html#start' in html and '["old", "new"]' in html
    for bad in ['../outside.html', 'https://example.org', '<script>.html']:
        with pytest.raises(ValueError):
            forward_page('en', bad, {}, 'start')
