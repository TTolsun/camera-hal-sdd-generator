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


def test_korean_terms_and_unrelated_non_utf8_filename(tmp_path):
    def git(*args, data=None):
        return subprocess.check_output(["git", *args], cwd=tmp_path, input=data).strip()

    git("init", "-q")
    # Build the tree directly: some filesystems cannot represent arbitrary path bytes.
    text = "설명 " * 120 + "버퍼를 반환하고 소유권을 넘긴다." + " 설명" * 120
    oid = git("hash-object", "-w", "--stdin", data=text.encode())
    tree = git("mktree", "-z", data=b"".join(b"100644 blob " + oid + b"\t" + raw + b"\0"
                                            for raw in [b"notes.md", b"unrelated-\xff.cpp"]))
    commit = git("-c", "user.name=Tester", "-c", "user.email=test@example.org",
                 "commit-tree", tree.decode(), "-m", "docs").decode()
    excerpts, report = discover(tmp_path, commit, [], ["버퍼", "소유권"], [], 55)
    assert "버퍼를 반환하고 소유권을 넘긴다" in excerpts["design/notes.md"]
    assert report["skipped"]["path_encoding"] == [r"unrelated-\xff.cpp"]
    assert report == json.loads(json.dumps(report))
    by_stem, _ = discover(tmp_path, commit, ["src/소유권.cpp"], [], [], 55)
    assert "소유권을" in by_stem["design/notes.md"]


def test_sensitive_documents_never_enter_survey_or_targeted_search(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                                        "-c", "commit.gpgsign=false", *args], cwd=tmp_path).decode().strip()

    git("init", "-q")
    docs = {
        "design.md": "Queue rationale",
        "docs/.internal/decision.md": "Queue rationale hidden",
        "keys/credentials.md": "Queue rationale confidential",
        "docs/architecture.rst": "Queue rationale\n" + "details\n" * 2000 + "api_key: sentinel",
        "notes.txt": "Queue rationale\n-----BEGIN PRIVATE KEY-----",
        "docs/decisions.md": "Queue rationale https://user:sentinel@example.org",
    }
    for name, text in docs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git("add", "-f", ".")
    git("commit", "-qm", "Initial")
    commit = git("rev-parse", "HEAD")
    for survey in (True, False):
        records, report = discover(tmp_path, commit, [], [] if survey else ["Queue"], [], 32000, survey=survey)
        assert records == {"design/design.md": "Queue rationale"}
        assert list(report["examined"]) == ["design.md"]
        assert report["skipped"]["excluded"] == ["docs/.internal/decision.md"]
        assert set(report["skipped"]["sensitive"]) == set(list(docs)[2:])
        assert "sentinel" not in json.dumps(report)
