"""Fixed tasks precede output and candidate judgments; no real-person results."""
import copy

import pytest

from sdd.reader_scope import candidate, configuration_errors, report
from sdd.evidence import fingerprint
from sdd.design_reuse import topic_inputs


def scope():
    return {'revision': 1, 'change_reason': 'Initial fixed reader task.',
            'tasks': [{'id': 'adoption', 'goal': 'Find inputs and ownership.',
                       'completion': 'Reach both answer and its conditions.', 'requirements': ['inputs']}],
            'optional': [{'id': 'registers', 'location': 'detail.md#registers', 'reason': 'Hardware detail.'}],
            'excluded': [{'id': 'all-functions', 'reason': 'Not required for the adoption task.'}],
            'removed_requirements': []}


def section():
    return {'id': 'guide', 'reader_profile': 'vendor', 'reader_scope': scope(),
            'design_requirements': [{'id': 'inputs', 'question': 'What inputs?'}],
            'design_topics': [{'id': 'input-flow', 'covers': ['inputs']}]}


def test_task_can_own_specific_review_criteria(tmp_cfg):
    from sdd import reader_tasks, first_read
    from sdd.editorial import READER_GOALS

    sec = section()
    task = sec["reader_scope"]["tasks"][0]
    task["criteria"] = ["value", "structure"]
    assert not configuration_errors(sec)
    plan = reader_tasks.plan(sec, tmp_cfg)
    assert plan["criteria"] == {"value": [1], "structure": [1]}
    assert READER_GOALS["value"] in reader_tasks.owner_guidance(sec, tmp_cfg)
    goals = first_read.verdict_schema(plan["criteria"])["properties"]["goals"]["properties"]
    assert "outside" not in goals["structure"]["properties"]["status"]["enum"]
    assert "outside" in goals["frame"]["properties"]["status"]["enum"]
    for invalid in ([], ["frame", "frame"], ["unknown"]):
        task["criteria"] = invalid
        assert configuration_errors(sec)


def test_shared_criterion_requires_evidence_for_each_task():
    from jsonschema import validate
    from jsonschema.exceptions import ValidationError
    from sdd import first_read

    item = dict(role="developer", reader="신입", questions=["누가 접수하나?", "누가 알리나?"],
                completion=[], criteria={"frame": [1, 2]})
    page = "관리자가 접수하고 장치가 알립니다."
    rows = [dict(answer=q, quotes=[q], obstacle="", reading="clear") for q in ("관리자가", "장치가")]
    met = dict(status="met", quote="관리자가", reason="접수 주체")
    goals = {key: met for key in ("value", "structure", "design", "newcomer", "frame_1")}
    verdict = dict(assessment="검토", findings=[], goals=goals)
    schema = first_read.verdict_schema(item["criteria"])
    with pytest.raises(ValidationError):
        validate(verdict, schema)
    for status, quote, passed in (("blocked", "장치가", False), ("met", "없는 근거", False),
                                  ("met", "장치가", True)):
        goals["frame_2"] = dict(status=status, quote=quote, reason="통지 주체")
        validate(verdict, schema)
        def check(*_):
            return dict(decisions=[dict(finding=1, question=2, cause="uncertain",
                                        quotes=["장치가"], reason="두 번째 과업")])
        result = first_read.assess(item, page, {}, lambda *_: dict(answers=rows), lambda *_: verdict, check)
        assert result["passed"] is passed


def decision(disposition='required'):
    return {'kind': 'add_topic', 'requirement': {'id': 'inputs'},
            'topic': {'sources': [{'id': 'condition'}]},
            'scope_decision': {'disposition': disposition, 'task': 'adoption',
                               'unmet_need': 'The required input exception is absent.',
                               'existing_topics': ['input-flow'], 'evidence': ['condition'], 'detail': ''}}


