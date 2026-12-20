"""Checks for short diagrams and bounded second-pass review."""
from types import SimpleNamespace
from copy import deepcopy

import pytest
from jsonschema import validate, ValidationError

from sdd.design_study import incremental as inc


@pytest.fixture
def case():
    sources = {"a/file.cpp": "before\nif (ready)\n  execute();\n…\nreturn;",
               "b/file.cpp": "stop();"}
    edge = dict(start=1, end=2, label="준비됨", lines=[2, 3])
    graph = dict(nodes=["대기", "처리"], edges=[edge], visual_reason="준비 판단")
    sections = [dict(heading=title, lead="대기합니다.", explanation="준비되면 처리합니다.",
                     findings=[1], **inc.graph.project(graph, inc.graph.numbered(sources)[1]))
                for title in ("호출", "완료")]
    plan = {k: dict(graph=deepcopy(graph), instruction="조건 유지") for k in ("1","2")}
    return sources, plan, dict(title="준비", plan="준비", sections=sections)


def test_context_respects_file_and_excerpt_boundary(case):
    sources, plan, _ = case
    ctx, ids = inc.evidence(sources, plan, radius=100)
    assert ids == {1, 2, 3} and list(ctx) == ["a/file.cpp"]
    assert "return;" not in ctx["a/file.cpp"]


def test_short_label_is_required(case):
    _, plan, _ = case
    plan["1"]["graph"]["edges"][0]["label"] = "긴" * 25
    with pytest.raises(ValidationError):
        validate(plan["1"], inc._ENTRY)


def test_prose_repair_never_reopens_unchanged_figures(case, tmp_path, monkeypatch):
    sources, plan, draft = case
    args = SimpleNamespace(commit="a", writer="writer")
    old = inc.graph.freeze(tmp_path, "a", sources, draft, plan)
    folder = tmp_path / "fix"
    folder.mkdir()
    selected, diagrams = inc.selection(draft, [
        dict(section=2, reason="결과를 먼저", change_graph=False)])
    assert not diagrams
    def invoke(profile, path, role):
        assert role == "write"
        def write(system, data, schema):
            assert list(data["sections"]) == ["2"] and "sources" not in data
            return {"2": dict(lead="준비부터 확인하세요.", paragraphs=["기다립니다.", "준비되면 처리합니다."])}
        return write
    monkeypatch.setattr(inc, "invoke", invoke)
    new = inc.audit(args, folder, draft, sources, {}, selected, old)
    assert new["plan"] == old["plan"]
    paragraphs = {k: ["준비되면 처리합니다."] for k in old["plan"]}
    candidate, _, text = inc.author(args, folder, draft, sources, {"findings":[{}]},
                                    [], new, selected, selected, paragraphs)
    assert candidate["sections"][0] == draft["sections"][0]
    assert "기다립니다.\n\n준비되면" in text
    with pytest.raises(ValueError):
        inc.audit(args, folder, draft, {"b/file.cpp":"other"}, {}, selected, old)


def test_repair_ids_checked(case):
    _, _, draft = case
    for invalid in ([], [dict(section=0, reason="missing", change_graph=True)]):
        with pytest.raises(ValueError):
            inc.selection(draft, invalid)


def test_only_flagged_translation_changes_and_style_is_separate(monkeypatch, tmp_path):
    seen = []
    def invoke(profile, path, role):
        def ask(system, data, schema):
            if role == "translation":
                keys = list(data["fields"])
                seen.append(keys)
                if len(seen) == 1:
                    return dict(zip(keys, ["Waiting", "Release"]))
                return {keys[0]: "Wait here."}
            return dict(issues=[dict(key="paragraph_2", reason="wrong action")] if len(seen)==1 else [],
                        suggestions=["optional synonym"], rationale="checked")
        return ask
    monkeypatch.setattr(inc, "invoke", invoke)
    assert inc.translate_delta("# 대기\n\n기다립니다.\n", tmp_path, None, None)
    assert seen == [["heading_1", "paragraph_2"], ["paragraph_2"]]
    assert (tmp_path / "article.md").read_text("utf8") == "# Waiting\n\nWait here.\n"


def test_changed_graph_cannot_reuse_other_commit(case, tmp_path):
    sources, plan, draft = case
    old = inc.graph.freeze(tmp_path, "c", sources, draft, plan)
    with pytest.raises(ValueError, match="불일치"):
        inc.audit(SimpleNamespace(commit="d"), tmp_path, draft, sources, {}, [], old)


def test_multiple_repairs_for_one_section_are_merged(case):
    _, _, draft = case
    selected, diagrams = inc.selection(draft, [
        dict(section=1, reason="순서", change_graph=True),
        dict(section=1, reason="근거", change_graph=False)])
    assert selected == {"1":["순서", "근거"]}
    assert diagrams == {"1":["순서"]}


