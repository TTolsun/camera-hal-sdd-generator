import json
from pathlib import Path
import runpy
import subprocess

import pytest

from sdd import edition_update as update
from sdd.state_io import json_digest


KEY = "capture#retry@0"
WINDOW = dict(symbol="queued()", file="helper.h", start="bool queued", end="}")


@pytest.fixture(scope="module")
def history(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("source")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, encoding="utf8").strip()

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.com")
    helper = tmp_path / "helper.h"
    helper.write_text("bool queued() { return true; }", encoding="utf8")
    main = tmp_path / "capture.cpp"
    main.write_text("return false;", encoding="utf8")
    git("add", ".")
    git("commit", "-qm", "base")
    main.write_text("return queued();", encoding="utf8")
    git("commit", "-qam", "head")
    helper.write_text("uncommitted", encoding="utf8")
    return tmp_path, git("rev-parse", "HEAD^"), git("rev-parse", "HEAD")


@pytest.fixture
def book():
    section = dict(id="retry", body=[["기존", "Old"], ["보존", "Keep"]], see="other#start")
    return {"capture": dict(intro=["안내", "Guide"], sections=[section])}


class Script:
    from types import SimpleNamespace
    cfg = SimpleNamespace(max_input_chars=96000)

    def __init__(self, status="revise", effect="changed", target=KEY):
        self.calls = {}
        self.responses = dict(
            effect=dict(effect=effect, before="false", after="true", contracts=[]),
            scope=dict(status=status, paragraphs=[target] if status == "revise" else [],
                       goals=["frame"], reason="버퍼 반환 조건 확인"),
            revision={KEY: ["교체", "New"]})

    def chat(self, system, user, tag):
        self.calls[tag] = json.loads(user)
        if tag == "decisions":
            return json.dumps({k: dict(ko="무엇을 하나요?", en="What now?") for k in self.calls[tag]["targets"]})
        if tag in ("decision_ko", "decision_en"):
            return json.dumps({k: "answer" for k in self.calls[tag]["questions"]})
        if tag == "decision_check":
            return json.dumps({k: dict(status="pass", reason="독자 확인") for k in self.calls[tag]["questions"]})
        if tag == "check":
            return json.dumps(dict(status="pass", reason="근거 확인"))
        if tag == "necessity":
            return json.dumps(self.responses.get(tag, self.responses["scope"]))
        return json.dumps(self.responses[tag])


def test_compare_git_evidence_then_write_only_selected_pair(history, book):
    agent = Script()
    report = update.propose(*history, book, agent, windows=[WINDOW])
    assert list(agent.calls) == ["effect", "scope", "necessity", "decisions", "decision_ko", "decision_en",
                                 "revision", "check", "decision_check"]
    assert "prose" not in agent.calls["effect"]
    assert "+return queued();" in agent.calls["effect"]["diff"]
    evidence = agent.calls["scope"]["support"][0]
    assert evidence["before"] == evidence["after"] == "bool queued() { return true; }"
    assert agent.calls["revision"]["paragraphs"] == {KEY: ["기존", "Old"]}
    draft = update.revised_chapters(book, report)
    section = draft["capture"]["sections"][0]
    assert section["body"] == [["교체", "New"], ["보존", "Keep"]]
    assert section["see"] == "other#start"
    assert book["capture"]["sections"][0]["body"][0] == ["기존", "Old"]
    with pytest.raises(ValueError, match="Manuscript changed"):
        update.revised_chapters(draft, report)


@pytest.mark.parametrize("initial", ["keep", "review", "revise"])
def test_missing_provider_requirement_survives_first_decision(history, book, initial):
    agent = Script(initial)
    agent.responses["effect"]["contracts"] = [
        dict(kind="require", actor="provider", change="check availability before registering")]
    task = Script().responses["scope"]
    agent.responses["actions"] = {"c0_0": task}
    agent.responses["necessity"] = task
    agent.responses["boundary"] = {KEY: dict(kind="shared", reason="existing consumer changed")}
    if initial != "keep":
        agent.responses["actions"]["prior"] = task
    result = update.propose(*history, book, agent)
    assert result["initial"]["status"] == initial
    assert result["status"] == "revise" and result["check"]["status"] == "pass"
    assert result["paragraphs"] == [KEY] and result["actions"]["c0_0"] == task
    assert "expected" not in agent.calls["actions"]
    assert agent.calls["actions"]["prose"][KEY] == "기존"
    assert list(agent.calls).index("actions") < list(agent.calls).index("necessity")


