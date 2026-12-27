from pathlib import Path

import pytest

from sdd.term_edition import refresh_glossary_css


@pytest.mark.parametrize('files', [(), ('svelte.css',), ('svelte.css', 'svelte-dark.css')])
def test_edition_preserves_themes_and_refreshes_only_glossary(files):
    assets = Path(__file__).parents[1] / 'src/sdd/site_assets'
    css = (assets / 'reading.css').read_bytes()
    marker = b'/* Term subject navigation */'
    base, glossary = css.split(marker)
    theme = b''.join(b'\n' + (assets / name).read_bytes() for name in files)
    expected = (base + theme).rstrip() + b'\n' + marker + glossary
    for published in (base + theme, css + theme, expected,
                      base + marker + b'\n.old{}\n' + theme):
        assert refresh_glossary_css(published, css) == expected