def test_linked_paragraphs_are_context_not_rewrite_targets(case):
    _, _, draft = case
    nearby = inc.related(draft, {"1"}, {"1":["선행 조건 확인"]})
    assert set(nearby) == {"2"}
    assert nearby["2"]["detail"] == draft["sections"][1]["explanation"]
    draft["sections"][1]["findings"] = [42]
    assert not inc.related(draft, {"1"}, {"1":["선행 조건"]})["2"]["detail"]
    assert inc.related(draft, {"1"}, {"1":["준비되면"]})["2"]["detail"]


def test_replay_rejects_missing_carried_figure(case, tmp_path, monkeypatch):
    import json

    sources, plan, draft = case
    inc.graph.freeze(tmp_path, "c", sources, draft, plan)
    record = SimpleNamespace(request={"user": json.dumps({"sections": {"2": {}}})},
                             raw=json.dumps({"2": {}}))
    monkeypatch.setattr("sdd.call_records.iter_records", lambda path: [record])
    inc.save(tmp_path / "delta.json", dict(prose=["2"], figures=["2"], carried=[]))
    with pytest.raises(ValueError, match="부분 교정 범위"):
        inc.verify_delta(tmp_path, "c", sources, draft, {})


def test_translation_needs_review_rationale(tmp_path, monkeypatch):
    def invoke(profile, path, role):
        if role == "translation":
            return lambda *args: {"heading_1": "Waiting", "paragraph_2": "Wait."}
        return lambda *args: dict(issues=[], suggestions=[], rationale=" ")

    monkeypatch.setattr(inc, "invoke", invoke)
    with pytest.raises(ValidationError, match="rationale"):
        inc.translate_delta("# 대기\n\n기다립니다.\n", tmp_path, None, None)
    assert not (tmp_path / "article.md").exists()


def test_unchanged_files_in_another_order_cannot_rebind_evidence(case, tmp_path):
    sources, plan, draft = case
    prior = inc.graph.freeze(tmp_path, "c", sources, draft, plan)
    reordered = dict(reversed(list(sources.items())))
    assert reordered == sources
    with pytest.raises(ValueError, match="발췌 순서"):
        inc.audit(SimpleNamespace(commit="c"), tmp_path / "fix", draft, reordered, {}, [], prior)


def test_unchanged_figure_must_match_the_reviewed_input(case, tmp_path):
    sources, plan, draft = case
    prior = inc.graph.freeze(tmp_path, "c", sources, draft, plan)
    draft["sections"][1]["edges"][0]["label"] = "준비 실패"
    with pytest.raises(ValueError, match="교정 입력"):
        inc.audit(SimpleNamespace(commit="c"), tmp_path / "fix", draft, sources, {}, [], prior)


def test_replay_checks_original_instruction_and_text(case, tmp_path, monkeypatch):
    import json

    sources, plan, draft = case
    knowledge = {"findings": [{}]}
    inc.graph.freeze(tmp_path, "c", sources, draft, plan)
    rows = {}
    for key, row in plan.items():
        section = draft["sections"][int(key) - 1]
        rows[key] = {k: section[k] for k in ("heading", "lead", "explanation")}
        rows[key].update(instruction=row["instruction"],
                         figure=inc.graph.project(row["graph"], inc.graph.numbered(sources)[1]))
    paragraphs = {k: [v["explanation"]] for k, v in rows.items()}
    raw = {k: dict(lead=v["lead"], paragraphs=paragraphs[k]) for k, v in rows.items()}
    record = SimpleNamespace(request={"user": json.dumps({"sections": rows})}, raw=json.dumps(raw))
    monkeypatch.setattr("sdd.call_records.iter_records", lambda path: [record])
    inc.save(tmp_path / "delta.json", dict(prose=list(rows), figures=list(rows), carried=[]))
    inc.save(tmp_path / "knowledge.json", knowledge)
    inc.save(tmp_path / "paragraphs.json", paragraphs)
    inc.save(tmp_path / "draft.json", draft)
    (tmp_path / "article.md").write_text(inc.render(draft, paragraphs), encoding="utf8")
    assert inc.verify_delta(tmp_path, "c", sources, draft, knowledge) == draft
    for key in ("instruction", "explanation"):
        changed = deepcopy(rows)
        changed["1"][key] = "다른 요청"
        record.request["user"] = json.dumps({"sections": changed})
        with pytest.raises(ValueError, match="불일치"):
            inc.verify_delta(tmp_path, "c", sources, draft, knowledge)


