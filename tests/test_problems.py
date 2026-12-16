"""Exercise the gap-discovery and follow-up protocols without an external model."""
import json
import subprocess
from types import SimpleNamespace

import pytest

from sdd.design_study import problem_search, problems


COMMIT = "a" * 40
DOC = "design/docs/decision.rst"
HISTORY = "history/" + "b" * 40
BOOK = {"index.md": "# 개요", "chapter-01.md": "# 요청\n\n본문\n\n## 요청 순서\n\n### 세부 사항"}
PROBLEM = dict(question="왜 요청이 지연될까요?", importance="지연 조건이 없습니다.",
               file=DOC, quote="Avoid stale state", anchor="chapter-01.md", terms=["WaitAll", "Pending"])


@pytest.fixture
def context(tmp_path):
    return (SimpleNamespace(repo=tmp_path, commit=COMMIT, out=tmp_path),
            SimpleNamespace(exclude=["private/**"]))


@pytest.fixture
def survey(context, monkeypatch):
    args, cfg = context
    docs = {DOC: "Avoid stale state.\n…\nQueue ownership."}
    messages = {HISTORY: "queue.cpp +15 -4\n\nDelay the request until release."}

    def design(repo, commit, paths, terms, exclude, budget, *, survey):
        assert (repo, commit, paths, terms, exclude) == (args.repo, COMMIT, [], [], cfg.exclude)
        assert survey and budget > 0
        return docs, dict(source_commit=commit, survey=True)

    def history(repo, commit, paths, terms, exclude, budget):
        assert (repo, commit, exclude) == (args.repo, COMMIT, cfg.exclude)
        assert paths == ["docs/decision.rst", "queue.cpp"]
        return messages, dict(source_commit=commit)

    monkeypatch.setattr(problems.design_docs, "discover", design)
    monkeypatch.setattr(problems.history, "discover", history)

    def run(items):
        def ask(system, payload, schema):
            assert payload["outline"] == {"index.md": ["# 개요"], "chapter-01.md": ["# 요청", "## 요청 순서"]}
            assert payload["records"] == docs | messages
            return {"problems": items}
        return problems.discover(args, cfg, BOOK, {"queue.cpp"}, ask)
    return run


def test_survey_uses_outline_and_real_quote(survey, tmp_path):
    for items in ([], [PROBLEM], [dict(PROBLEM, file=HISTORY, quote="Delay the request")]):
        assert survey(items) == items
    for name in ("documents", "history"):
        assert json.loads((tmp_path / f"{name}.json").read_bytes())["source_commit"] == COMMIT


@pytest.mark.parametrize("name", ["documents.json", "history.json", "search-1/windows.json",
                                  "search-1/assessment.json", "records.json"])
def test_verify_requires_original_records(context, survey, monkeypatch, name):
    args, cfg = context
    scanned = {"q.cpp": "x"}, dict(source_commit=COMMIT, ranges={"q.cpp": [[0, 1]]})
    monkeypatch.setattr(problem_search, "scan", lambda *a, **kw: scanned)

    def run():
        problem, = survey([PROBLEM])
        return problems.investigate(args, cfg, problem, "article", lambda _: lambda *_: dict(
            status="ready", reason="확인", terms=[]))

    assert run() == scanned[0]
    args.verify = True
    monkeypatch.setattr(problems, "pin_data", lambda *_: pytest.fail("unexpected write during replay"))
    assert run() == scanned[0]
    record = args.out / name
    record.write_text("{}")
    with pytest.raises(ValueError, match="재검증"):
        run()
    assert record.read_text() == "{}"
    record.unlink()
    with pytest.raises(FileNotFoundError):
        run()
    assert not record.exists()


def test_verify_does_not_create_search_folder(context, monkeypatch):
    args, cfg = context
    args.verify = True
    monkeypatch.setattr(problem_search, "scan", lambda *a, **kw: (
        {"q.cpp": "x"}, dict(source_commit=COMMIT, ranges={"q.cpp": [[0, 1]]})))
    with pytest.raises(FileNotFoundError):
        problems.investigate(args, cfg, PROBLEM, "article", lambda _: pytest.fail("unexpected assessment"))
    assert not (args.out / "search-1").exists()


@pytest.mark.parametrize("changes", [
    dict(anchor="index.md"), dict(anchor="chapter-02.md"), dict(file="design/missing.md"),
    dict(quote="fabricated"), dict(quote="Avoid stale state. Queue ownership."),
    dict(file=HISTORY, quote="queue.cpp +15 -4"), dict(file=HISTORY, quote="Avoid stale state"),
])
def test_discover_rejects_wrong_chapter_and_unsupported_quotes(survey, changes):
    with pytest.raises(ValueError):
        survey([dict(PROBLEM, **changes)])


