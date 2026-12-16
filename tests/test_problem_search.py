import json
import subprocess

import pytest

from sdd.design_study.problem_search import scan


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    repo = tmp_path_factory.mktemp("search")

    def git(*args, data=None):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=t@example.org",
                                        "-c", "commit.gpgsign=false", *args], cwd=repo, input=data).decode().strip()

    git("init", "-q")
    git("config", "core.autocrlf", "false")
    files = {
        "docs/design/state.rst": "상태 전환\r\nWhy SwitchMode? We rejected an alternative because of latency.",
        "api/commands.yml": "commands:\n  SwitchMode:\n    description: ownership transfer",
        "src/interfaces.yaml": "interfaces:\n  SwitchMode:\n    description: queue transfer",
        "src/switch.cpp": "void SwitchMode() { queue(); }",
        "include/switch.h": "void SwitchMode();",
        "tests/transfer.cpp": "TEST(SwitchMode, ownership) {}",
        "src/unrelated.cpp": "int x;",
        "private/transfer.cpp": "SwitchMode",
        "deploy/settings.yaml": "commands:\n  SwitchMode:",
        "docs/other.md": "SwitchMode\napi_key: example",
        "misc.yaml": "SwitchMode: 5",
        ".github/actions.yaml": "commands:\n  SwitchMode:",
        "binary.txt": "SwitchMode\0",
        "docs/long.md": ("설명 " * 15 + "RepeatTopic transfer.\r\n") * 200,
    }
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
    git("add", ".")
    target = git("hash-object", "-w", "--stdin", data=b"private/transfer.cpp")
    git("update-index", "--add", "--cacheinfo", f"120000,{target},link.md")
    git("commit", "-qm", "initial")
    commit = git("rev-parse", "HEAD")
    (repo / "src/switch.cpp").write_text("uncommitted changes")
    git("commit", "-qam", "next")
    git("replace", commit, "HEAD")
    return repo, commit, files


def test_project_scope_and_replay(project):
    repo, commit, files = project
    args = repo, commit, ["private/**"], ["SwitchMode"]
    records, report = scan(*args)
    assert set(records) == {"docs/design/state.rst", "api/commands.yml", "src/interfaces.yaml",
                            "src/switch.cpp", "tests/transfer.cpp", "include/switch.h"}
    assert report["source_commit"] == commit
    assert report["skipped"]["nonregular"] == ["link.md"]
    assert report["skipped"]["binary_or_empty"] == ["binary.txt"]
    assert "docs/other.md" in report["skipped"]["sensitive"]
    assert set(report["roles"].values()) == {"document", "api", "implementation", "header", "test"}
    assert report == json.loads(json.dumps(report))
    for name in records:
        assert records[name] == files[name]
        assert report["ranges"][name] == [[0, len(files[name])]]
    assert scan(*args) == (records, report)
    assert not scan(*args, prior=report)[0]


def test_multiround_character_offsets(project):
    repo, commit, files = project
    name = "docs/long.md"
    prior, seen = None, set()
    for _ in range(3):
        records, report = scan(repo, commit, [], ["RepeatTopic"], budget=1600, prior=prior)
        assert list(records) == [name]
        ranges = report["ranges"][name]
        assert records[name] == "\n…\n".join(files[name][a:b] for a, b in ranges)
        assert 0 < len(records[name]) <= 1600
        selected = {i for a, b in ranges for i in range(a, b)}
        assert not selected & seen
        seen.update(selected)
        prior = json.loads(json.dumps(report))
    assert seen == {i for a, b in report["seen"][name] for i in range(a, b)}


def test_invalid_pin_and_scope(project):
    repo, commit, _ = project
    with pytest.raises(ValueError):
        scan(repo, "HEAD", [], ["state"])
    with pytest.raises(ValueError):
        scan(repo, commit, [], ["state"], prior={"source_commit": "a" * 40, "ranges": {}})
    with pytest.raises(ValueError):
        scan(repo, commit, [], ["state"], prior={"source_commit": commit, "ranges": {"src/switch.cpp": [[0, 900]]}})
    with pytest.raises(ValueError):
        scan(repo, commit, [], [" "])
    assert not scan(repo, commit, [], ["state"], budget=0)[0]
    assert not scan(repo, commit, [], ["AbsentKeyword"])[0]
