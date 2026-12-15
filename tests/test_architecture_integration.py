"""Exercise the investigation, synthesis, review and publication boundary offline."""
from copy import deepcopy
import json
from types import SimpleNamespace as NS

import pytest

from sdd.design_study import followup, integration
from sdd.design_study.__main__ import save


_FIRST = "submit();\n"
_NEXT = "if (stopped) cancel();\n"
_COMMIT = "a" * 40


def _concept(name, quote, **source):
    return dict(name=name, principle=name, example=name, limit="정적 분석",
                evidence=[dict(quote=quote, **source)])


@pytest.fixture
def study(tmp_path, monkeypatch):
    args = NS(repo=tmp_path, commit=_COMMIT, out=tmp_path, gap_passes=3, rounds=2)
    cfg = NS(agent=NS(max_input_chars=24000), visuals=NS(max_nodes=4))
    review = NS(agent=NS(max_input_chars=30000))
    initial = [_concept("요청 제출", "submit();", file="a.cpp")]
    seen = {"a.cpp": [[0, len(_FIRST)]]}
    snapshot = dict(source_commit=_COMMIT, files={"a.cpp": dict(symbols=["cancel"], includes=[])})
    state = NS(args=args, initial=initial, snapshot=snapshot, calls=[], answers=[], issues=[], extra_gaps=[])

    def corpus(repo, commit, paths, mode):
        assert (repo, commit, paths, mode) == (tmp_path, _COMMIT, ["a.cpp"], "source")
        return {"a.cpp": _FIRST + _NEXT}

    monkeypatch.setattr(integration, "corpus", corpus)
    monkeypatch.setattr(followup, "corpus", corpus)

    def caller(agent, folder):
        def ask(system, payload, schema):
            state.calls.append((folder.name, deepcopy(payload)))
            if folder.name == "review":
                assert agent is review.agent
                return dict(issues=state.issues.pop(0), rationale="발췌와 대조했습니다.")
            assert agent is cfg.agent
            if "candidates" in payload:
                return dict(picks=[dict(id=1, anchors=["cancel"])])
            if "windows" in payload:
                assert payload["windows"] == [dict(id=1, text=_NEXT)]
                return dict(concepts=state.answers, remaining="" if state.answers else "취소 조건 미확인")
            assert folder.name == "synthesis" and "집필 규칙" in system
            model = dict(purpose="요청을 처리합니다.", relations=[],
                         components=[dict(name="접수", responsibility="요청을 받습니다.", concepts=[1])],
                         gaps=[dict(question="언제 취소하나요?", reason="조건 미확인", concepts=[1],
                                    terms=["cancel"])])
            model["gaps"].extend(state.extra_gaps)
            if len(payload["concepts"]) == 2:
                model["gaps"] = []
                model["components"].append(dict(name="취소", responsibility="처리를 취소합니다.", concepts=[2]))
                model["relations"].append(dict(source=1, target=2, contract="요청 취소",
                                               condition="정지 시", concepts=[1, 2]))
            if payload["issues"]:
                model["purpose"] = "정지하면 요청을 취소합니다."
            return model
        return ask

    state.run = lambda: integration.integrate(args, cfg, review, caller, save, snapshot, initial, seen, "집필 규칙")
    state.read = lambda name: json.loads((tmp_path / name).read_text(encoding="utf-8"))
    return state


def test_reintegrate_unread_evidence_and_repair_after_independent_review(study):
    study.answers = [_concept("요청 취소", "if (stopped) cancel();", id=1)]
    study.issues = [["정지 조건을 밝히세요."], []]
    model, concepts, offsets = study.run()
    assert offsets == [[0], [len(_FIRST)]]
    assert len(study.initial) == 1 and concepts[1]["followup"] == 1
    assert concepts[1]["evidence"] == [dict(file="a.cpp", quote=_NEXT.strip())]
    coverage = study.read("integration/coverage.json")
    assert coverage["stop"] == "no_questions"
    assert coverage["ranges"]["a.cpp"] == [[0, len(_FIRST)], [len(_FIRST), len(_FIRST + _NEXT)]]
    first, merged, repaired = [payload for stage, payload in study.calls if stage == "synthesis"]
    assert first["previous"] is None
    assert merged["previous"]["gaps"] and merged["findings"][0]["added"] == [2]
    assert repaired["issues"] == ["정지 조건을 밝히세요."] and not repaired["previous"]["gaps"]
    reviews = [payload for stage, payload in study.calls if stage == "review"]
    assert len(reviews) == 2
    assert reviews[0]["excerpts"] == {"a.cpp": [_FIRST, _NEXT]}
    assert reviews[1]["model"] == model == study.read("architecture.json")["model"]
    article = (study.args.out / "architecture.md").read_text(encoding="utf-8")
    assert "mermaid" in article and "정지하면" in article and article == reviews[1]["article"]


