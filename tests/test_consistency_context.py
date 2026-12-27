"""Automatic review evidence must remain local to the claim and source revision."""
import subprocess

import pytest

from sdd.consistency import batches, request, wire_payload
from sdd.consistency_context import enrich
from sdd.facts.model import ClassInfo, KnowledgeModel, Location, Method


def sample(text):
    return dict(document='guide.md', language='ko', text=text, evidence=[])


def test_declaration_and_guard_are_pinned_to_the_definition(tmp_path):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(tmp_path), *args], text=True).strip()

    git('init', '-q')
    header = tmp_path/'device.h'
    header.write_text('int submit(int count,\n           bool allow = false);\nint unrelated();\n')
    (tmp_path/'device.cpp').write_text(
        'int submit(int count, bool allow) {\n    if (!allow) return -1;\n    return count;\n}\n')
    git('add', '.')
    git('-c', 'user.name=test', '-c', 'user.email=test@example.org', 'commit', '-qm', 'base')
    model = KnowledgeModel(meta={'source_commit': git('rev-parse', 'HEAD')})
    model.classes['Device'] = ClassInfo('Device', methods=[
        Method('submit', loc=Location('device.h', 1), def_loc=Location('device.cpp', 1))])
    header.write_text('int submit(int count, bool allow = true);')
    sources = {'s': dict(file='device.cpp', line=3, text='    return count;')}
    claims = {'a': dict(sample('submit은 count를 반환합니다.'), evidence=['s']),
              'b': dict(sample('Different call.'), evidence=['s'])}
    enrich(claims, sources, {}, model, tmp_path)
    original, guard, declaration = claims['a']['evidence']
    assert original == 's' and claims['b']['evidence'] == ['s']
    assert sources[guard]['text'].endswith('if (!allow) return -1;')
    assert sources[declaration]['text'] == 'int submit(int count,\n           bool allow = false);'
    assert sources[declaration]['line'] == 1
    for commit, text in [('f'*40, '    return count;'), (git('rev-parse', 'HEAD'), 'wrong excerpt')]:
        model.meta['source_commit'] = commit
        sources['s']['text'] = text
        claims['a']['evidence'] = ['s']
        enrich(claims, sources, {}, model, tmp_path)
        assert claims['a']['evidence'] == ['s']


def test_steps_adjacent_conditions_and_mermaid_are_not_source_quotes(tmp_cfg):
    tmp_cfg.sdd_dir.mkdir(parents=True)
    page = tmp_cfg.sdd_dir/'guide.md'
    body = """## Order

1. Reject null.
2. Check the fence.
3. Check the stream.

## Submit

Only after validation.

The diagram below shows submit.

### Order

~~~mermaid
flowchart LR
A --> B
~~~

## Unrelated
~~~mermaid
flowchart LR
B --> C
~~~
"""
    page.write_text('---\nsource_commit: '+'a'*40+'\n---\n\n'+body, encoding='utf8')
    model = KnowledgeModel(meta={'source_commit': 'a'*40})
    group = dict(id='review', documents=['guide.md'], primary='guide.md', match='diagram')
    data = request(tmp_cfg, model, group)
    wire = wire_payload(next(iter(batches(data))))
    notes = list(wire['document_context'].values())
    assert [n['kind'] for n in notes] == ['paragraph', 'figure']
    assert 'Only after' in notes[0]['text']
    assert 'A --> B' in notes[1]['text'] and 'B --> C' not in notes[1]['text']
    assert not wire['sources']
    claims = {'ko': sample('Check the stream.'),
              'en': dict(sample('Translated.'), translation_of='ko', language='en')}
    context = enrich(claims, {}, {'guide.md': body}, model, tmp_cfg.source_root)
    assert claims['ko']['reading_context'] == claims['en']['reading_context']
    ref = claims['ko']['reading_context'][0]
    assert context[ref]['text'] == '1. Reject null.\n2. Check the fence.'


@pytest.mark.parametrize('body', [
    'Only if idle.\n\n## Next\n\nSubmit.',
    'Only if idle.\n\nSubmit.\n\nSubmit.',
    'Only if idle.\n\n~~~cpp\nSubmit.\n~~~',
    'Unrelated opening.\n\nSubmit.',
    'Only if idle.\n\nSubmit.\n\nOnly if idle.'.replace('Only if idle.', 'x'*610),
])
def test_do_not_guess_neighbors(tmp_cfg, body):
    assert not enrich({'a': sample('Submit.')}, {}, {'guide.md': body},
                      KnowledgeModel(), tmp_cfg.source_root)


def test_batch_excludes_other_documents_and_respects_input_limit():
    claims = {'a': sample('See diagram below.'), 'b': dict(sample('See diagram below.'), document='other.md')}
    docs = {c['document']: c['text']+'\n\n~~~mermaid\nflowchart LR\n'+k+' --> end\n~~~'
            for k, c in claims.items()}
    context = enrich(claims, {}, docs, KnowledgeModel(), None)
    payload = dict(contract=dict(primary='guide.md'), sources={}, claims=claims, document_context=context)
    first, second = batches(payload, size=1)
    assert len(first['document_context']) == 1
    assert len(second['document_context']) == 2  # primary peer and target
    with pytest.raises(ValueError, match='budget'):
        list(batches(payload, size=1, max_input_chars=1))


@pytest.mark.parametrize('marker', ['-', '+', '*'])
def test_compact_conditions_follow_translated_claim_without_becoming_evidence(marker):
    block = f'{marker} Reject disconnected devices.\n{marker} Reject an empty submission.'
    claims = {'ko': sample('Reject an empty submission.'),
              'en': dict(sample('Peer.'), translation_of='ko', language='en')}
    notes = enrich(claims, {}, {'guide.md': block + '\n\n## Another path\n- Ignore.'},
                   KnowledgeModel(), None)
    assert claims['ko']['reading_context'] == claims['en']['reading_context']
    assert list(notes.values()) == [dict(document='guide.md', kind='bullet_list', text=block)]
    assert not claims['ko']['evidence']


def test_skip_full_oversized_or_ambiguous_bullet_context():
    block = '- Keep an empty handle empty.\n- Return on failure.'
    for text, body in [(block, block), ('Return on failure.', block + 'x' * 1200),
                       ('Return on failure.', block + '\n\n' + block)]:
        assert not enrich({'a': sample(text)}, {}, {'guide.md': body}, KnowledgeModel(), None)


@pytest.mark.parametrize('other', ['+ Separate.', '* Separate.', '  - Nested.', '---'])
def test_bullet_context_stops_on_different_marker_or_depth(other):
    body = '- Reject invalid input.\n' + other
    assert not enrich({'a': sample('Reject invalid input.')},
                      {}, {'guide.md': body}, KnowledgeModel(), None)
