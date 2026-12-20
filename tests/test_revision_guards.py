import json
from types import SimpleNamespace

import pytest
from jsonschema import validate, ValidationError

from sdd.agent_errors import AgentError
from sdd.design_study import incremental as inc, revision_checks as guards, revision_review as rr


def chapter(text):
    return dict(sections=[dict(lead="입력 검증", explanation=text, edges=[{}, {}])])


def test_retention_and_edge_coverage():
    old = chapter("승인 등록 뒤 24ms 동안 대기합니다.")
    rules = guards.contract(old)
    assert len(rules) == 1
    r = dict(retention={"1": dict(quote="등록 뒤 24ms", problem="")},
             branches={"1": ["consistent", "consistent"]})
    assert not list(guards.problems(rules, old, r))
    r["retention"]["1"]["quote"] = "등록 뒤"
    r["branches"]["1"][1] = "conflict"
    issues = list(guards.problems(rules, chapter("등록 뒤 124ms 대기합니다."), r))
    assert len(issues) == 2 and issues[1]["change_graph"]
    r["branches"]["1"].pop()
    with pytest.raises(ValidationError):
        validate(r, inc._object(**guards.schema(rules, old)))


def test_false_pass_cannot_override_branch_conflict(monkeypatch, tmp_path):
    def review(article, sources, tasks, args, folder, grade):
        verdict = grade("system", {}, inc._object(task_1={"type": "object"}))
        assert verdict["task_1"]["outcome"] == "visual"
        return verdict

    def invoke(*args):
        return lambda *a: dict(verdict=dict(task_1=dict(outcome="pass")),
                               branches={"1": ["consistent", "conflict"]}, retention={},
                               suggestions=[], repairs=[])

    monkeypatch.setattr(inc, "review", review)
    monkeypatch.setattr(inc, "invoke", invoke)
    inc.assess(SimpleNamespace(technical=None), tmp_path, "", {}, [], draft=chapter("승인합니다."))
    assert inc.read(tmp_path / "repairs.json")[0]["change_graph"]


def test_title_patch_uses_only_invalid_fields_and_full_review(tmp_path, monkeypatch):
    seen = []
    def invoke(profile, path, role):
        def ask(system, data, schema):
            seen.append(role)
            if role == "translation":
                return {"heading_1": "Data import", "heading_2": "What the check verifies",
                        "paragraph_3": "Reject duplicates."}
            if role == "titles":
                assert data["fields"] == {"heading_2": "중복 검사"}
                return {"heading_2": "Duplicate detection"}
            assert len(data["pairs"]) == 3
            assert data["pairs"]["heading_2"][1] == "Duplicate detection"
            assert "중복 검사" not in data["layout"]
            return dict(issues=[], suggestions=[], rationale="verified")
        return ask
    monkeypatch.setattr(inc, "invoke", invoke)
    assert inc.translate_delta("# 자료 반입\n\n## 중복 검사\n\n중복을 거절합니다.\n", tmp_path, None, None)
    assert seen == ["translation", "titles", "review"]


@pytest.mark.parametrize("malformed", [True, False])
def test_format_retry_is_role_local_and_bounded(tmp_path, monkeypatch, malformed):
    agent = SimpleNamespace(kind="cli", runner="claude", model="test", args=[])
    monkeypatch.setattr(rr, "load", lambda *a, **kw: SimpleNamespace(agent=agent))
    folders = []
    def caller(agent, folder):
        folders.append(folder)
        def ask(*args):
            if not malformed:
                raise AgentError("quota")
            if len(folders) == 1:
                raise AgentError("schema") from json.JSONDecodeError("bad", "", 0)
            return {"valid": True}
        return ask
    monkeypatch.setattr(rr, "caller", caller)
    call = rr.invoke(None, tmp_path, "plan")
    if malformed:
        assert call("", {}, {}) == {"valid": True}
        assert folders == [tmp_path/"plan", tmp_path/"plan/retry"]
        assert not rr.read(tmp_path/"plan/time.json")["returned"]
    else:
        with pytest.raises(AgentError):
            call("", {}, {})
        assert len(folders) == 1



def test_unchanged_sentences_do_not_repeat_in_review():
    original = chapter("등록 뒤 24ms 동안 대기합니다. 실패하면 중단합니다.")
    assert guards.contract(original, original) == {}
    revised = chapter("등록 뒤 24ms 동안 대기합니다.")
    assert guards.contract(original, revised) == {"1": [1, "실패하면 중단합니다."]}
