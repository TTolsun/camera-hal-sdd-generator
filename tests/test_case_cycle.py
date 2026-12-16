"""Check parallel case selection, historical evidence and read-only publication replay."""
from functools import partial
import json
from threading import Event
from types import SimpleNamespace

import pytest

from sdd.design_study import case_cycle, problem_search, problems, replan
from sdd.design_study.__main__ import save


def test_writer_selects_exact_source_lines_and_judge_sees_original(tmp_path):
    from sdd.design_study.problem_story import _schema
    source = {"first.cpp": "first line\n…\nlast line", "second.cpp": "  another line"}
    schema = _schema(source, 3)
    answer = {"sections": [{"evidence": [{"line": 3}, {"line": 2}]}]}

    def ask(system, payload, output):
        assert payload["records"]["second.cpp"] == "3   another line"
        assert output["properties"]["sections"]["items"]["properties"]["evidence"]["maxItems"] == 24
        return answer
    factory = case_cycle.indexed(lambda *_: ask, 24)
    draft = factory(None, tmp_path / "generation")("write", {"records": source}, schema)
    assert draft["sections"][0]["evidence"] == [
        dict(file="second.cpp", quote="another line"), dict(file="first.cpp", quote="last line")]
    assert "line" in answer["sections"][0]["evidence"][0]
    assert factory(None, tmp_path / "review") is ask


HISTORY = "history/" + "b" * 40
BOOK = {"first.md": "# Requests", "last.md": "# Buffers"}
QUESTIONS = [
    dict(question="Why wait?", anchor="first.md", file=HISTORY, terms=["wait", "signal"]),
    dict(question="When to reuse?", anchor="last.md", file="design/docs/queue.md", terms=["reuse", "release"]),
    dict(question="Why cancel?", anchor="first.md", file="request.cpp", terms=["cancel", "pending"]),
]
RECORDS = {HISTORY: "request.cpp +5 -1\n\nAvoid a race", "design/docs/queue.md": "Overview"}


@pytest.fixture
def context(tmp_path, monkeypatch):
    args = SimpleNamespace(repo=tmp_path, out=tmp_path, commit="a" * 40, jobs=2, verify=False)
    cfg = SimpleNamespace(exclude=[], agent="writer", visuals=SimpleNamespace(max_nodes=4), style_dir=tmp_path)
    (tmp_path / "README.md").write_text("Style")

    def scan(repo, commit, exclude, terms, **options):
        key = terms[0] + ".cpp"
        return {key: "release buffer"}, dict(source_commit=commit, ranges={key: [[0, 14]]})

    monkeypatch.setattr(problem_search, "scan", scan)
    return args, cfg, SimpleNamespace(agent="reviewer")


