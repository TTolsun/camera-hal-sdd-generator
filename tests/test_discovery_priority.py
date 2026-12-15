import json

import pytest

from sdd.cli_agent import build_prompt
from sdd.design_study.priority import _SCHEMA, _SYSTEM, prioritize


def routes(n):
    return [{"question": f'제약 "{i:02}"\n다음', "files": {f"src/{i:02}.h": ["secret"]}}
            for i in range(n)]


def wire(payload):
    return len(build_prompt(_SYSTEM, json.dumps(payload, ensure_ascii=False), _SCHEMA))


def budget_for(n):
    return wire({"routes": [{"id": i, "question": r["question"], "files": list(r["files"])}
                            for i, r in enumerate(routes(n))]})


def test_small_input_no_call():
    for n in range(6):
        assert prioritize(routes(n), None, 1) == list(range(n))


def test_hierarchical_comparison_preserves_ids_without_anchors():
    calls = []
    budget = budget_for(12)

    def ask(system, payload, schema):
        assert wire(payload) <= budget
        assert "secret" not in str(payload)
        ids = [row["id"] for row in payload["routes"]]
        calls.append(ids)
        return {"ids": ids[-5:]}

    assert prioritize(routes(39), ask, budget) == [34, 35, 36, 37, 38]
    assert calls[0] == list(range(12))
    assert len(calls) > 4
    assert set().union(*calls) == set(range(39))


def test_final_ranking_includes_short_tail():
    calls = []

    def ask(system, payload, schema):
        calls.append([row["id"] for row in payload["routes"]])
        return {"ids": calls[-1][-1:]}

    assert prioritize(routes(8), ask, budget_for(6)) == [7]
    assert calls == [list(range(6)), [5, 6, 7]]


@pytest.mark.parametrize("ids", [[], [0, 0], [0.0], [False], [-1], [6], list(range(6))])
def test_only_current_batch_unique_integers(ids):
    with pytest.raises(ValueError):
        prioritize(routes(8), lambda *args: {"ids": ids}, budget_for(6))


@pytest.mark.parametrize("budget", [1, budget_for(5)])
def test_impossible_budget_fails_before_repeating(budget):
    with pytest.raises(ValueError, match="CLI"):
        prioritize(routes(8), None, budget)
