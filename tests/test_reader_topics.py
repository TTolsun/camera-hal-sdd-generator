"""Contracts for the bilingual libcamera reader edits."""
from pathlib import Path
import json
import runpy

import pytest

MODULE = runpy.run_path(str(Path(__file__).parents[1] / 'examples/libcamera/refresh_topics.py'))
DATA = json.loads(MODULE['EDITS'].read_bytes())


@pytest.mark.parametrize("md", [False, True])
def test_condensed_routes_preserve_each_destination_and_reject_drift(md):
    from hashlib import sha256
    group = dict(ids=[1, 0], en="Start here")
    text = ('- [A](#doc-3) — first\n- [B](#doc-4) — second' if md else
            '<li><a href="a.html">A</a> — first</li>\n<li><a href="b.html">B</a> — second</li>')
    file = Path('download/full.md' if md else 'index.html')
    routes = [dict(count=2, en={file.as_posix(): sha256(text.encode()).hexdigest()}, groups=[group])]
    compact = MODULE['group_routes'](text, routes, 'en', file)
    assert compact == ('- **Start here** — [B](#doc-4) · [A](#doc-3)' if md else
                       '<li><strong>Start here</strong> — <a href="b.html">B</a> · <a href="a.html">A</a></li>')
    with pytest.raises(ValueError):
        MODULE['group_routes'](text.replace("first", "changed"), routes, 'en', file)
    with pytest.raises(ValueError):
        changed = text.replace('#doc-3', '#doc-4').replace('a.html', 'b.html')
        MODULE['group_routes'](changed, routes, 'en', file)
    group['ids'] = [1, 1]
    with pytest.raises(ValueError):
        MODULE['group_routes'](text, routes, 'en', file)


def test_removals_in_a_whole_book_are_chapter_local():
    text = '<a id="doc-1"></a>\n# First\n\nKeep.\n<a id="doc-2"></a>\n# Second\n\nKeep.\n'
    before, part, after = MODULE['book_chapter'](text, 'Second', True)
    assert 'Keep.' in before and 'Keep.' in part and not after
    with pytest.raises(ValueError):
        MODULE['book_chapter'](text.replace('First', 'Second'), 'Second', True)


def test_pruning_keeps_bilingual_pairs_and_all_role_routes():
    data = json.loads(MODULE['EDITS'].with_name('reader-prune.json').read_bytes())
    assert data['chapter_scope']
    assert [r['count'] for r in data['routes']] == [8, 22]
    for role in data['routes']:
        assert sorted(n for g in role['groups'] for n in g['ids']) == list(range(role['count']))
        assert all(g['ko'] and g['en'] for g in role['groups'])
    for rows in data['chapters'].values():
        for row in rows:
            assert row['ko'][0] and row['en'][0]
            assert bool(row['ko'][1]) == bool(row['en'][1])
            assert row.get('occurrences', 1) > 0


def test_pairs_keep_independent_actions_and_optional_detail():
    chapters = DATA['chapters']
    for rows in chapters.values():
        for row in rows:
            assert bool(row['ko'][1]) == bool(row['en'][1])
            if 'see' in row:
                dest, key, ko, en = row['see']
                assert dest in chapters and key and ko and en
                assert row['ko'][1] and row['en'][1]
    for lang in ('ko', 'en'):
        def prose(chapter):
            return ' '.join(r[lang][1] for r in chapters[chapter + '.html'])
        assert 'releaseFence()' in prose('request-cancel-reuse-developers')
        assert 'requestCompleted' in prose('request-queue-completion-vendors')
        assert 'stream()' in prose('reconfigure-request-validation-developers')
        assert 'RkISP1' in prose('isp-completion-conditions-developers')
        table = DATA['table'][lang][1]
        assert len(table) == 5 and all(len(row) == 3 for row in table)
        assert MODULE['table_text'](table, False).count('data-label=') == 12


@pytest.mark.parametrize('text', ['', 'sentence twice sentence'])
def test_changed_or_ambiguous_paragraph_requires_review(text):
    with pytest.raises(ValueError, match='Recheck source'):
        MODULE['once'](text, 'sentence', 'replacement', 'chapter.html')