def test_parallel_cases_preserve_priority_and_replay(context, monkeypatch):
    args, cfg, review = context
    reviewed_second = Event()

    def caller(agent, folder):
        folder.mkdir()
        stage = folder.parent.parent.name

        def ask(system, payload, schema):
            problem = payload["problem"]
            source = problem["terms"][0] + ".cpp"
            evidence = {source: "release buffer"}
            if problem == QUESTIONS[0]:
                evidence[HISTORY] = RECORDS[HISTORY]
            if stage != "generation":
                assert payload["records"] == evidence
            if stage == "search-1":
                assert payload["existing"] == BOOK[problem["anchor"]]
                if problem == QUESTIONS[0]:
                    assert reviewed_second.wait(timeout=10)
                status = "defer" if problem == QUESTIONS[2] else "ready"
                result = dict(status=status, reason="checked", terms=[])
            elif stage == "generation":
                assert agent == cfg.agent and problem != QUESTIONS[2]
                quotes = [dict(line=int(payload["records"][source].split()[0]))]
                if HISTORY in evidence:
                    quotes.append(dict(line=1))
                result = dict(sections=[dict(heading=h, paragraphs=["Example."], nodes=[], edges=[],
                                             visual_reason="simple", evidence=quotes) for h in ("Failure", "Choice")])
            else:
                assert stage == "review" and agent == review.agent
                if problem == QUESTIONS[1]:
                    reviewed_second.set()
                result = dict(issues=[], rationale="checked")
            transcript = f"<!-- system -->\n{system}\n\n<!-- user -->\n" + json.dumps(payload)
            (folder / "001_study.md").write_text(transcript, encoding="utf-8")
            save(folder / "001_study.schema.json", schema)
            save(folder / "001_study.response.md", result)
            return result
        return ask

    monkeypatch.setattr(replan, "caller", caller)

    def collect():
        return case_cycle.collect(args, cfg, review, BOOK, QUESTIONS, RECORDS, partial(replan.archived, verify=args.verify))

    results = collect()
    assert [item["problem"] for item, _ in results] == QUESTIONS
    first, second, deferred = results
    assert first[0]["links"] == ["source/wait.cpp", HISTORY]
    assert first[0]["sources"] == ["wait.cpp"]
    assert second[0]["links"] == ["source/reuse.cpp"]
    assert second[0]["visuals"][0] == dict(heading="Failure", reason="simple", nodes=0)
    assert [case["owner"] for _, case in results[:2]] == list(BOOK)
    assert deferred[1] is None and deferred[0]["status"] == "deferred"
    assert "checked" in deferred[0]["reason"]
    for i, (item, _) in enumerate(results, 1):
        assert json.loads((args.out / f"case-{i}/result.json").read_bytes()) == item

    args.verify = True
    monkeypatch.setattr(replan, "caller", lambda *_: pytest.fail("Unexpected CLI during replay"))
    assert collect() == results
    path = args.out / "case-1/result.json"
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="재검증"):
        collect()
    assert path.read_bytes() == b"{}"
    path.unlink()
    with pytest.raises(FileNotFoundError):
        collect()
    assert not path.exists()


@pytest.mark.parametrize("status", ["empty", "covered", "defer", "search", "ready"])
def test_seed_is_copied_and_cannot_replace_new_evidence(context, monkeypatch, status):
    args, cfg, _ = context
    seed = {HISTORY: RECORDS[HISTORY]}
    if status == "empty":
        monkeypatch.setattr(problem_search, "scan", lambda *a, **kw: ({}, dict(source_commit=args.commit, ranges={})))
    rounds = []

    def answer(system, payload, schema):
        rounds.append(payload["remaining_rounds"])
        assert payload["records"][HISTORY] == RECORDS[HISTORY]
        assert "wait.cpp" in payload["records"]
        return dict(status=status, reason="checked", terms=["wait", "other"] if status == "search" else [])

    def run():
        return problems.investigate(args, cfg, QUESTIONS[0], BOOK["first.md"], lambda _: answer, seed=seed)

    if status == "ready":
        assert run() == seed | {"wait.cpp": "release buffer"}
    else:
        with pytest.raises(problems.IncompleteEvidence):
            run()
        assert not (args.out / "records.json").exists()
    assert rounds == {"empty": [], "search": [2, 1, 0]}.get(status, [2])
    assert seed == {HISTORY: RECORDS[HISTORY]}


@pytest.mark.parametrize("failure", ["commit", "cli", "composition"])
def test_operational_failures_are_not_deferred(context, monkeypatch, failure):
    args, cfg, review = context
    if failure == "commit":
        monkeypatch.setattr(problem_search, "scan", lambda *a, **kw: ({}, dict(source_commit="c" * 40, ranges={})))

    def ask(system, payload, schema):
        if failure == "cli":
            raise RuntimeError("CLI failed")
        return dict(status="ready", reason="checked", terms=[])

    def compose(*args):
        raise ValueError("review failed")

    monkeypatch.setattr(case_cycle, "_compose", compose)
    with pytest.raises(RuntimeError if failure == "cli" else ValueError,
                       match={"commit": "커밋", "cli": "CLI failed", "composition": "review failed"}[failure]):
        case_cycle.collect(args, cfg, review, BOOK, QUESTIONS[:1], RECORDS, lambda *_: ask)
    assert not (args.out / "case-1/result.json").exists()
