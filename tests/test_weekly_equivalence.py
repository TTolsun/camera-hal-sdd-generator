"""Business invariants for optimized weekly inputs, independent of model calls."""
from sdd import weekly


def test_snapshot_and_citations_use_pinned_sources(tmp_path):
    source = tmp_path / "vendor"
    source.mkdir()
    git = lambda *args: weekly.git(source, *args)
    git("init", "-q", "-b", "develop")
    for text in ("old", "new"):
        (source / "path with spaces.cpp").write_text(text)
        git("add", ".")
        git("-c", "user.name=Trial", "-c", "user.email=t@example.org",
            "-c", "commit.gpgsign=false", "commit", "-qm", text)
    prior = git("rev-parse", "HEAD~1")
    pin = git("rev-parse", "HEAD")
    (source / "path with spaces.cpp").write_text("uncommitted")
    repos, pins = {"ged": source}, {"ged": pin}
    pages = {"first": f"ged@{prior}", "second": f"ged@{prior}"}
    row = weekly.verify_references(pages, repos, pins)[f"ged@{prior}"]
    assert row == dict(commit=prior, subject="old", pages=list(pages),
                       paths=["path with spaces.cpp"], changed_since=["path with spaces.cpp"])
    root = tmp_path / "merged.git"
    commit = weekly.snapshot(root, pins, repos)
    assert weekly.git(root, "show", commit + ":ged/path with spaces.cpp") == "new"
