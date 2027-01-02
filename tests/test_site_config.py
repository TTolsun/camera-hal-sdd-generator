import re

import pytest

from sdd import site_config


def test_edition_edits_only_config_body_and_escapes_script_end():
    prefix = """<!-- <script id="site-config"></script> -->
<script>log()</script>
<script type='application/json' data-x=">" id='site-config'>"""
    suffix = '</script>\n<script defer src="app.js"></script>'
    page = prefix + '\n{"root": "./"}\n' + suffix
    settings, body = site_config.read(page, 'demo')
    settings['root'] = '문서</script>'
    changed = site_config.replace(page, body, settings)
    assert changed == prefix + '{"root": "문서\\u003c/script>"}' + suffix
    assert site_config.read(changed, 'demo')[0] == settings


@pytest.mark.parametrize('page', [
    '', site_config.script({}) * 2, '<script id="site-config">{}</script>',
    '<script id="site-config" type="application/json">[]</script>',
    '<script id="site-config" type="application/json">{}',
])
def test_invalid_config_blocks_edition(page):
    with pytest.raises(ValueError, match='demo: .*site-config'):
        site_config.read(page, 'demo')


def test_print_and_interactive_diagrams_use_identical_mermaid_options():
    from sdd.full_document import SCRIPT

    def options(source):
        init, = re.findall(r'mermaid\.initialize\((.*?)\);', source, re.S)
        return ' '.join(init.split())

    viewer = site_config.viewer_script().decode()
    assert options(SCRIPT) == options(viewer)
    assert all("await configureMermaid(mermaid)" in s for s in (SCRIPT, viewer))
