import subprocess
from types import SimpleNamespace as NS

import pytest

from sdd.design_study.edition_delta import _matches_change, check_delta


BOOK = {"index.md": "# Overview", "chapter-01.md": "# Scheduling"}


@pytest.fixture
def edition(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path).decode().strip()

    git("init", "-q")

    def commit(text, *, executable=False):
        (tmp_path / "src.cpp").write_text(text)
        git("add", "src.cpp")
        if executable:
            git("update-index", "--chmod=+x", "src.cpp")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org",
            "commit", "-qm", "change")
        return git("rev-parse", "HEAD")

    base = commit("first();\nstart();\n")
    args = NS(repo=tmp_path, commit=commit("first();\nstop();\n"))
    (tmp_path / "src.cpp").write_text("worktree")
    return args, NS(exclude=[]), base, commit


def test_delta_reviews_committed_source_and_changed_lines_only(edition):
    args, cfg, base, _ = edition
    result = dict(coverage=list(BOOK), evidence=[dict(file="src.cpp", quote="stop()")],
                  issues=[], rationale="Unrelated")

    def ask(system, payload, schema):
        change = payload["changes"]["src.cpp"]
        assert change["source"] == "first();\nstop();\n"
        assert "-start();" in change["diff"] and "+stop();" in change["diff"]
        assert payload["articles"] == BOOK
        return result

    assert check_delta(args, cfg, args.commit, BOOK, None) == dict(changed=[], verdict=None)
    assert check_delta(args, cfg, base, BOOK, ask) == dict(changed=["src.cpp"], verdict=result)
    result["issues"] = ["invalid sequence"]
    with pytest.raises(ValueError, match="invalid sequence"):
        check_delta(args, cfg, base, BOOK, ask)
    result["issues"] = []
    result["evidence"][0]["quote"] = "first()"
    with pytest.raises(ValueError, match="근거"):
        check_delta(args, cfg, base, BOOK, ask)
    result["coverage"] = ["chapter-01.md"]
    with pytest.raises(ValueError, match="개요"):
        check_delta(args, cfg, base, BOOK, ask)


def test_delta_rejects_unsafe_input_before_review(edition):
    args, cfg, base, commit = edition
    with pytest.raises(ValueError, match="선조"):
        check_delta(NS(repo=args.repo, commit=base), cfg, args.commit, BOOK, None)
    with pytest.raises(ValueError, match="제외"):
        check_delta(args, NS(exclude=["src.cpp"]), base, BOOK, None)
    args.commit = commit("secret=value\n")
    with pytest.raises(ValueError, match="민감"):
        check_delta(args, cfg, base, BOOK, None)
    args.commit = commit("x" * 160000)
    with pytest.raises(ValueError, match="한도"):
        check_delta(args, cfg, base, BOOK, None)


def test_single_character_must_match_whole_changed_line():
    patch = "diff --git a/x b/x\n@@ -1 +1 @@\n-0\n+10\n"
    assert _matches_change(patch, "0")
    assert not _matches_change(patch, "1")
    assert _matches_change("header\n@@ -1 +1 @@\n+\n", "+")
    assert _matches_change("header\n@@ -1 +1 @@\n-  \n", "-  ")


def test_missing_reference_stops_before_review(edition):
    args, cfg, base, _ = edition
    subprocess.run(["git", "update-index", "--force-remove", "src.cpp"], cwd=args.repo, check=True)
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org",
                    "commit", "-qm", "remove"], cwd=args.repo, check=True)
    args.commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=args.repo).decode().strip()
    for kind in ("source", "design"):
        with pytest.raises(ValueError, match="근거 경로"):
            check_delta(args, cfg, base, BOOK, None, references={"x.html": [kind + "/src.cpp"]})


@pytest.mark.parametrize("mode_only", [False, True])
def test_delta_mode_or_single_character_evidence(edition, mode_only):
    args, cfg, _, commit = edition
    base = commit("0\n")
    args.commit = commit("0\n" if mode_only else "1\n", executable=True)
    evidence = dict(file="src.cpp", quote="new mode 100755" if mode_only else "1")

    def ask(system, payload, schema):
        assert ("new mode" in system) == mode_only
        return dict(coverage=list(BOOK), evidence=[evidence], issues=[], rationale="Checked")

    assert check_delta(args, cfg, base, BOOK, ask)["changed"] == ["src.cpp"]
    evidence["quote"] = "100755" if mode_only else "new mode 100755"
    with pytest.raises(ValueError, match="근거"):
        check_delta(args, cfg, base, BOOK, ask)
