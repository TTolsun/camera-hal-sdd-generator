"""Generation decisions must agree between preflight, execution and rendering."""
import pytest

from sdd.cli import main
from sdd.cli_agent import build_prompt
from sdd.cli_checkpoint import Capture
from sdd.facts.model import FunctionInfo, Location
from sdd.generate import Generator
from sdd.generation_run import Execution
from sdd.impact import ImpactReport, compute
from sdd.llm import Agent
from sdd.narration import Narrator
from sdd.budget import Block


@pytest.mark.parametrize('plan', [False, True])
@pytest.mark.parametrize('case', ['stale', 'unknown', 'mixed', 'empty'])
def test_preflight_before_side_effects(tmp_cfg, sample_model, monkeypatch, plan, case, capsys):
    cfg = tmp_cfg
    sample_model.save(cfg.facts_path)
    monkeypatch.setattr('sdd.extract.git_head', lambda root: 'abc123')
    args = ['--config', str(cfg.root / 'sdd.yaml'), 'generate']
    if plan:
        args.append('--plan-only')
    if case in ('unknown', 'mixed'):
        args.extend(['--sections', 'typo' if case == 'unknown' else 'feature-flags,typo'])
    else:
        report = ImpactReport('base', 'previous' if case == 'stale' else 'abc123')
        report.save(cfg.build_dir / 'impact.json')
        args.append('--from-impact')
    before = cfg.facts_path.read_bytes()
    code = main(args)
    if case == 'empty':
        assert code == 0
    else:
        assert code == 1
        assert ('커밋' if case == 'stale' else 'typo') in capsys.readouterr().err
        assert not (cfg.build_dir / 'generation-runs').exists()
    assert before == cfg.facts_path.read_bytes()
    assert not list(cfg.sdd_dir.rglob('*.md'))


def test_direct_generator_rejects_stale_report(tmp_cfg, sample_model):
    gen = Generator(tmp_cfg, sample_model, Agent(tmp_cfg.agent))
    report = ImpactReport('base', 'previous', sections={'feature-flags': []})
    with pytest.raises(ValueError, match='커밋'):
        gen.run(impact=report)
    with pytest.raises(ValueError, match='커밋'):
        gen.plan(None, report)


def test_package_coverage_does_not_claim_absent_functions(tmp_cfg, sample_model):
    tmp_cfg.sections_file.write_text(
        'sections: [{id: pkg, title: Package, kind: per-package, facts: {functions: ["*"], packages: [extra]}}]',
        encoding='utf-8')
    sample_model.functions['helper'] = FunctionInfo('helper', Location('extra/free.cpp', 9))
    report = compute(tmp_cfg, sample_model, ['extra/free.cpp'], 'base', 'abc123', non_semantic={})
    assert report.coverage['findings'][0]['name'] == 'helper'
    page, = Generator(tmp_cfg, sample_model, Agent(tmp_cfg.agent)).run(impact=report)
    assert 'extra/free.cpp' not in page.read_text(encoding='utf-8')


def test_previous_prose_is_budgeted_once_outside_evidence(tmp_cfg, sample_model):
    class Stub:
        def chat(self, system, user, **kwargs):
            self.user = user
            self.size = len(build_prompt(system, user))
            return ''

    agent = Stub()
    narrator = Narrator(tmp_cfg, sample_model, agent, lambda *args: None)
    previous = 'OLD_BODY' + 'a' * 1800
    tmp_cfg.agent.kind = 'cli'
    tmp_cfg.agent.max_input_chars = len(narrator.system) + len(narrator.section_tpl) + len(previous) + 600
    tmp_cfg.max_retries = 0
    _, omitted, _ = narrator.ask('test', {}, 'Title', [Block('fact', 'REAL_FACT', 1)], previous)
    assert not omitted and agent.user.count('OLD_BODY') == 1
    assert 'OLD_BODY' not in agent.user.split('기존 본문')[0]
    assert agent.size <= tmp_cfg.agent.max_input_chars
    _, omitted, _ = narrator.ask('test', {}, 'Title', [Block('fact', 'REAL_FACT', 1)], previous * 2)
    assert omitted == ['existing'] and 'OLD_BODY' not in agent.user and 'REAL_FACT' in agent.user


def test_wrappers_accept_chat_port_positionals(tmp_cfg):
    agent = Agent(tmp_cfg.agent)
    execution = Execution(tmp_cfg, agent)
    assert Capture(execution).chat('system', 'user', 'tag', None) == agent.chat('system', 'user', 'tag', None)
    assert execution.report['calls'][0]['tag'] == 'tag'
