import json
import subprocess

import pytest

from sdd.design_study.history import discover


def git(repo, *args):
    return subprocess.check_output(["git", "-c", "user.name=Example", "-c", "user.email=x@example.org",
                                    "-c", "commit.gpgsign=false", *args], cwd=repo).decode().strip()


def change(repo, title, body="", name="camera.cpp"):
    (repo / name).write_text(title + "\n", encoding="utf-8")
    git(repo, "add", "--", name)
    git(repo, "commit", "-qm", title, "-m", body)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture(scope="module")
def history(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("history")
    git(tmp_path, "init", "-q")
    change(tmp_path, "Initial layout")
    (tmp_path / "private.cpp").write_text("secret")
    git(tmp_path, "add", "private.cpp")
    reason = change(tmp_path, "Buffer completion",
                    "Wait for the fence instead of returning immediately because ownership changes.\n"
                    "Ask contact@example.org about the older approach.\n\n"
                    "Reviewed-by: Anonymous <review@example.org>\nSigned-off-by: User <user@example.org>")
    change(tmp_path, "Confidential reason", name="private.cpp")
    change(tmp_path, "Architecture narrative", "Prevent a deadlock by preserving the queue.", name="design.rst")
    pin = change(tmp_path, "Fix typo in buffer completion")
    future = change(tmp_path, "Future implementation", "Buffer completion must change because of races.")
    git(tmp_path, "replace", reason, future)
    return tmp_path, pin, reason


def test_prioritize_pinned_decision(history):
    repo, pin, reason = history
    sources, report = discover(repo, pin, ["camera.cpp", "private.cpp", "design.rst", "missing.cpp",
                                          "unrelated.png"], ["buffer", "completion"], ["private*"], 3000)
    assert next(iter(sources)) == "history/" + reason
    excerpt = sources["history/" + reason]
    assert "instead of returning" in excerpt and "camera.cpp +1 -1" in excerpt
    assert "Architecture narrative" in str(sources)
    for text in ["Future", "Confidential", "private.cpp", "@", "Reviewed-by", "Anonymous", "typo"]:
        assert text not in str(sources)
    assert report["skipped"]["private.cpp"] == "excluded"
    assert report["paths"] == ["camera.cpp", "design.rst"]
    assert report["source_commit"] == pin and reason in report["examined"]
    assert not json.loads(json.dumps(report))["shallow"]


@pytest.mark.parametrize("budget", [0, 65, 130, 500])
def test_budget(history, budget):
    repo, pin, _ = history
    excerpts, report = discover(repo, pin, ["camera.cpp"], [], [], budget)
    assert sum(map(len, excerpts.values())) <= budget
    if budget == 130:
        assert report["selected"][0]["truncated"]


def test_shallow_boundary(tmp_path):
    git(tmp_path, "init", "-q")
    change(tmp_path, "Earlier source")
    pin = change(tmp_path, "Snapshot")
    (tmp_path / ".git/shallow").write_bytes((pin + "\n").encode())
    excerpts, report = discover(tmp_path, pin, ["camera.cpp"], [], [], 2000)
    assert report["shallow"] and "Shallow" in report["remaining"]
    assert not excerpts


def test_invalid_inputs(history):
    repo, pin, _ = history
    for path in ["../camera.cpp", "/camera.cpp", ":(glob)*", "./camera.cpp", "x\n.cpp", ""]:
        with pytest.raises(ValueError):
            discover(repo, pin, [path], [], [], 300)
    for bad in ["HEAD", pin[:9], git(repo, "rev-parse", "HEAD:camera.cpp")]:
        with pytest.raises(ValueError):
            discover(repo, bad, ["camera.cpp"], [], [], 300)
    assert not discover(repo, pin, ["camera.cpp"], [], ["**/*.cpp"], 300)[0]


def test_sensitive_paths_and_commit_messages_are_skipped(tmp_path):
    git(tmp_path, "init", "-q")
    clean = change(tmp_path, "Queue update", "Avoid a race because requests own buffers.")
    hidden = change(tmp_path, "Queue hidden", name=".internal.cpp")
    protected = change(tmp_path, "Queue private", name="credentials.cpp")
    first = change(tmp_path, "Queue change", "Use https://user:sentinel@example.org instead.")
    second = change(tmp_path, "Queue fix", "Why this is necessary.\n\nReviewed-by: Test\npassword=sentinel")
    records, report = discover(tmp_path, second, ["camera.cpp", ".internal.cpp", "credentials.cpp"],
                               ["Queue"], [], 5000)
    assert list(records) == ["history/" + clean]
    assert report["paths"] == ["camera.cpp"]
    assert {hidden, protected}.isdisjoint(report["examined"])
    assert report["skipped"] == {
        ".internal.cpp": "excluded", "credentials.cpp": "sensitive",
        "history/" + first: "sensitive", "history/" + second: "sensitive",
    }
    assert "sentinel" not in json.dumps([records, report])