@pytest.mark.parametrize("kind,status", [
    ("direct", "revise"), ("shared", "revise"), ("extension", "keep"), ("unknown", "review"),
])
def test_optional_dependency_is_distinct_from_changed_shared_consumer(history, book, kind, status):
    agent = Script()
    agent.responses["effect"]["contracts"] = [
        dict(kind="require", actor="driver", change="supply page dimensions")]
    task = agent.responses["scope"]
    agent.responses["actions"] = {"prior": task, "c0_0": task}
    agent.responses["boundary"] = {KEY: dict(kind=kind, reason="consumer scope")}
    report = update.propose(*history, book, agent)
    assert report["status"] == status
    assert ("revision" in agent.calls) == (status == "revise")
    assert "reason" not in agent.calls["boundary"]
    assert "diff" in agent.calls["boundary"]
    assert report["boundary"][KEY]["kind"] == kind
    agent.responses["boundary"] = {}
    with pytest.raises(ValueError, match="boundary"):
        update.propose(*history, book, agent)


def test_new_action_candidate_is_pruned_before_writing(history, book):
    agent = Script("keep")
    agent.responses["effect"]["contracts"] = [
        dict(kind="reject", actor="new plugin", change="plugin-specific format")]
    agent.responses["actions"] = {"c0_0": Script().responses["scope"]}
    result = update.propose(*history, book, agent)
    assert agent.calls["necessity"]["candidates"] == [KEY]
    assert result["status"] == "keep" and result["pruned"]
    assert not result["edits"] and "revision" not in agent.calls


def test_mixed_proposal_preserves_excluded_passage_for_source_review(history, book):
    agent = Script()
    candidate = "capture#intro"
    agent.responses["effect"]["contracts"] = [dict(kind="invoke", actor="client", change="call")]
    task = dict(agent.responses["scope"], paragraphs=[KEY, candidate])
    agent.responses.update(scope=task, actions={"prior": task, "c0_0": task},
                           boundary={KEY: dict(kind="direct", reason="call changed"),
                                     candidate: dict(kind="extension", reason="new plugin")})
    result = update.propose(*history, book, agent)
    assert result["status"] == "revise" and result["paragraphs"] == [KEY]
    assert agent.calls["check"]["excluded"] == {
        candidate: dict(original=book["capture"]["intro"], reason="new plugin")}


def test_every_contract_is_required_and_an_unresolved_one_blocks_all(history, book):
    agent = Script("keep")
    agent.responses["effect"]["contracts"] = [
        dict(kind="invoke", actor="driver", change="argument order"),
        dict(kind="transfer", actor="client", change="release on failure")]
    checks = agent.responses["actions"] = {"c0_0": Script().responses["scope"]}
    agent.responses["missing_actions"] = {}
    with pytest.raises(ValueError, match="Incomplete reader action"):
        update.propose(*history, book, agent)
    assert set(agent.calls["missing_actions"]["items"]) == {"c0_1"}
    assert agent.calls["missing_actions"]["diff"] == agent.calls["actions"]["diff"]
    agent.responses["missing_actions"] = {"c0_1": Script("review").responses["scope"]}
    result = update.propose(*history, book, agent)
    assert result["actions"]["c0_0"] == checks["c0_0"]
    assert result["status"] == "review" and result["paragraphs"] == []
    assert not result["edits"] and "revision" not in agent.calls


def test_unrelated_condition_is_not_a_reason_to_expand_the_book(history, book):
    agent = Script("keep")
    agent.responses["effect"]["contracts"] = [dict(kind="reject", actor="plugin", change="invalid format")]
    agent.responses["actions"] = {"c0_0": agent.responses["scope"]}
    result = update.propose(*history, book, agent)
    assert result["status"] == "keep" and "revision" not in agent.calls
    del agent.responses["effect"]["contracts"]
    with pytest.raises(ValueError, match="Incomplete source comparison"):
        update.propose(*history, book, agent)