def test_reused_call_requires_exact_payload_order_and_schema(monkeypatch):
    import json
    from sdd.design_study import review_checkpoint as archive

    data = {"ged": "원문", "common": "호출"}
    schema = {"type": "object"}
    request = dict(system="review", user=json.dumps(data, ensure_ascii=False), response_schema=schema)
    record = SimpleNamespace(request=request)
    accepted = []
    monkeypatch.setattr(archive, "verified_response", lambda *args: accepted.append(args))
    archive.verified_call(record, None, None, "review", data, schema)
    for args in [(record, "review", dict(reversed(list(data.items()))), schema),
                 (record, "review", data, {}), (record, "write", data, schema),
                 (None, "review", data, schema)]:
        with pytest.raises(ValueError):
            archive.verified_call(args[0], None, None, *args[1:])
    assert len(accepted) == 1



@pytest.mark.parametrize("passes", [True, False])
def test_final_prose_fix_preserves_other_paragraphs_and_figures(case, tmp_path, monkeypatch, passes):
    sources, _, draft = case
    draft["sections"][1]["explanation"] = "처리됩니다. 실패하면 10ms 뒤 반환합니다."
    old = deepcopy(draft)
    paragraphs = {"1": ["준비되면 처리합니다."], "2": ["처리됩니다.", "실패하면 10ms 뒤 반환합니다."]}
    calls = []
    def invoke(profile, folder, role):
        assert role == "copyedit"
        def ask(system, data, schema):
            assert list(data) == ["2.1"]
            calls.append(role)
            return {"2.1": "소비자가 처리합니다."}
        return ask
    def assess(args, folder, article, evidence, tasks, **kw):
        assert evidence == sources and kw["original"] == old
        assert kw["draft"]["sections"][0] == old["sections"][0]
        assert "소비자가 처리합니다.\n\n실패하면 10ms 뒤 반환합니다." in article
        assert article.count("```mermaid") == 2
        calls.append("assess")
        return {"passed": passes, "evaluations": {}}
    def final(*args):
        calls.append("final")
        return {"passed": True}
    monkeypatch.setattr(inc, "invoke", invoke)
    monkeypatch.setattr(inc, "assess", assess)
    monkeypatch.setattr("sdd.design_study.revision_review.final_review", final)
    result = inc.repair_passage(SimpleNamespace(writer="writer"), tmp_path, draft, {"findings": [{}]},
                                sources, ["과제"], paragraphs,
                                [dict(kind="prose", quote="처리됩니다.", reason="주체가 모호함")])
    assert inc.read(result / "status.json")["passed"] is passes
    assert draft == old
    assert calls == (["copyedit", "assess", "final"] if passes else ["copyedit", "assess"])


def test_no_blind_copyedit_on_source_or_ambiguous_defect(case, tmp_path):
    sources, _, draft = case
    def edit(kind):
        return inc.repair_passage(None, tmp_path, draft, {}, sources, [], None,
                                  [dict(kind=kind, quote="대기합니다.", reason="확인")])
    for kind in ("figure", "evidence"):
        assert edit(kind) is None
    with pytest.raises(ValueError, match="특정"):
        edit("prose")


@pytest.mark.parametrize("replacement", ["10Hz", "20ms", "다음"])
def test_wording_only_repair_cannot_rewrite_measured_values(replacement):
    from sdd.design_study.revision_checks import check_copyedit
    with pytest.raises(ValueError, match="수치"):
        check_copyedit("10ms 뒤에 반환합니다.", f"{replacement} 뒤에 반환합니다.")


def test_unchanged_final_blocker_reenters_bounded_repair(case, tmp_path, monkeypatch):
    from sdd.design_study import revise
    sources, _, draft = case
    args = SimpleNamespace(prior=tmp_path, out=tmp_path / "work", commit="c", repo=None,
                           windows=None, narrow=False, incremental=True, lock_figures=False, translator=None)
    inc.save(tmp_path / "draft.json", draft)
    inc.save(tmp_path / "evaluation.json", dict(passed=True))
    (tmp_path / "article.md").write_text(inc.markdown(draft), encoding="utf8")
    monkeypatch.setattr(revise, "seed", lambda *a: ({"study": {"tasks": ["대기"]}}, sources, draft, {}))
    monkeypatch.setattr(inc, "assess", lambda *a, **kw: inc.save(args.out/"evaluation.json", dict(passed=True)))
    monkeypatch.setattr(revise, "final_review", lambda *a: dict(passed=False, defects=[{"kind": "prose"}]))
    def refused(args, folder, *a):
        folder.mkdir()
        inc.save(folder / "status.json", dict(passed=False))
        return folder
    monkeypatch.setattr(inc, "repair_passage", refused)
    assert not revise.run(args)
    selection = inc.read(args.out / "selection.json")
    assert not selection["passed"] and not selection["unchanged"]
    assert selection["folder"] == str(args.out / "polish")