def test_remaining_topics_preserve_bilingual_decision_points():
    edits = MODULE['EDITS'].with_name('reader-seven.json')
    chapters = json.loads(edits.read_bytes())['chapters']
    assert len(chapters) == 17
    for rows in chapters.values():
        for row in rows:
            assert bool(row['ko'][1]) == bool(row['en'][1])
            if 'see' in row:
                dest, key, ko, en = row['see']
                assert dest in chapters and key and ko and en
                assert row['ko'][1] and row['en'][1]
    for lang in ('ko', 'en'):
        for chapter, term in (
            ('first-camera-check-vendors', 'cam -l'),
            ('stream-candidates-pipeline-limits-developers', 'Adjusted'),
            ('frame-control-history-developers', 'maxDelay_'),
            ('buffer-planes-import-vendors', 'offset'),
            ('hotplug-exclusive-access-vendors', 'PRESENT'),
            ('v4l2-buffer-request-pool-vendors', 'REQBUFS'),
            ('ipa-loading-isolation-developers', 'is signed'),
        ):
            assert any(term in row[lang][1] for row in chapters[chapter + '.html'])


def test_first_read_chapters_keep_decisions_in_both_languages():
    data = json.loads(MODULE['EDITS'].with_name('first-read.json').read_bytes())
    chapters = data['chapters']
    assert len(chapters) == 13
    for lang in ('ko', 'en'):
        def prose(name):
            return ' '.join(row[lang][1] for row in chapters[name + '.html'])

        assert 'matched by CameraSensorRaw' in prose('sensor-configuration-validation-vendors')
        assert 'FrameSuccess' in prose('first-camera-check-developers')
        assert 'updateBuffers()' in prose('v4l2-buffer-request-pool-vendors')
        assert 'addBuffer()' in prose('buffer-planes-import-vendors')
        for term in ('releaseFence()', 'configure()', 'start()'):
            assert term in prose('request-queue-completion-vendors')
        for rows in chapters.values():
            for row in rows:
                before, after = row[lang]
                assert before and after
                assert '<a ' not in before and '<a ' not in after


def test_whole_book_decisions_and_labels():
    chapters = json.loads(MODULE['EDITS'].with_name('whole-book.json').read_bytes())['chapters']
    assert len(chapters) == 29
    for lang in ('ko', 'en'):
        assert 'bytesused:' in chapters['index.html'][0][lang][1]
    for lang in ('ko', 'en'):
        for chapter, terms in (
            ('first-camera-check-developers', ['validate()', 'configure()', '--strict-formats']),
            ('sensor-configuration-validation-vendors', ['exposureDelay', 'gainDelay']),
            ('ipa-loading-isolation-developers', ['loadIPA()', 'IPA initialization failure']),
            ('request-queue-completion-vendors', ['start()', 'stop()', 'Fence']),
        ):
            text = ' '.join(row[lang][1] for row in chapters[chapter + '.html'] if lang in row)
            assert all(term in text for term in terms)
        fence = chapters['fence-ownership-developers.html']
        cell, = [row['labels'][lang] for row in fence if row.get('cell')]
        assert 'Fence' in cell[1] and cell[2:] == [1, 1]


def test_bilingual_configuration_and_submission_exceptions():
    chapters = json.loads(MODULE['EDITS'].with_name('whole-book.json').read_bytes())['chapters']
    for lang in ('ko', 'en'):
        for chapter, terms in (
            ('index', ['ScalerCropMaximum', 'FrameMetadata']),
            ('runtime-diagnostics-developers', ['version: 1', 'configuration', 'software_isp', 'mode: cpu']),
            ('build-contribution-code-index-developers', ['tryCompleteRequest', 'gst_libcamera_src_negotiate']),
            ('android-hal-request-lifetime-developers', ['processCaptureRequest', 'descriptors_', 'queueRequest']),
            ('sensor-configuration-validation-vendors', ['CROP_BOUNDS', 'CROP_DEFAULT']),
            ('gstreamer-negotiation-developers', ['30fps', 'FrameDurationLimits']),
        ):
            rows = chapters[chapter + '.html']
            assert any(all(term in row[lang][1] for term in terms) for row in rows if lang in row)


def test_download_sources_only_differ_in_markdown_escaping():
    chapters = json.loads(MODULE['EDITS'].with_name('whole-book.json').read_bytes())['chapters']
    for rows in chapters.values():
        for row in rows:
            for lang, source in row.get('download_source', {}).items():
                plain = source.replace(r'\_', '_').replace(r'\~', '~')
                assert plain == MODULE['markdown'](row[lang][0])
