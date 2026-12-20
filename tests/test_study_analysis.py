import subprocess

import pytest

from sdd.design_study.analysis import analyze, corpus


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    root = tmp_path_factory.mktemp("study")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    git("init", "-q")
    (root / "Documentation").mkdir()
    for name, content in {"a.cpp": "int n;", "Documentation/b.h": "int m;", "guide.rst": "guide",
                          "large.cc": "a" * 150000, "binary.h": "abc\0"}.items():
        (root / name).write_text(content, encoding="utf-8")
    git("add", ".")
    blob = git("rev-parse", ":guide.rst")
    git("update-index", "--add", "--cacheinfo", f"120000,{blob},link.cpp")
    git("-c", "user.name=Tester", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false",
        "commit", "-qm", "fixture")
    (root / "a.cpp").write_text("unstaged", encoding="utf-8")
    return root, git("rev-parse", "HEAD")


def test_read_only_committed_regular_files(snapshot):
    assert corpus(*snapshot, ["a.cpp"], "source") == {"a.cpp": "int n;"}
    assert corpus(*snapshot, ["a.cpp", "guide.rst"], "assisted") == {"a.cpp": "int n;", "guide.rst": "guide"}
    with pytest.raises(ValueError):
        corpus(snapshot[0], "HEAD", ["a.cpp"], "source")


@pytest.mark.parametrize("files", [
    [], ["a.cpp", "a.cpp"], ["../a.cpp"], ["/a.cpp"], [":(glob)*.cpp"], ["a.cpp", "large.cc"],
    ["Documentation/b.h"], ["guide.rst"], ["link.cpp"], ["missing.c"], ["binary.h"],
])
def test_fail_closed(snapshot, files):
    with pytest.raises(ValueError):
        corpus(*snapshot, files, "source")


def test_knowledge_is_scoped_to_selected_inputs():
    sources = {"a.cpp": "int n;", "guide.rst": "document"}
    finding = dict(kind="implementation", claim="변수가 있다", files=["a.cpp"], counterexample="사용처 미상")
    result = dict(problem="저장", concepts=[dict(name="n", role="정수", files=["a.cpp"])],
                  findings=[finding], unknowns=[])

    def ask(system, payload, schema):
        assert payload == {"sources": sources, "goal": "변수"}
        return result

    assert analyze(sources, "변수", ask) == result
    for name in ("other.cpp", "guide.rst"):
        finding["files"] = [name]
        with pytest.raises(ValueError):
            analyze(sources, "변수", ask)
    finding.update(kind="documented")
    assert analyze(sources, "변수", ask) == result
    finding.pop("counterexample")
    with pytest.raises(ValueError):
        analyze(sources, "변수", ask)


def test_windows_use_one_commit_and_verified_batch(snapshot, monkeypatch):
    calls = []
    run = subprocess.run

    def capture(args, **kwargs):
        calls.append(args)
        return run(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", capture)
    spans = {"a.cpp": [[0, 3], [4, 6]], "large.cc": [[100, 103]]}
    assert corpus(*snapshot, list(spans), "source", windows=spans) == {
        "a.cpp": "int\n…\nn;", "large.cc": "aaa"}
    assert sum("--batch" in args for args in calls) == 1
    assert sum("-t" in args for args in calls) == 1
    assert sum("ls-tree" in args for args in calls) == 1
    assert list(corpus(*snapshot, list(reversed(spans)), "source", windows=spans)) == list(reversed(spans))
    with pytest.raises(ValueError):
        corpus(*snapshot, ["a.cpp", "link.cpp"], "source")
    with pytest.raises(ValueError, match="발췌 범위"):
        corpus(*snapshot, ["a.cpp"], "source", windows={"a.cpp": [[-2, 6]]})


@pytest.mark.parametrize("data", [b"bad blob 1\nx\n", b"a blob 1\nx", b"a blob 1\nx\nextra"])
def test_batch_rejects_wrong_or_partial_response(data):
    from sdd.design_study.analysis import read_blobs

    with pytest.raises(ValueError):
        list(read_blobs(lambda *a, **kw: data, [("a.cpp", b"a", 1)]))
