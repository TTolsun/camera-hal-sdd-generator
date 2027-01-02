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
    def __init__(self, status="revise", effect="changed", target=KEY):
        self.calls = {}
        self.responses = dict(
            effect=dict(effect=effect, before="false", after="true"),
            scope=dict(status=status, paragraphs=[target] if status == "revise" else [],
                       goals=["frame"], reason="버퍼 반환 조건 확인"),
            revision={KEY: ["교체", "New"]})

    def chat(self, system, user, tag):
        self.calls[tag] = json.loads(user)
        return json.dumps(self.responses[tag])


def test_compare_git_evidence_then_write_only_selected_pair(history, book):
    agent = Script()
    report = update.propose(*history, book, agent, windows=[WINDOW])
    assert list(agent.calls) == ["effect", "scope", "revision"]
    assert "prose" not in agent.calls["effect"]
    assert "+return queued();" in agent.calls["effect"]["diff"]
    evidence, = agent.calls["scope"]["support"]
    assert evidence["before"] == evidence["after"] == "bool queued() { return true; }"
    assert agent.calls["revision"]["paragraphs"] == {KEY: ["기존", "Old"]}
    draft = update.revised_chapters(book, report)
    section = draft["capture"]["sections"][0]
    assert section["body"] == [["교체", "New"], ["보존", "Keep"]]
    assert section["see"] == "other#start"
    assert book["capture"]["sections"][0]["body"][0] == ["기존", "Old"]
    with pytest.raises(ValueError, match="Manuscript changed"):
        update.revised_chapters(draft, report)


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