@pytest.mark.parametrize("decision", ["keep", "revise"])
def test_uncertainty_in_another_patch_never_skips_a_known_requirement(book, decision):
    agent = Script("keep")
    changed = agent.responses["effect"]
    changed["contracts"] = [dict(kind="invoke", actor="plugin", change="order changed")]
    report = dict(agent.responses["scope"], changes=[changed, Script(effect="unknown").responses["effect"]])
    agent.responses["actions"] = {"c0_0": Script(decision).responses["scope"]}
    agent.responses["retention"] = dict(status="review", reason="unresolved")
    data = {"diff": "source", "support": []}
    checked = update.review_actions(agent, book, data, report)
    assert checked["actions"]["c0_0"]["status"] == decision
    result = update.confirm_retention(agent, book, data, checked)
    assert result["status"] == "review" and not result["paragraphs"]
    assert ("retention" in agent.calls) == (decision == "keep")


def test_summary_cannot_resolve_prior_hold_without_original_source(book):
    agent = Script("review")
    change = agent.responses["effect"]
    change["contracts"] = [dict(kind="reject", actor="client", change="unsupported input")]
    report = dict(agent.responses["scope"], changes=[change])
    data = dict(diff="x" * agent.cfg.max_input_chars, support=[])
    assert update.review_actions(agent, book, data, report) == report
    assert not agent.calls


def test_same_tree_no_call_and_reverse_is_rejected(history, book):
    root, base, head = history
    agent = Script()
    assert update.propose(root, head, head, book, agent)["status"] == "keep"
    with pytest.raises(ValueError, match="descendant"):
        update.propose(root, head, base, book, agent)
    assert not agent.calls


@pytest.mark.parametrize("decision,effect,expected", [
    ("keep", "changed", "keep"), ("review", "changed", "review"),
    ("revise", "equivalent", "review"), ("revise", "unknown", "review"),
])
def test_retention_and_abstention_never_call_writer(history, book, decision, effect, expected):
    agent = Script(decision, effect)
    report = update.propose(*history, book, agent)
    assert report["status"] == expected
    assert report["edits"] == {} and "revision" not in agent.calls
    if expected == "review":
        with pytest.raises(ValueError, match="Review required"):
            update.revised_chapters(book, report)


def test_no_fallback_for_missing_window_or_unknown_target(history, book):
    agent = Script(target="retired#step@1")
    with pytest.raises(ValueError, match="Missing before"):
        update.propose(*history, book, agent, windows=[dict(WINDOW, file="missing.h")])
    assert not agent.calls
    with pytest.raises(ValueError, match="paragraph selection"):
        update.propose(*history, book, agent)
    assert "revision" not in agent.calls


@pytest.mark.parametrize("edits", [
    {}, {KEY: ["교체", "New"], "capture#retry@1": ["추가", "Extra"]},
    {KEY: ["교체", "Old"]}, {KEY: ["교체"]}, {KEY: ["교체\n절", "New"]},
])
def test_out_of_scope_or_partial_replacement_is_rejected(book, edits):
    plan = Script().responses["scope"]
    with pytest.raises(ValueError):
        update.revised_chapters(book, dict(plan, manuscript=json_digest(book), edits=edits))


def test_history_control_and_expected_keys_are_separate(book):
    folder = Path(__file__).parents[1] / "examples/libcamera/reader-edition"
    replay = runpy.run_path(str(folder / "replay.py"))
    case = dict(inputs=json_digest(book), before={}, expected=[KEY])
    original = replay["baseline"](book, case)
    assert replay["compare"](original, {"status": "review"}, case["expected"]) == "review"
    report = dict(Script("keep").responses["scope"], manuscript=case["inputs"], edits={})
    assert replay["compare"](original, report, case["expected"]) == "mismatch"
    with pytest.raises(ValueError, match="historical inputs"):
        replay["baseline"](book, dict(case, before={KEY: ["수정", "Modified"]}))


def trial_paths(section="capture.html#retry"):
    return {key: dict(steps=[dict(section=section)]) for key in update.READER_GOALS}


