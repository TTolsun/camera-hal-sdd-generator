"""Business invariants for optimized weekly inputs, independent of model calls."""
from sdd import weekly


def test_snapshot_and_citations_use_pinned_sources(tmp_path, monkeypatch):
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
    root = tmp_path / "sources.git"
    packs = {}
    commit = weekly.snapshot(root, pins, repos, packs=packs)
    previous_git = weekly.git
    calls = []

    def traced(directory, command, *args, **kw):
        calls.append(command)
        return previous_git(directory, command, *args, **kw)

    monkeypatch.setattr(weekly, "git", traced)
    old = {f"ged@{prior}": row}
    assert weekly.verify_references(pages, repos, pins, old, pins) == old
    assert calls == []
    weekly.verify_references(pages, repos, pins, old, {"ged": prior})
    assert "merge-base" in calls
    other = tmp_path / "second.git"
    second = weekly.snapshot(other, pins, repos, prior=tmp_path, previous=packs)
    assert "pack-objects" not in calls
    root.rename(tmp_path / "old.git")
    assert weekly.git(other, "show", second + ":ged/path with spaces.cpp") == "new"
    (tmp_path / "old.git").rename(root)
    next(iter(packs.values())).update({"invalid": "bad"})
    weekly.snapshot(tmp_path / "third.git", pins, repos, prior=tmp_path, previous=packs)
    assert "pack-objects" in calls
    assert weekly.git(root, "show", commit + ":ged/path with spaces.cpp") == "new"


def test_policy_tracks_review_inputs_but_not_operator_commands(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from sdd.design_study import reuse

    root = tmp_path / "sdd"
    study = root / "design_study"
    study.mkdir(parents=True)
    monkeypatch.setattr(reuse, "__file__", str(study / "reuse.py"))
    args = SimpleNamespace(config=root / "writer", review_config=root / "review")
    cfg = SimpleNamespace(style_dir=root)
    inputs = [args.config, args.review_config, root / "README.md", study / "author.py"]
    for file in inputs:
        file.write_text("original")
    from sdd import editorial
    import shutil
    guides = tmp_path / "skills"
    shutil.copytree(editorial._SKILLS, guides)
    monkeypatch.setattr(editorial, "_SKILLS", guides)
    before = reuse.policy(args, cfg)
    skill, cases = editorial._bundle("technical-writing")
    original = cases.read_text("utf8")
    cases.write_text("More examples\n" + original, "utf8")
    skill.write_text(skill.read_text("utf8").replace("description: ", "description: revised "), "utf8")
    assert reuse.policy(args, cfg) == before
    cases.write_text(original.replace("\n> ", "\n> 수정 ", 1), "utf8")
    assert reuse.policy(args, cfg) != before
    parts = original.split("\n> ", 2)
    cases.write_text(parts[0] + "\n> " + parts[1] + "\n> 수정 " + parts[2], "utf8")
    assert reuse.policy(args, cfg) != before
    cases.write_text(original, "utf8")
    inputs_with_rules = skill.read_text("utf8")
    skill.write_text(inputs_with_rules + "검토 지침 추가", "utf8")
    assert reuse.policy(args, cfg) != before
    skill.write_text(inputs_with_rules, "utf8")
    (root / "trials.txt").write_text("evaluate.py\n")
    (root / "evaluate.py").write_text("# trial")
    (root / "cli.py").write_text("# operator change")
    (root / "automation.py").write_text("# cron change")
    assert reuse.policy(args, cfg) == before
    for file in inputs:
        file.write_text("changed")
        assert reuse.policy(args, cfg) != before
        file.write_text("original")
    for name in ("writer.local", "review.local"):
        override = root / name
        override.write_text("model: updated")
        assert reuse.policy(args, cfg) != before
        override.unlink()
        assert reuse.policy(args, cfg) == before
