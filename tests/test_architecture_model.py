from copy import deepcopy

import pytest

from sdd.design_study.architecture import synthesize


CONCEPTS = [
    dict(name="접수", group=1), dict(name="완료", group=2), dict(name="제출", group=3),
]


@pytest.fixture
def model():
    return dict(
        purpose="여러 촬영 요청을 동시에 처리합니다.",
        components=[
            dict(name="요청 관리", responsibility="요청을 접수합니다.", concepts=[1, 3]),
            dict(name="결과 통지", responsibility="결과를 돌려줍니다.", concepts=[2]),
        ],
        relations=[dict(source=1, target=2, contract="순서를 지킵니다.", condition="같은 장치", concepts=[1, 2])],
        gaps=[dict(question="취소된 요청은 어떻게 될까?", reason="취소 경로 미확인", concepts=[1, 2],
                   terms=["cancel", "complete"])],
    )


def test_reintegrate_without_renumbering_or_mutating_concepts(model):
    original = deepcopy(CONCEPTS)
    previous = synthesize(CONCEPTS, lambda *args: model)
    expanded = CONCEPTS + [dict(name="취소", group=4)]
    findings, issues = [{"resolved": False}], ["취소 처리 순서 확인"]
    calls = []

    def ask(system, payload, schema):
        calls.append(payload)
        revised = deepcopy(previous)
        revised["components"][0]["concepts"].append(4)
        return revised

    result = synthesize(expanded, ask, previous=previous, findings=findings, issues=issues)
    assert calls == [dict(concepts=[dict(c, id=i) for i, c in enumerate(expanded, 1)],
                          previous=previous, findings=findings, issues=issues)]
    assert CONCEPTS == original
    assert previous["components"][0]["concepts"] == [1, 3]
    assert result["gaps"] == previous["gaps"]


def test_no_invented_connections_or_padding(model):
    model.update(gaps=[], relations=[])
    assert synthesize(CONCEPTS, lambda *args: model) == model
    with pytest.raises(ValueError):
        synthesize([], None)


@pytest.mark.parametrize("section,fields", [
    ("components", dict(concepts=[1])),
    ("components", dict(concepts=[1, 2, 3])),
    ("components", dict(concepts=[0, 1])),
    ("components", dict(concepts=[1, 4])),
    ("components", dict(concepts=[1, 3.0])),
    ("components", dict(name="결과   통지")),
    ("components", dict(responsibility="[역할]")),
    ("relations", dict(source=2)),
    ("relations", dict(target=3)),
    ("relations", dict(target=True)),
    ("relations", dict(target=2.0)),
    ("relations", dict(concepts=[1, 3])),
    ("relations", dict(concepts=[1, 2, 1])),
    ("relations", dict(condition=" ")),
    ("gaps", dict(terms=[])),
    ("gaps", dict(terms=["취소", "취소"])),
    ("gaps", dict(concepts=[4])),
    ("gaps", dict(question=" ")),
])
def test_reject_inconsistent_architecture(model, section, fields):
    model[section][0].update(fields)
    with pytest.raises(ValueError):
        synthesize(CONCEPTS, lambda *args: model)


def test_prioritize_only_top_three_gaps(model):
    model["gaps"] = [dict(model["gaps"][0], question=f"누락 {i}") for i in range(4)]
    with pytest.raises(ValueError):
        synthesize(CONCEPTS, lambda *args: model)