def test_series_preserves_middle_revision_even_when_endpoints_match(tmp_path, book):
    from sdd.edition_series import replay

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, encoding="utf8").strip()

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.com")
    commits = []
    for value in ["old", "new", "new", "old"]:
        (tmp_path / "source").write_text(value, encoding="utf8")
        git("add", ".")
        git("commit", "-qm", value, "--allow-empty")
        commits.append(git("rev-parse", "HEAD"))
    book["guide"] = dict(intro=["안내문", "Intro"], sections=[])
    key = "guide#intro"
    agents = {sha: Script(target=key) for sha in commits[1:]}
    for sha, phrase in zip(commits[1::2], (["새 안내", "New"], ["안내문", "Intro"])):
        agents[sha].responses["revision"] = {key: phrase}
    steps = list(replay(tmp_path, commits[0], commits[-1], book, trial_paths(), agents.__getitem__))
    assert [r["status"] for r, _ in steps] == ["revise", "keep", "revise"]
    assert [r["head"] for r, _ in steps] == commits[1:]
    assert not agents[commits[2]].calls
    assert agents[commits[-1]].calls["scope"]["prose"][key] == "새 안내"
    assert steps[-1][1] == book != steps[0][1]
    assert all(a["output"] == b["manuscript"] for (a, _), (b, _) in zip(steps, steps[1:]))


def test_hold_on_changed_route_or_duplicate(history, book):
    from sdd.edition_series import advance, replay

    (held, after), = replay(*history, book, trial_paths(), lambda _: Script())
    assert held["status"] == "review" and after is None
    assert "Reading task" in held["reason"]
    book["capture"]["sections"].append(dict(id="other", body=[]))
    report = update.propose(*history, book, Script(target=KEY))
    report["edits"][KEY] = ["수정", "Guide"]
    with pytest.raises(ValueError, match="Duplicate"):
        advance(book, history[1:], report, trial_paths("capture.html#other"))


def test_chunks_are_complete_and_oversized_file_is_not_clipped():
    a = "diff --git a/a b/a\n+one\n"
    b = "diff --git a/b b/b\n+two\n"
    assert list(update.chunks(a + b, 40)) == [a, b]
    with pytest.raises(ValueError, match="Single file"):
        list(update.chunks(a + b, 10))


def test_reject_unnecessary_change_or_failed_review(history, book):
    class Guard(Script):
        def __init__(self, prune):
            super().__init__()
            self.prune = prune
            self.writes = 0

        def chat(self, system, user, tag):
            if self.prune and tag == "necessity":
                return json.dumps(dict(status="keep", paragraphs=[], goals=[], reason="기존 안내 유지"))
            if tag == "check":
                return json.dumps(dict(status="review", reason="필수 조건 누락"))
            if tag == "revision":
                self.writes += 1
                if self.writes == 2:
                    assert json.loads(user)["feedback"]["reason"] == "필수 조건 누락"
            return super().chat(system, user, tag)

    pruned = Guard(True)
    assert update.propose(*history, book, pruned)["status"] == "keep"
    assert pruned.writes == 0
    refused = Guard(False)
    result = update.propose(*history, book, refused)
    assert refused.writes == 2 and result["status"] == "review" and not result["edits"]


def test_uncertain_keep_requires_independent_confirmation(history, book):
    class Uncertain(Script):
        def chat(self, system, user, tag):
            if tag == "retention":
                return json.dumps(dict(status="review", reason="독자 행동 변경 가능"))
            return super().chat(system, user, tag)

    assert update.propose(*history, book, Uncertain("keep", "unknown"))["status"] == "review"


def test_changed_route_only_advances_with_matching_review(history, book):
    from sdd.edition_series import replay, routes

    def checked(head, chapters, paths):
        return dict(head=head, manuscript=json_digest(chapters), routes=routes(chapters, paths))

    for callback, expected in [(lambda *args: True, "review"), (checked, "revise")]:
        (report, _), = replay(*history, book, trial_paths(), lambda _: Script(), recheck=callback)
        assert report["status"] == expected


def test_large_revision_checks_every_patch(history, book, monkeypatch):
    class Split(Script):
        def __init__(self):
            super().__init__()
            self.checked = []
            self.cfg = self.SimpleNamespace(max_input_chars=13000)

        def chat(self, system, user, tag):
            assert len(system) + len(user) < self.cfg.max_input_chars
            if tag == "check":
                self.checked.append(json.loads(user)["diff"])
            return super().chat(system, user, tag)

    delta = "".join(f"diff --git a/{i} b/{i}\n+" + "x" * 7000 + "\n" for i in range(2))
    monkeypatch.setattr(update.source_git, "diff_text", lambda *args, **kw: delta)
    agent = Split()
    report = update.propose(*history, book, agent)
    assert report["status"] == "revise" and report["summary_only"]
    assert len(agent.checked) == 2 and "".join(agent.checked) == delta


