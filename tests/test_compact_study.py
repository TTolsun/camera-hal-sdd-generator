from types import SimpleNamespace
import json

import pytest

from sdd.design_study import __main__ as study
from sdd.design_study.author import DraftError
from sdd.design_study.compact import repair
from sdd.design_study.concepts import discover_batch


def section(title):
    return dict(heading=title, lead="값", explanation="본문", findings=[1],
                nodes=["입력", "출력"], edges=[dict(start=1, end=2, label="전송")], visual_reason="흐름")


@pytest.mark.parametrize("error", ["isolated", "markup", "visual", "limit"])
def test_round_trip_with_one_analysis_and_blind_review(tmp_path, monkeypatch, error):
    (tmp_path / "README.md").write_text("1. 쉽게", encoding="utf8")
    cfg = SimpleNamespace(agent=SimpleNamespace(label="writer"), style_dir=tmp_path, visuals=SimpleNamespace(max_nodes=3))
    review = SimpleNamespace(agent=SimpleNamespace(label="judge"))
    args = SimpleNamespace(commit="abc", out=tmp_path / "trial", mode="source", compact=True, rounds=2)
    draft = dict(title="흐름", plan="설계", sections=[section("입력"), section("처리")])
    if error == "isolated":
        draft["sections"][1]["nodes"].append("고립")
    if error == "markup":
        draft["sections"][1]["explanation"] = "`a`"
    if error == "limit":
        draft["sections"][1]["nodes"].extend(["3", "4"])
    calls = []

    def caller(profile, folder):
        def ask(system, data, schema):
            calls.append(profile.label)
            if profile.label == "writer":
                assert "SECRET" not in str(data)
                if "previous" in data:
                    assert data["feedback"] and data["previous"] == draft
                    return dict(title="흐름", changes=[dict(number=2, section=section("수정"))])
                return dict(draft=draft, knowledge=dict(problem="문제", unknowns=[],
                            concepts=[dict(name="저장", role="기록", files=["a.cpp"])],
                            findings=[dict(kind="implementation", claim="값", files=["a.cpp"], counterexample="없음")]))
            if "answers" not in data:
                assert set(data) == {"article", "task"} and data["task"] == "SECRET"
                return dict(solved=True, answer="값", basis="입력", role="개발자")
            fail = "수정" not in data["article"]
            return dict(task_1=dict(outcome="visual" if fail else "pass", file="a.cpp", resolved=True,
                                    reason="검사", revision="그림 보완" if fail else ""))
        return ask

    monkeypatch.setattr(study, "caller", caller)
    def execute():
        return study.study(args, cfg, review, dict(goal="흐름", tasks=["SECRET"]),
                           prepared=({"a.cpp": "int n;"}, {}, None))

    if error == "limit":
        with pytest.raises(ValueError, match="노드"):
            execute()
        assert calls == ["writer"]
        return
    assert execute()
    assert calls.count("writer") == 2
    assert calls.count("judge") == (4 if error == "visual" else 2)
    final = json.loads((args.out / "2/draft.json").read_bytes())
    assert final["sections"] == [section("입력"), section("수정")]


def test_duplicate_changes_do_not_mutate_original():
    draft = dict(title="원문", sections=[section("원문")])
    change = dict(number=1, section=section("새 절"))
    with pytest.raises(DraftError):
        repair(draft, {}, "", "", lambda *_: dict(title="새 글", changes=[change, change]), "", 3)
    assert draft["sections"][0]["heading"] == "원문"


def test_batched_discovery_validates_quotes_per_group():
    groups = {k: dict(windows={k: "int sample;"}) for k in ("a.cpp", "b.cpp")}

    def answer(path):
        return dict(concepts=[dict(name=n, principle="값", example="예", limit="범위",
                                   evidence=[dict(file=path, quote="int sample;")]) for n in ("1", "2")])
    assert len(discover_batch(groups, lambda *_: {k: answer(k) for k in groups})) == 2
    with pytest.raises(ValueError):
        discover_batch(groups, lambda *_: {k: answer("a.cpp") for k in groups})
