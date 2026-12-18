"""Conservative CI routing from complete Git trees, without a file-list API."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess


DOC_PARENTS = {'docs', 'docs/concepts', 'docs/reference', 'docs/records', 'docs/libcamera'}
POLICY = {'docs/concepts/site.md', 'docs/concepts/reader-quality.md',
          'docs/concepts/publication-inputs.md'}
SHA = re.compile(r'(?:[0-9a-f]{40}|[0-9a-f]{64})\Z')


def documentation(path):
    value = PurePosixPath(path)
    if (not path or value.as_posix() != path or value.is_absolute() or
            any(p in {'.', '..'} for p in value.parts) or
            any(ord(c) < 32 or c in '\\:' for c in path) or path in POLICY or
            value.name in {'AGENTS.md', 'CLAUDE.md', 'DESIGN.md'}):
        return False
    return path in {'README.md', 'ci/README.md'} or (
        value.suffix == '.md' and value.parent.as_posix() in DOC_PARENTS)


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE)


def entries(raw):
    """--no-renames represents both sides of a rename as independent paths."""
    chunks = raw.split(b'\0')
    if chunks.pop() != b'' or len(chunks) % 2:
        raise ValueError('Malformed Git raw diff')
    result = []
    for index in range(0, len(chunks), 2):
        fields = chunks[index].decode('ascii').split()
        if (len(fields) != 5 or not fields[0].startswith(':') or
                not SHA.fullmatch(fields[2]) or not SHA.fullmatch(fields[3])):
            raise ValueError('Malformed Git raw entry')
        result.append(dict(path=chunks[index+1].decode('utf-8'), old_mode=fields[0][1:],
                           new_mode=fields[1], status=fields[4]))
    return result


def classify(changes):
    if not changes:
        return 'full', 'empty-diff'
    for item in changes:
        if (item['status'] not in {'A', 'M', 'D'} or
                {item['old_mode'], item['new_mode']} - {'100644', '000000'} or
                not documentation(item['path'])):
            return 'full', 'runtime-policy-or-unknown-change'
    return 'docs', 'allowlisted-documentation-only'


def route(root, event_name, event, checkout):
    report = dict(schema=1, event=event_name, checkout=checkout, scope='full',
                  reason='explicit-or-unknown-event', base=None, head=None, changes=[])
    try:
        if not SHA.fullmatch(checkout):
            raise ValueError('Invalid checkout')
        actual = git(root, 'rev-parse', 'HEAD').decode().strip()
        if actual != checkout:
            raise ValueError('Checkout differs from event SHA')
        if event_name == 'pull_request':
            pr = event['pull_request']
            base, head = pr['base']['sha'], pr['head']['sha']
            if not all(isinstance(x, str) and SHA.fullmatch(x) for x in (base, head)):
                raise ValueError('Invalid pull request revisions')
            parents = git(root, 'show', '-s', '--format=%P', checkout).decode().split()
            if len(parents) != 2 or set(parents) != {base, head}:
                raise ValueError('Unverified pull request merge tree')
            # Inspect the entire tested merge tree against its actual base,
            # including additions, deletions, modes and both rename sides.
            report.update(base=base, head=checkout, pull_request_head=head)
        elif event_name == 'push' and event.get('ref') == 'refs/heads/main':
            base, head = event['before'], event['after']
            if head != checkout or not isinstance(base, str) or not SHA.fullmatch(base):
                raise ValueError('Invalid push revisions')
            report.update(base=base, head=head)
        else:
            return report  # Manual runs and release tags always exercise the full suite.
        raw = git(root, 'diff', '--raw', '-z', '--no-abbrev', '--no-renames',
                  '--no-ext-diff', '--no-textconv', report['base'], report['head'], '--')
        report['changes'] = entries(raw)
        report['scope'], report['reason'] = classify(report['changes'])
        report['tree'] = git(root, 'rev-parse', 'HEAD^{tree}').decode().strip()
    except (KeyError, TypeError, ValueError, UnicodeError, OSError, subprocess.CalledProcessError):
        report.update(scope='full', reason='unavailable-or-unverified-history')
    return report


def api(path):
    if not os.environ.get('GH_TOKEN'):
        raise ValueError('Missing GitHub token')
    return json.loads(subprocess.check_output(
        ['gh', 'api', f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"], timeout=15))


def test_matrix(scope):
    rows = []
    for system in ('windows-latest', 'ubuntu-latest'):
        count = 3 if scope == 'full' and system == 'windows-latest' else 1
        for shard in range(1, count + 1):
            for version in ('3.11', '3.14'):
                suffix = f'-part-{shard}' if shard > 1 else ''
                rows.append(dict(os=system, python=version, suffix=suffix,
                                 part=f'{shard}/{count}',
                                 name=f'test ({system}, {version}){suffix}'))
    return rows


def verified_jobs(jobs, marker, scope):
    expected = {row['name'] for row in test_matrix(scope)}
    required = {marker, 'Publication pre-merge integration', 'Full regression suite'}
    if scope == 'docs':
        required = {marker, 'Documentation validation'}
    passed = {job['name'] for job in jobs if job['conclusion'] == 'success'
              and required <= {step['name'] for step in job['steps']
                               if step['conclusion'] == 'success'}}
    return passed == expected


def reuse_main(report, request=api):
    """Only a merged PR with successful checks for this exact tree can skip main."""
    required = report['scope']
    report.update(scope='full', reason='no-verified-pr')
    if not report.get('tree') or not report['changes']:
        return
    try:
        prs = request(f"commits/{report['head']}/pulls")
        merged = [pr for pr in prs if pr['merged_at'] and pr['base']['ref'] == 'main'
                  and pr['merge_commit_sha'] == report['head']]
        if len(merged) != 1:
            return
        pr = merged[0]
        head = pr['head']['sha']
        if not SHA.fullmatch(head):
            return
        marker = f"Verified PR {pr['number']} tree {report['tree']}"
        runs = request(f'actions/workflows/tests.yml/runs?event=pull_request&head_sha={head}')
        run = next((r for r in runs['workflow_runs'] if r['head_sha'] == head
                    and r['event'] == 'pull_request' and r['path'] == '.github/workflows/tests.yml'), None)
        if not run or run['status'] != 'completed' or run['conclusion'] != 'success':
            return
        attempt = f"actions/runs/{run['id']}/attempts/{run['run_attempt']}"
        jobs = request(attempt + '/jobs')['jobs']
        if verified_jobs(jobs, marker, required):
            report.update(scope='reuse', reason='verified-pr-tree', validation=required,
                          pr=pr['number'], run_id=run['id'], attempt=run['run_attempt'])
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        report['reason'] = 'pr-evidence-unavailable'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('build/ci/scope.json'))
    args = parser.parse_args()
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8'))
    result = route(Path.cwd(), os.environ['GITHUB_EVENT_NAME'], event, os.environ['GITHUB_SHA'])
    if result['event'] == 'push' and event.get('ref') == 'refs/heads/main':
        reuse_main(result)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=True, indent=2)+'\n', encoding='utf-8')
    if output := os.environ.get('GITHUB_OUTPUT'):
        with open(output, 'a', encoding='utf-8') as stream:
            stream.write('scope='+result['scope']+'\n')
            stream.write('matrix='+json.dumps({'include': test_matrix(result['scope'])})+'\n')
            if result['event'] == 'pull_request' and result.get('tree'):
                stream.write('tree='+result['tree']+'\n')
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(summary, 'a', encoding='utf-8') as stream:
            stream.write(f"CI scope: **{result['scope']}**; reason: `{result['reason']}`; "
                         f"changed entries: {len(result['changes'])}.\n")
            if result['scope'] == 'reuse':
                stream.write(f"Reused PR #{result['pr']} run {result['run_id']} "
                             f"attempt {result['attempt']} for tree `{result['tree']}`.\n")
    print(json.dumps(result, ensure_ascii=True))


if __name__ == '__main__':
    main()