def test_review_cannot_be_bypassed_by_applying_a_draft(history, book):
    from sdd.edition_series import advance

    proposal = update.propose(*history, book, Script())
    proposal.pop("check")
    with pytest.raises(ValueError, match="revision review"):
        advance(book, history[1:], proposal, trial_paths())


def test_narrow_alone_can_exceed_the_original_evidence_budget(history, book, monkeypatch):
    class Shorter(Script):
        cfg = Script.SimpleNamespace(max_input_chars=13000)

        def chat(self, system, user, tag):
            if tag == "necessity":
                assert "diff" in self.calls["scope"]
                assert json.loads(user)["summary_only"]
                return json.dumps(Script("keep").responses["scope"])
            return super().chat(system, user, tag)

    agent = Shorter()
    agent.responses["scope"]["reason"] = "condition " * 340
    agent.responses["coverage"] = dict(status="keep", reason="reviewed")
    agent.responses["resolution"] = dict(status="review", reason="cannot dismiss")
    delta = "diff --git a/x b/x\n+" + "x" * 7000 + "\n"
    monkeypatch.setattr(update.source_git, "diff_text", lambda *a, **kw: delta)
    report = update.propose(*history, book, agent)
    assert report["status"] == "review" and report["summary_only"]
    assert agent.calls["resolution"]["diff"] == delta


def test_large_keep_checks_all_source_groups_and_stops_on_omission(history, book, monkeypatch):
    class Incomplete(Script):
        def __init__(self):
            super().__init__("keep")
            self.checked = []
            self.cfg = self.SimpleNamespace(max_input_chars=13000)

        def chat(self, system, user, tag):
            if tag == "coverage":
                self.checked.append(json.loads(user)["diff"])
                return json.dumps(dict(status="review", reason="재시도 조건을 비교에서 빠뜨림"))
            if tag == "challenge":
                assert len(json.loads(user)["concerns"]) == 2
                return json.dumps(dict(status="review", paragraphs=[], goals=["frame"], reason="확인 필요"))
            return super().chat(system, user, tag)

    delta = "".join(f"diff --git a/{i} b/{i}\n+" + "x" * 7000 + "\n" for i in range(2))
    monkeypatch.setattr(update.source_git, "diff_text", lambda *args, **kw: delta)
    agent = Incomplete()
    report = update.propose(*history, book, agent)
    assert report["status"] == "review" and report["edits"] == {}
    assert len(agent.checked) == 2 and "".join(agent.checked) == delta


def test_retention_preserves_patch_boundaries_and_reviews_joint_reason(history, book, monkeypatch):
    class Groups(Script):
        cfg = Script.SimpleNamespace(max_input_chars=13000)

        def chat(self, system, user, tag):
            body = json.loads(user)
            if tag in ("effect", "coverage"):
                path = body["diff"].split()[2]
                if tag == "effect":
                    return json.dumps(dict(self.responses[tag], after=path))
                assert body["comparison"]["after"] == path
                assert "reason" not in body
                return json.dumps(dict(status="keep", reason=path))
            if tag == "challenge":
                assert body["retention_reason"] == self.responses["scope"]["reason"]
                for i, item in enumerate(body["concerns"]):
                    assert item["group"] == i and item["files"] == [f"a/{i} b/{i}"]
                    assert body["comparison"][i]["after"] == item["reason"]
                return json.dumps(self.responses["scope"])
            return super().chat(system, user, tag)

    delta = "".join(f"diff --git a/{i} b/{i}\n+" + "x" * 7000 + "\n" for i in range(2))
    monkeypatch.setattr(update.source_git, "diff_text", lambda *args, **kw: delta)
    agent = Groups("keep")
    report = update.propose(*history, book, agent)
    assert report["status"] == "keep" and len(report["coverage"]) == 2
    report["changes"].reverse()
    with pytest.raises(ValueError, match="Mismatched source group"):
        list(update._coverage_inputs(agent, dict(diff=delta, support=[]), report))