def test_no_discovery_material(context, monkeypatch):
    def empty(*args, **kwargs):
        return {}, {"source_commit": COMMIT}

    monkeypatch.setattr(problems.design_docs, "discover", empty)
    monkeypatch.setattr(problems.history, "discover", empty)
    with pytest.raises(ValueError, match="변경 기록"):
        problems.discover(*context, BOOK, [], lambda *_: pytest.fail("unexpected author call"))


@pytest.mark.parametrize("final", ["ready", "defer", "covered", "search"])
def test_followup_windows_and_limits(context, monkeypatch, final):
    args, cfg = context
    reports, assessed = [], []
    terms = [PROBLEM["terms"], ["WaitAll", "release"], ["return", "signal"]]
    article = BOOK["chapter-01.md"]
    windows = ["pending", "released", "signalled"]

    def scan(repo, commit, exclude, query, *, budget, prior, anchor):
        i = len(reports)
        assert (repo, commit, exclude) == (args.repo, COMMIT, cfg.exclude)
        assert anchor == "docs/decision.rst"
        assert prior == (reports[-1] if reports else None)
        assert query == terms[i] and budget == [42000, 11000, 7000][i]
        ranges = {"q.cpp": [[i * 100, i * 100 + len(windows[i])]]}
        found = {"q.cpp": windows[i]}
        if i == 1:
            found["api.yaml"] = "release"
            ranges["api.yaml"] = [[0, 7]]
        reports.append(dict(source_commit=commit, ranges=ranges))
        return found, reports[-1]

    def ask_at(folder):
        i = len(assessed)
        assert folder == args.out / f"search-{i+1}"

        def answer(system, payload, schema):
            assert payload["existing"] == article and payload["problem"] == PROBLEM
            assert payload["remaining_rounds"] == 2 - i
            assert payload["records"]["q.cpp"] == "\n…\n".join(windows[:i+1])
            if i:
                assert payload["records"]["api.yaml"] == "release"
            status = "search" if i < 2 else final
            result = dict(status=status, reason="판정 이유", terms=terms[(i+1) % 3] if status == "search" else [])
            assessed.append(result)
            return result
        return answer

    monkeypatch.setattr(problem_search, "scan", scan)
    output = args.out / "records.json"
    if final == "ready":
        records = problems.investigate(args, cfg, PROBLEM, article, ask_at)
        assert records == json.loads(output.read_bytes()) == {"q.cpp": "\n…\n".join(windows), "api.yaml": "release"}
    else:
        with pytest.raises(ValueError, match="세 차례" if final == "search" else "판정 이유"):
            problems.investigate(args, cfg, PROBLEM, article, ask_at)
        assert not output.exists()
    assert len(assessed) == 3
    for i, report in enumerate(reports):
        folder = args.out / f"search-{i+1}"
        assert json.loads((folder / "windows.json").read_bytes()) == dict(terms=terms[i], report=report)
        assert json.loads((folder / "assessment.json").read_bytes()) == assessed[i]


@pytest.mark.parametrize("error", ["commit", "ranges", "empty"])
def test_investigate_stops_before_assessment(context, monkeypatch, error):
    report = dict(source_commit="b" * 40 if error == "commit" else COMMIT,
                  ranges={} if error != "commit" else {"q.cpp": [[0, 1]]})
    found = {} if error == "empty" else {"q.cpp": "x"}
    monkeypatch.setattr(problem_search, "scan", lambda *a, **kw: (found, report))
    with pytest.raises(ValueError, match="추가 구간" if error == "empty" else "커밋"):
        problems.investigate(*context, PROBLEM, "article", lambda *_: pytest.fail("unexpected assessment"))
    assert not (context[0].out / "records.json").exists()


def test_investigate_includes_full_anchor_even_without_keyword_match(context):
    args, cfg = context
    path = args.repo / "docs/decision.rst"
    path.parent.mkdir()
    text = "Avoid stale state.\n\nThe rejected alternative would require more memory.\n"
    path.write_bytes(text.encode())

    def git(*cmd):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                                        "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", *cmd],
                                       cwd=args.repo).decode().strip()

    git("init", "-q")
    git("add", "docs/decision.rst")
    git("commit", "-qm", "Decision")
    args.commit = git("rev-parse", "HEAD")
    result = problems.investigate(args, cfg, PROBLEM, "article", lambda _: lambda *_: dict(
        status="ready", reason="대안 확인", terms=[]))
    assert result == {"docs/decision.rst": text}
