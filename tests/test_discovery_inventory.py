import subprocess

import pytest

from sdd.design_study.inventory import inventory


@pytest.fixture
def project(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    for name, data in {
        "src/main.cc": b"""// class Bogus
/* #include <other/local.h> */
#include "local.h"
#include <api/base.hpp>
#include "ambiguous.h"
#include "skip.h"
#include "link.h"
#include "../global.h"
#include <missing>
class Real {};
int Real::run() { return 1; }
""",
        "src/local.h": b"enum class Event {};",
        "global.h": b"int n;",
        "inc/api/base.hpp": b"struct Base {};",
        "other/local.h": b"int n;",
        "other/ambiguous.h": b"int n;",
        "inc/ambiguous.h": b"int n;",
        "src/skip.h": b"int n;",
        "docs/example.cc": b"class Guide {};",
        "manual.md": b"guide",
        "empty.h": b"   ",
        "binary.h": b"\0",
        "invalid.h": b"\xff",
        "big.cpp": b"x" * 150001,
        "bigger.cpp": b"x" * 600001,
    }.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
    git("add", ".")
    oid = git("rev-parse", ":global.h")
    git("update-index", "--add", "--cacheinfo", f"120000,{oid},src/link.h")
    git("-c", "user.name=Tester", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false",
        "commit", "-qm", "fixture")
    (tmp_path / "global.h").write_text("uncommitted")
    return git


def test_scan_pinned_revision_and_skip_ambiguous_targets(tmp_path, project):
    commit = project("rev-parse", "HEAD")
    result = inventory(tmp_path, commit, ["**/skip.h"])
    assert result["source_commit"] == commit
    files = result["files"]
    assert result["tracked"] == 16 == len(files) + sum(result["skipped"].values())
    assert result["skipped"] == dict(nonregular=1, noncode=2, excluded=1, binary=1, large=2, empty=1, encoding=1)
    assert result["skipped_paths"] == dict(
        nonregular=["src/link.h"], noncode=["docs/example.cc", "manual.md"], excluded=["src/skip.h"],
        binary=["binary.h"], large=["big.cpp", "bigger.cpp"], empty=["empty.h"], encoding=["invalid.h"],
    )
    assert files["global.h"] == dict(oid=project("rev-parse", "HEAD:global.h"),
                                    size=6, symbols=[], includes=[])
    assert files["src/main.cc"]["symbols"] == ["Real", "Real::run"]
    assert files["src/local.h"]["symbols"] == ["Event"]
    assert files["src/main.cc"]["includes"] == ["global.h", "inc/api/base.hpp", "src/local.h"]
    project("config", "core.bare", "true")
    assert inventory(tmp_path / ".git", commit, ["**/skip.h"]) == result


def test_reject_symbolic_refs_and_noncommits(tmp_path, project):
    for ref in ["HEAD", project("rev-parse", "HEAD:src/main.cc")]:
        with pytest.raises(ValueError, match="커밋"):
            inventory(tmp_path, ref, [])