@pytest.mark.parametrize("verdict", ["keep", "review"])
def test_no_summary_only_dismissal_of_a_source_concern(history, book, monkeypatch, verdict):
    agent = Script("keep")
    agent.cfg = Script.SimpleNamespace(max_input_chars=13000)
    agent.responses["coverage"] = dict(status="review", reason="check caller")
    agent.responses["challenge"] = agent.responses["scope"]
    agent.responses["resolution"] = dict(status=verdict, reason="checked source")
    patches = [f"diff --git a/{i} b/{i}\n+" + "x" * 7000 + "\n" for i in range(2)]
    monkeypatch.setattr(update.source_git, "diff_text", lambda *a, **kw: "".join(patches))
    report = update.propose(*history, book, agent)
    assert report["status"] == verdict
    assert agent.calls["resolution"]["diff"] == patches[0 if verdict == "review" else 1]
    assert agent.calls["resolution"]["concern"] == "check caller"
    assert agent.calls["resolution"]["reason"] == agent.responses["scope"]["reason"]


@pytest.mark.parametrize("pruned_by", ["actions", "necessity"])
def test_discarded_revision_returns_to_source_even_after_clean_coverage(history, book, monkeypatch, pruned_by):
    keep = Script("keep").responses["scope"]
    revise = dict(Script().responses["scope"], reason="possible missed obligation")

    class Prune(Script):
        cfg = Script.SimpleNamespace(max_input_chars=13000)

        def chat(self, system, user, tag):
            if tag == "necessity":
                return json.dumps(keep if pruned_by == "necessity" else revise)
            return super().chat(system, user, tag)

    agent = Prune("keep")
    if pruned_by == "actions":
        agent.responses["scope"] = revise
        agent.responses["effect"]["contracts"] = [dict(kind="reject", actor="provider", change="limit")]
        agent.responses["actions"] = {"prior": keep, "c0_0": keep, "c1_0": keep}
    agent.responses["coverage"] = dict(status="keep", reason="checked group")
    agent.responses["challenge"] = revise if pruned_by == "necessity" else keep
    agent.responses["resolution"] = dict(status="review", reason="risk remains")
    delta = "".join(f"diff --git a/{i} b/{i}\n+" + "x" * 7000 + "\n" for i in range(2))
    monkeypatch.setattr(update.source_git, "diff_text", lambda *a, **kw: delta)
    result = update.propose(*history, book, agent)
    assert result["status"] == "review"
    assert agent.calls["resolution"]["concern"] == revise["reason"]


def test_intro_changes_require_recheck_and_writing_uses_own_agent(history, book):
    from sdd.edition_series import replay

    writer, reviewer = Script(), Script(target="capture#intro")
    writer.responses["revision"] = {"capture#intro": ["안내 수정", "Updated guide"]}
    (report, after), = replay(*history, book, trial_paths(), lambda _: writer, reviewer_for=lambda _: reviewer)
    assert report["status"] == "review" and after is None
    assert list(writer.calls) == ["revision"]
    assert list(reviewer.calls) == ["effect", "scope", "necessity", "decisions", "decision_ko", "decision_en",
                                    "check", "decision_check"]


def test_summary_challenge_can_restore_a_missed_condition(history, book, monkeypatch):
    class Missed(Script):
        def __init__(self):
            super().__init__()
            self.cfg = self.SimpleNamespace(max_input_chars=13000)

        def chat(self, system, user, tag):
            if tag == "scope":
                return json.dumps(dict(status="keep", paragraphs=[], goals=[], reason="기존 설명"))
            if tag == "coverage":
                return json.dumps(dict(status="review", reason="설정 거절 조건 누락"))
            if tag == "challenge":
                return json.dumps(self.responses["scope"])
            return super().chat(system, user, tag)

    delta = "".join(f"diff --git a/{i} b/{i}\n+" + "x" * 7000 + "\n" for i in range(2))
    monkeypatch.setattr(update.source_git, "diff_text", lambda *args, **kw: delta)
    result = update.propose(*history, book, Missed())
    assert result["status"] == "revise" and result["check"]["status"] == "pass"
    assert result["paragraphs"] == [KEY] and len(result["coverage"]) == 2


