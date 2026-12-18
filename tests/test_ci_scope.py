"""Exercise CI routing against actual Git histories, including unsafe shortcuts."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('ci_scope', ROOT / 'ci/scope.py')
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], stderr=subprocess.PIPE).decode().strip()


def commit(repo, files):
    for path, value in files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if value is None:
            target.unlink()
        else:
            target.write_text(value, encoding='utf-8')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-qm', 'fixture')
    return git(repo, 'rev-parse', 'HEAD')


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, 'init', '-b', 'main')
    git(tmp_path, 'config', 'user.name', 'CI routing test')
    git(tmp_path, 'config', 'user.email', 'ci@example.invalid')
    commit(tmp_path, {'README.md': 'baseline', 'src/runtime.py': 'baseline'})
    return tmp_path


def push(repo, base):
    head = git(repo, 'rev-parse', 'HEAD')
    return scope.route(repo, 'push', dict(ref='refs/heads/main', before=base, after=head), head)


def test_real_merge_uses_entire_pr_instead_of_latest_commit(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    git(repo, 'checkout', '-qb', 'feature')
    commit(repo, {'src/runtime.py': 'changed runtime'})
    head = commit(repo, {'docs/guide.md': 'latest commit is documentation'})
    git(repo, 'checkout', 'main')
    git(repo, 'merge', '--no-ff', '-m', 'tested merge', 'feature')
    checkout = git(repo, 'rev-parse', 'HEAD')
    event = dict(pull_request=dict(base=dict(sha=base), head=dict(sha=head)))
    report = scope.route(repo, 'pull_request', event, checkout)
    assert report['scope'] == 'full'
    assert report['tree'] == git(repo, 'rev-parse', 'HEAD^{tree}')
    assert {x['path'] for x in report['changes']} == {'docs/guide.md', 'src/runtime.py'}
    # A head checkout, or a different base in the webhook, is never docs-only.
    assert scope.route(repo, 'pull_request', event, head)['scope'] == 'full'
    event['pull_request']['base']['sha'] = head
    assert scope.route(repo, 'pull_request', event, checkout)['scope'] == 'full'


def test_real_docs_pr_merge_and_push(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    git(repo, 'checkout', '-qb', 'feature')
    head = commit(repo, {'docs/records/guide.md': 'documentation'})
    git(repo, 'checkout', 'main')
    git(repo, 'merge', '--no-ff', '-m', 'tested merge', 'feature')
    checkout = git(repo, 'rev-parse', 'HEAD')
    report = scope.route(repo, 'pull_request', dict(pull_request=dict(
        base=dict(sha=base), head=dict(sha=head))), checkout)
    assert report['scope'] == 'docs'
    assert push(repo, base)['scope'] == 'docs'


@pytest.mark.parametrize('path', [
    'AGENTS.md', 'DESIGN.md', 'docs/AGENTS.md', 'docs/concepts/DESIGN.md',
    'docs/reference/CLAUDE.md', 'style/README.md', 'prompts/a.md', 'templates/a.md',
    'skills/a/SKILL.md', 'docs/inhouse/import-agent.md', 'examples/inhouse-template/README.md',
    'docs/concepts/site.md', 'docs/concepts/reader-quality.md',
    'docs/concepts/publication-inputs.md', 'docs/libcamera/records/evidence.md',
    'docs/records/evidence.json', 'docs/guide.yaml', '.github/workflows/tests.yml',
    'ci/scope.py', 'tests/test_anything.py', 'unknown.md',
])
def test_policy_execution_inputs_and_unknown_paths_require_full(path):
    assert scope.classify([dict(path=path, status='M', old_mode='100644',
                                new_mode='100644')])[0] == 'full'


@pytest.mark.parametrize('path', ['README.md', 'ci/README.md', 'docs/guide.md',
    'docs/concepts/guide.md', 'docs/reference/guide.md', 'docs/records/guide.md',
    'docs/libcamera/guide.md', 'docs/한글 guide.md'])
def test_allowlisted_documentation(path):
    assert scope.documentation(path)


def test_rename_out_of_runtime_cannot_hide_deleted_source(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    (repo / 'docs').mkdir()
    git(repo, 'mv', 'src/runtime.py', 'docs/moved.md')
    git(repo, 'commit', '-qm', 'rename')
    report = push(repo, base)
    assert report['scope'] == 'full'
    assert {x['path'] for x in report['changes']} == {'src/runtime.py', 'docs/moved.md'}


def test_docs_deletion_and_rename_are_complete(repo):
    base = commit(repo, {'docs/old.md': 'old', 'docs/remove.md': 'remove'})
    (repo / 'docs/old.md').rename(repo / 'docs/new.md')
    commit(repo, {'docs/remove.md': None})
    report = push(repo, base)
    assert report['scope'] == 'docs'
    assert {x['path'] for x in report['changes']} == {'docs/old.md', 'docs/new.md', 'docs/remove.md'}


@pytest.mark.parametrize('mode', ['100755', '120000', '160000'])
def test_nonordinary_file_modes_require_full(mode):
    assert scope.classify([dict(path='docs/guide.md', status='M',
                               old_mode='100644', new_mode=mode)])[0] == 'full'


def test_more_than_api_file_limit_and_unicode_are_not_truncated(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    files = {f'docs/guide-{i:03}.md': 'documentation' for i in range(350)}
    files['docs/한글 guide.md'] = 'text'
    files['src/zz-last.py'] = 'runtime change'
    commit(repo, files)
    report = push(repo, base)
    assert report['scope'] == 'full'
    assert len(report['changes']) == 352
    assert any(x['path'] == 'docs/한글 guide.md' for x in report['changes'])


def test_missing_history_empty_diff_manual_and_tags_fall_back_to_full(repo):
    head = git(repo, 'rev-parse', 'HEAD')
    assert push(repo, head)['reason'] == 'empty-diff'
    assert push(repo, '0' * 40)['reason'] == 'unavailable-or-unverified-history'
    assert push(repo, '--help')['scope'] == 'full'
    for event in ['workflow_dispatch', 'unknown']:
        assert scope.route(repo, event, {}, head)['scope'] == 'full'
    assert scope.route(repo, 'push', dict(ref='refs/tags/release'), head)['scope'] == 'full'
    assert scope.route(repo, 'pull_request', {}, head)['scope'] == 'full'


def test_cli_persists_selected_commits_paths_and_safe_output(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    head = commit(repo, {'docs/한글 guide.md': 'guide'})
    event = repo / 'event.json'
    event.write_text(json.dumps(dict(ref='refs/heads/main', before=base, after=head)), encoding='utf-8')
    output, summary, record = [repo / name for name in ['output', 'summary', 'record.json']]
    env = dict(os.environ, GH_TOKEN='', GITHUB_EVENT_PATH=str(event), GITHUB_EVENT_NAME='push',
               GITHUB_SHA=head, GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(summary))
    subprocess.run([sys.executable, str(ROOT / 'ci/scope.py'), '--out', str(record)],
                   cwd=repo, env=env, check=True, capture_output=True)
    result = json.loads(record.read_text(encoding='utf-8'))
    assert (result['base'], result['head'], result['scope']) == (base, head, 'full')
    assert result['changes'][0]['path'] == 'docs/한글 guide.md'
    lines = output.read_text(encoding='utf-8').splitlines()
    assert lines[0] == 'scope=full'
    assert json.loads(lines[1].removeprefix('matrix=')) == {'include': scope.test_matrix('full')}
    assert '한글' not in summary.read_text(encoding='utf-8')


def test_workflow_keeps_required_contexts_and_full_validation_with_fail_closed_routing():
    workflow = yaml.load((ROOT / '.github/workflows/tests.yml').read_text(encoding='utf-8'),
                         Loader=yaml.BaseLoader)
    assert workflow['on']['push'] == dict(branches=['main'], tags=['**'])
    assert {'pull_request', 'workflow_dispatch'} <= workflow['on'].keys()
    assert workflow['concurrency']['cancel-in-progress'] == "${{ github.event_name == 'pull_request' }}"
    assert 'github.run_id' in workflow['concurrency']['group']
    test = workflow['jobs']['test']
    assert test['needs'] == 'scope' and '!cancelled()' in test['if']
    for guard in ("needs.scope.result != 'success'", "github.event_name != 'push'",
                  "github.ref != 'refs/heads/main'", "needs.scope.outputs.scope != 'reuse'"):
        assert guard in test['if']
    assert 'fromJSON(needs.scope.outputs.matrix' in test['strategy']['matrix']
    assert 'matrix.name' in test['name']
    steps = {x.get('name'): x for x in test['steps'] if x.get('name')}
    assert "== 'success'" in steps['Require successful routing']['run']
    regression = steps['Full regression suite']['run']
    assert '--no-sync python -m pytest -q -n 4 --dist=worksteal' in regression
    assert '-p ci.shard --ci-part=${{ matrix.part }}' in regression
    assert '--junitxml=build/ci/results.xml' in regression
    assert 'test_first_merge_pipeline' in steps['Publication pre-merge integration']['run']
    assert 'test_docs_links.py' in steps['Documentation validation']['run']
    assert steps['Preserve validation evidence']['if'] == 'always()'
    assert 'matrix.suffix' in steps['Preserve validation evidence']['with']['name']


@pytest.mark.parametrize('mode', ['full', 'docs'])
def test_each_environment_covers_every_part_once(mode):
    rows = scope.test_matrix(mode)
    assert len({row['name'] for row in rows}) == len(rows) == (8 if mode == 'full' else 4)
    for system in ('windows-latest', 'ubuntu-latest'):
        for version in ('3.11', '3.14'):
            group = [r for r in rows if (r['os'], r['python']) == (system, version)]
            parts = ['1/3', '2/3', '3/3'] if mode == 'full' and system == 'windows-latest' else ['1/1']
            assert sorted(r['part'] for r in group) == parts
            assert len({r['suffix'] for r in group}) == len(parts)
            assert group[0]['name'] == f'test ({system}, {version})'


@pytest.mark.parametrize('case', ['full', 'docs', 'different-tree', 'direct', 'wrong-pr',
                                  'missing-job', 'missing-part', 'cancelled', 'skipped', 'docs-for-code',
                                  'timeout', 'wrong-head', 'malformed', 'skipped-integration'])
def test_main_requires_matching_successful_pr_matrix(case):
    report = dict(head='a'*40, tree='b'*40, changes=[{}], scope='docs' if case == 'docs' else 'full')
    pr = dict(number=42, merged_at='today', base=dict(ref='main'), head=dict(sha='c'*40),
              merge_commit_sha=report['head'])
    run = dict(id=123, run_attempt=2, head_sha=pr['head']['sha'], event='pull_request',
               path='.github/workflows/tests.yml', status='completed', conclusion='success')
    validations = ('Full regression suite', 'Publication pre-merge integration')
    if case in ('docs', 'docs-for-code'):
        validations = ('Documentation validation',)
    marker = f"Verified PR 42 tree {report['tree']}"
    jobs = [dict(name=row['name'], conclusion='success',
                 steps=[dict(name=name, conclusion='success') for name in (marker, *validations)])
            for row in scope.test_matrix(report['scope'])]
    if case == 'missing-part':
        jobs = [job for job in jobs if job['name'] != 'test (windows-latest, 3.11)-part-2']
    if case == 'different-tree':
        report['tree'] = 'd'*40
    if case == 'wrong-pr':
        pr['number'] = 43
    if case == 'missing-job':
        jobs.pop()
    if case == 'cancelled':
        run['conclusion'] = 'cancelled'
    if case == 'skipped':
        jobs[0]['steps'][1]['conclusion'] = 'skipped'
    if case == 'skipped-integration':
        jobs[-1]['steps'][2]['conclusion'] = 'skipped'
    if case == 'wrong-head':
        run['head_sha'] = 'e'*40

    def request(path):
        if case == 'timeout':
            raise subprocess.TimeoutExpired('gh', 15)
        if case == 'malformed':
            return None
        return {f"commits/{report['head']}/pulls": [] if case == 'direct' else [pr],
                f"actions/workflows/tests.yml/runs?event=pull_request&head_sha={pr['head']['sha']}":
                    dict(workflow_runs=[run]),
                'actions/runs/123/attempts/2/jobs': dict(jobs=jobs)}[path]

    scope.reuse_main(report, request)
    if case in ('full', 'docs'):
        assert (report['scope'], report['run_id'], report['validation']) == ('reuse', 123, case)
    else:
        assert report['scope'] == 'full'