def test_no_new_evidence_stops_without_losing_question(study):
    study.issues = [[]]
    model, concepts, _ = study.run()
    assert model["gaps"] and concepts == study.initial
    assert study.read("architecture.json")["stop"] == "no_new_evidence"
    assert study.read("integration/coverage.json")["findings"][0]["remaining"] == "취소 조건 미확인"
    assert not (study.args.out / "integration/pass-2").exists()


def test_failed_review_preserves_verdict_and_blocks_output(study):
    study.issues = [["근거 부족"], ["미해결"]]
    assert study.run() is None
    assert study.read("integration/check-2/review.json")["issues"] == ["미해결"]
    assert not (study.args.out / "architecture.md").exists()
    assert not (study.args.out / "architecture.json").exists()


def test_extended_review_reuses_source_and_stops_at_first_pass(study):
    study.args.rounds = 4
    study.issues = [["제출 조건"], ["취소 조건"], []]
    assert study.run()
    revisions = [payload for stage, payload in study.calls if stage == "synthesis"]
    assert [p["issues"] for p in revisions] == [None, ["제출 조건"], ["취소 조건"]]
    assert revisions[1]["excerpts"] == revisions[2]["excerpts"] == {"a.cpp": [_FIRST]}
    assert not (study.args.out / "integration/check-4").exists()


def test_unseen_quote_is_not_recovered_from_outside_reviewed_window(study):
    study.args.gap_passes = 0
    study.initial[0]["evidence"][0]["quote"] = "cancel();"
    with pytest.raises(ValueError, match="조사 범위"):
        study.run()
    assert [stage for stage, _ in study.calls] == ["synthesis"]


def test_snapshot_revision_must_match_before_any_call(study):
    study.snapshot["source_commit"] = "b" * 40
    with pytest.raises(ValueError, match="커밋"):
        study.run()
    assert not study.calls and not (study.args.out / "integration").exists()


def test_same_quote_rebound_to_each_original_context(study, monkeypatch):
    first, second = "if (stopped) cancel();\n", "if (expired) cancel();\n"
    monkeypatch.setattr(integration, "corpus", lambda *args: {"a.cpp": first + second})
    concepts = [_concept(name, "cancel();", file="a.cpp") for name in ("정지", "만료")]
    origins = [{"a.cpp": [[0, len(first)]]}, {"a.cpp": [[len(first), len(first + second)]]}]
    excerpts, offsets = integration._excerpts(study.args, concepts, origins, 1000)
    assert excerpts == {"a.cpp": [first, second]}
    assert offsets == [[first.index("cancel")], [len(first) + second.index("cancel")]]


def test_sibling_questions_share_pre_pass_coverage_even_with_one_worker(study):
    study.args.jobs = 1
    study.extra_gaps = [dict(question="정지하면 어떻게 되나요?", reason="정지 처리 미확인",
                             concepts=[1], terms=["stopped"])]
    study.answers = [_concept("요청 취소", "cancel();", id=1)]
    study.issues = [[]]
    _, concepts, _ = study.run()
    reads = [(stage, payload["windows"]) for stage, payload in study.calls if "windows" in payload]
    assert reads == [(f"question-{i}", [dict(id=1, text=_NEXT)]) for i in (1, 2)]
    assert len(concepts) == 2
    findings = study.read("integration/coverage.json")["findings"]
    assert [f["added"] for f in findings] == [[2], []]
    assert findings[1]["remaining"]
