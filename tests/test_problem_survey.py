"""Exercise whole-book discovery against a pinned Git tree."""
import json
import subprocess
from types import SimpleNamespace

import pytest

from sdd.design_study.problem_survey import survey


BOOK = {"index.md": "# 소개", "first.md": "# 요청\n## 순서", "last.md": "# 버퍼"}
DOC = dict(question="요청을 언제 취소하나요?", importance="취소 조건이 없습니다.",
           file="design/docs/design.md", quote="Prevent lost requests", anchor="first.md",
           terms=["Request", "cancel"])
SOURCE = dict(question="버퍼를 언제 반납하나요?", importance="재사용 조건이 없습니다.",
              file="src/new/buffer.h", quote="Avoid stale buffers", anchor="last.md",
              terms=["Buffer", "release"])


@pytest.fixture
def context(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                                        "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", *args],
                                       cwd=tmp_path).decode().strip()

    git("init", "-q")
    sources = {"docs/design.md": "Prevent lost requests", SOURCE["file"]: "// Avoid stale buffers",
               "src/old/request.cpp": "existing", "private/api.h": "excluded",
               "src/token.h": "sensitive path", "src/key.h": "password=hidden",
               "src/api.yaml": "name: hidden", "docs/decision.md": "secret: hidden"}
    for name, text in sources.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(text.encode())
    git("add", ".")
    git("commit", "-qm", "Prevent queue stalls")
    (tmp_path / SOURCE["file"]).write_bytes(b"uncommitted")
    args = SimpleNamespace(repo=tmp_path, commit=git("rev-parse", "HEAD"), out=tmp_path / "survey")
    paths = {f"missing/{i}.h" for i in range(80)} | {"src/old/request.cpp"}
    return args, SimpleNamespace(exclude=["private/**"]), BOOK, paths


def test_multiple_ranked_gaps_and_pinned_replay(context):
    args = context[0]

    def ask(system, payload, schema):
        assert payload["outline"]["first.md"] == ["# 요청", "## 순서"]
        assert payload["outline"]["last.md"] == ["# 버퍼"]
        records = payload["records"]
        assert set(records) == {DOC["file"], SOURCE["file"], "history/" + args.commit}
        assert "src/old/request.cpp" in records["history/" + args.commit]
        assert records[SOURCE["file"]] == "// Avoid stale buffers"
        return {"problems": [SOURCE, DOC]}

    assert survey(*context, ask, []) == [SOURCE, DOC]
    path = args.out / "sample.json"
    assert json.loads(path.read_bytes())["ranges"] == {SOURCE["file"]: [[0, 22]]}
    args.verify = True
    assert survey(*context, ask, []) == [SOURCE, DOC]
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="재검증"):
        survey(*context, ask, [])
    assert path.read_bytes() == b"{}"


def test_previous_material_is_excluded_and_empty_result_allowed(context):
    def ask(system, payload, schema):
        assert payload["previous"] == [DOC["question"]]
        assert DOC["file"] not in payload["records"]
        assert SOURCE["file"] in payload["records"]
        return {"problems": []}

    assert survey(*context, ask, [DOC]) == []


@pytest.mark.parametrize("case", ["quote", "anchor", "history", "repeat", "previous", "limit"])
def test_invalid_candidates(context, case):
    bad = {"quote": [dict(DOC, quote="made up")], "anchor": [dict(DOC, anchor="index.md")],
           "history": [dict(DOC, file="history/" + context[0].commit, quote=SOURCE["file"])],
           "repeat": [DOC, dict(SOURCE, question=DOC["question"])],
           "previous": [dict(SOURCE, question="  " + DOC["question"])],
           "limit": [dict(DOC, question=str(i)) for i in range(5)]}
    with pytest.raises(ValueError):
        survey(*context, lambda *_: {"problems": bad[case]}, [DOC] if case == "previous" else [])