def test_missing_and_exception_remain_required_but_details_and_duplicates_do_not_grow_intro(sample_model):
    sec = section()
    assert not configuration_errors(sec)
    missing = report(sec, [{'id': 'inputs', 'status': 'missing', 'topics': []}], sample_model)
    assert missing['tasks'][0]['unresolved'] == ['inputs']
    assert missing['structural'] == 'incomplete'
    assert candidate(sec, decision())['disposition'] == 'required'
    for disposition in ('optional-detail', 'already-covered', 'out-of-scope', 'deferred'):
        data = decision(disposition)
        if disposition == 'optional-detail':
            data['scope_decision']['detail'] = 'detail.md#registers'
        with pytest.raises(ValueError, match='Only a required'):
            candidate(sec, data)
        data['kind'] = 'needs_review'
        data['scope_decision']['evidence'] = ['source-window']
        assert candidate(sec, data)['disposition'] == disposition


@pytest.mark.parametrize('field,value', [('task', 'invented'), ('evidence', []), ('existing_topics', ['invented'])])
def test_insufficient_or_unbound_candidate_is_not_completion(field, value):
    data = decision()
    data['scope_decision'][field] = value
    with pytest.raises(ValueError):
        candidate(section(), data)


def test_scope_change_invalidates_completion_and_topic_reuse(sample_model):
    sec = section()
    original = fingerprint(sample_model, sec)
    inputs = topic_inputs(sample_model, sec, 'fixed policy')
    changed = copy.deepcopy(sec)
    changed['reader_scope']['revision'] = 2
    changed['reader_scope']['change_reason'] = 'Owner must also find the exception.'
    changed['reader_scope']['tasks'][0]['completion'] += ' Explain the exception.'
    assert fingerprint(sample_model, changed) != original
    assert topic_inputs(sample_model, changed, 'fixed policy') != inputs
    assert topic_inputs(sample_model, sec, 'fixed policy') == inputs


def test_already_covered_accepts_existing_statement_contract_but_not_only_a_limitation():
    sec = section()
    sec['design_topics'][0].pop('covers')
    statement = {'text': 'Fixed source-based input contract.', 'covers': ['inputs'], 'evidence': ['source']}
    sec['design_topics'][0]['statements'] = [statement]
    data = decision('already-covered')
    data.update(kind='no_gap')
    data['scope_decision']['evidence'] = ['source-window']
    assert candidate(sec, data)['disposition'] == 'already-covered'
    statement['kind'] = 'limitation'
    with pytest.raises(ValueError, match='does not cover'):
        candidate(sec, data)


def test_report_has_reachable_answers_selected_evidence_and_separate_review_states(sample_model):
    sample_model.evidence['guide/input-flow/source'] = {'text': 'fixed source'}
    sec = section()
    result = report(sec, [{'id': 'inputs', 'status': 'documented', 'topics': ['input-flow']}], sample_model)
    assert result['tasks'][0]['evidence'] == ['guide/input-flow/source']
    assert result['structural'] == 'linked'
    assert result['model_semantic'] == 'not-run' and result['human_task_test'] == 'pending'
    assert result['optional'] and result['excluded'] and result['unreviewed_scope']
    for _ in range(3):
        assert report(sec, [{'id': 'inputs', 'status': 'documented', 'topics': ['input-flow']}], sample_model) == result


def test_removing_questions_requires_explicit_revision_reason_and_removed_ids():
    import yaml
    from sdd.reader_scope import validate_change
    sec = section()
    prior = '---\n' + yaml.safe_dump({'generated_design': {'reader_scope': scope()}}) + '---\nBody'
    changed = copy.deepcopy(sec)
    changed['reader_scope']['tasks'][0]['requirements'] = ['new-question']
    with pytest.raises(ValueError, match='newer revision'):
        validate_change(prior, changed)
    changed['reader_scope'].update(revision=2, change_reason='Move old question to a detail guide.')
    with pytest.raises(ValueError, match='removed_requirements'):
        validate_change(prior, changed)
    changed['reader_scope']['removed_requirements'] = ['inputs']
    validate_change(prior, changed)
