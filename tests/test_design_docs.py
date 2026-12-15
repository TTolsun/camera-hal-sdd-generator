import json
import subprocess

import pytest

from sdd.design_study.design_docs import discover


@pytest.fixture
def project(tmp_path):
    def git(*args, data=None):
        return subprocess.check_output(["git", *args], cwd=tmp_path, input=data).decode().strip()

    git("init", "-q")
    for path, text in {
        "docs/design/gain.rst": "세부 내용\r\n" * 200 + "GainControl rejected alternatives because of latency.\n" * 10,
        "docs/api.md": "GainControl\n" * 300,
        "docs/adr/queue.adr": "Queue ownership. Rejected alternatives and consequences.",
        "private/gain.md": "GainControl rationale",
        "binary.txt": "GainControl\0",
        "src/gain.cpp": "// GainControl rationale",
    }.items():
        file = tmp_path / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode())
    git("config", "core.autocrlf", "false")
    git("add", ".")
    target = git("hash-object", "-w", "--stdin", data=b"private/gain.md")
    git("update-index", "--add", "--cacheinfo", f"120000,{target},linked.md")
    git("-c", "user.name=Tester", "-c", "user.email=test@example.org", "commit", "-qm", "docs")
    (tmp_path / "docs/design/gain.rst").write_text("uncommitted changes")
    (tmp_path / "design.md").write_text("GainControl alternatives")
    return tmp_path, git("rev-parse", "HEAD")


def test_only_pinned_regular_docs_and_replayable_offsets(project):
    root, commit = project
    args = root, commit, ["src/gain.cpp"], ["GainControl"], ["private/**"], 180
    excerpts, report = discover(*args)
    assert (excerpts, report) == discover(*args)
    assert json.loads(json.dumps(report)) == report
    key = "design/docs/design/gain.rst"
    assert list(excerpts) == [key] and len(excerpts[key]) <= 180
    assert "rejected alternatives" in excerpts[key]
    text = subprocess.check_output(["git", "show", f"{commit}:docs/design/gain.rst"], cwd=root).decode()
    [[start, end]] = report["ranges"][key]
    assert text[start:end] == excerpts[key]
    assert report["remaining"][key] == [[0, start], [end, len(text)]]
    assert report["examined"]["docs/design/gain.rst"] == len(text)
    assert report["non_document_count"] == 1
    assert report["skipped"] == dict(nonregular=["linked.md"], binary_or_empty=["binary.txt"],
                                     excluded=["private/gain.md"], unrelated=["docs/adr/queue.adr"],
                                     budget=["docs/api.md"])


def test_source_stems_without_terms_and_no_spurious_match(project):
    assert list(discover(*project, ["src/queue.cpp"], [], [], 500)[0]) == ["design/docs/adr/queue.adr"]
    assert not discover(*project, [], ["Viewfinder"], [], 500)[0]
    assert not discover(*project, ["src/queue.cpp"], [], [], 0)[0]
    with pytest.raises(ValueError, match="commit"):
        discover(project[0], "HEAD", [], [], [], 20)