def test_series_runner_stops_before_reusing_a_miss(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    folder = Path(__file__).parents[1] / "examples/libcamera/reader-edition"
    monkeypatch.syspath_prepend(str(folder))
    entry = runpy.run_path(str(folder / "series.py"))["main"]
    case = dict(base="base", head="head", inputs="hash", edition="edition",
                windows=[], expected={"first": [KEY]})

    def incorrect(*args, **kwargs):
        yield dict(head="first", status="keep", paragraphs=[]), {"chapter": {}}
        pytest.fail("Missed edit was used as input for the next commit")

    monkeypatch.setattr(sys, "argv", ["series", "source", str(tmp_path / "out")])
    monkeypatch.setitem(entry.__globals__, "load", lambda *a, **kw: SimpleNamespace(agent=None))
    for key in ("validate_profiles", "historical_edition", "baseline", "routes", "measure"):
        monkeypatch.setitem(entry.__globals__, key, lambda *args: {})
    monkeypatch.setitem(entry.__globals__, "read", lambda _: case)
    monkeypatch.setitem(entry.__globals__, "file_at", lambda *args: "{}")
    monkeypatch.setitem(entry.__globals__, "replay", incorrect)
    with pytest.raises(SystemExit) as stopped:
        entry()
    assert stopped.value.code == 2
    path = tmp_path / "out/first"
    assert json.loads((path / "proposal.json").read_bytes())["scope_check"] == "unresolved"
    assert not (path / "chapters.json").exists()

def test_single_file_splits_without_losing_line_context():
    from sdd.patch_groups import located

    head = "diff --git a/settings b/settings\n@@ -7 +7 @@ data\n"
    delta = head + "-" + "1,2,3," * 80 + "\n+" + '큰 "값", ' * 90
    parts = list(located(delta, 110))
    assert len(parts) > 2 and "".join(p for _, p, _ in parts) == delta
    for start, part, meta in parts:
        assert len(json.dumps(part, ensure_ascii=False)) <= 110
        info = meta["fragment"]
        assert info["file"] == head.splitlines()[0]
        assert info["start"] == start and delta[start:info["stop"]] == part
        assert info["preceding"] == delta[max(0, start - 240):start]
        if start:
            assert info["hunk"] == "@@ -7 +7 @@ data" and info["prefix"] in "+-"
        nested = list(located(delta, 65, start, info["stop"]))
        assert "".join(fragment for _, fragment, _ in nested) == part


def test_trace_unchanged_callee_at_both_commits_ignores_worktree(history):
    records = update.evidence(*history, [])["support"]
    helper, = (v for v in records if v.get("symbol") == "queued")
    assert helper["revisions"] == ["before", "after"]
    assert helper["file"] == "helper.h" and "return true" in helper["code"]


def test_ambiguous_methods_are_not_resolved(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, encoding="utf8").strip()

    git("init", "-q")
    p = tmp_path / "control.cpp"
    p.write_text("bool A::ready() { return true; }\nbool B::ready() { return false; }\n", encoding="utf8")
    git("add", ".")
    git("-c", "user.name=test", "-c", "user.email=test@example.com", "commit", "-qm", "old")
    p.write_text(p.read_text("utf8") + "bool query() { return target.ready(); }\n", encoding="utf8")
    git("-c", "user.name=test", "-c", "user.email=test@example.com", "commit", "-qam", "new")
    evidence = update.evidence(tmp_path, git("rev-parse", "HEAD^"), git("rev-parse", "HEAD"), [])
    assert "ready" in evidence["support"][-1]["unresolved"]["after"]


@pytest.mark.parametrize("recover", [False, True])
def test_reader_regression_needs_fresh_answers_and_same_question(history, book, recover):
    from sdd.edition_decisions import verify

    class Readers(Script):
        attempts = 0
        prompts = []

        def chat(self, system, user, tag):
            data = json.loads(user)
            if tag == "decision_ko":
                assert set(data) == {"questions", "sections"}
                self.prompts.append(data)
            if tag == "decision_check":
                self.attempts += 1
                if self.attempts == 1 or not recover:
                    return json.dumps({KEY: dict(status="review", reason="continuation unclear")})
            if tag == "revision" and data["feedback"]:
                assert data["feedback"]["reason"] == "continuation unclear"
                return json.dumps({KEY: ["계속", "Continue"]})
            return super().chat(system, user, tag)

    agent = Readers()
    report = update.propose(*history, book, agent)
    assert [v["sections"][KEY] for v in agent.prompts] == ["기존", "교체", "계속"]
    assert len({p["questions"][KEY] for p in agent.prompts}) == 1
    if not recover:
        assert report["status"] == "review" and report["edits"] == {}
        return
    assert report["status"] == "revise"
    assert [r["status"] for r in report["decisions"]] == ["review", "pass"]
    report["decisions"][-1]["after"].pop("ko")
    with pytest.raises(ValueError, match="local reader"):
        verify(report)
