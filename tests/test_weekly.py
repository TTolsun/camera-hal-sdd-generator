import json
import subprocess
import sys
from types import SimpleNamespace

import pytest
import yaml

from sdd import weekly
from sdd.cli_agent import arguments
from sdd.design_study.inventory import inventory


def commit(path):
    weekly.git(path, "add", ".")
    weekly.git(path, "-c", "user.email=t@example.org", "-c", "user.name=T", "-c",
               "commit.gpgsign=false", "commit", "-qm", "change")


def test_scoped_wiki_preserves_roles_and_falls_back_on_uncertain_history(tmp_path, monkeypatch):
    from sdd.design_study.decisions_book import chapter_guide
    repos = {}
    for name in ["common", "ged", "mcd", "aidl"]:
        root = tmp_path / name
        root.mkdir()
        weekly.git(root, "init", "-q", "-b", "develop")
        (root / "port.cpp").write_text("int stop() { return 0; }")
        commit(root)
        repos[name] = dict(path=name, role="vendor" if name in ("ged", "mcd") else name)
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "index.md").write_text("[[ged]] [[mcd]]")
    config = tmp_path / "job.yaml"
    config.write_text(yaml.safe_dump(dict(repositories=repos, incremental=True, writer="a", reviewer="b",
                                          output="output", wiki="wiki")))
    monkeypatch.setattr("sdd.config.load", lambda *a, **kw: SimpleNamespace(agent=SimpleNamespace(max_input_chars=96000)))
    monkeypatch.setattr("sdd.design_study.reuse.policy", lambda *a: "same")
    jobs = []

    def stop_before_llm(args):
        jobs.append(args)
        args.out.mkdir()
        (args.out / "site-check.json").write_text("{}")
        return 0

    monkeypatch.setattr("sdd.design_study.__main__.run", stop_before_llm)
    assert weekly.update(config) == 0
    config.write_text(config.read_text() + "schedule: {time: '05:00'}\njobs: 3\n")
    assert weekly.update(config) == 0 and len(jobs) == 1
    for name in ("ged", "mcd"):
        root = tmp_path / name
        (root / "port.cpp").write_text("int stop() { return 1; }")
        commit(root)
        (wiki / (name + ".md")).write_text(name + "@" + weekly.git(root, "rev-parse", "HEAD"))
    assert weekly.update(config) == weekly.update(config) == 0
    assert len(jobs) == 2
    job = jobs[-1]
    assert job.previous_book == jobs[0].out
    assert job.changed_paths == {"ged/port.cpp", "mcd/port.cpp"}
    guide = chapter_guide(job.wiki_guide, job.wiki_links, {"ged/port.cpp"})
    assert set(guide["wiki"]) == {"index.md", "ged.md"}
    assert guide["repositories"]["mcd"]["role"] == "vendor"
    assert chapter_guide(job.wiki_guide, job.wiki_links, {"common/port.cpp"}) == job.wiki_guide
    combined = (wiki / "ged.md").read_text() + " and " + (wiki / "mcd.md").read_text()
    (wiki / "ged.md").write_text(combined)
    assert weekly.update(config) == 0
    assert jobs[-1].previous_book == job.out
    assert jobs[-1].changed_paths == {"ged/port.cpp", "mcd/port.cpp"}
    assert weekly.update(config) == 0 and len(jobs) == 3
    (wiki / "ged.md").write_text(combined.split()[0])
    assert weekly.update(config) == 0 and not hasattr(jobs[-1], "previous_book")
    (wiki / "ged.md").write_text("No commit reference")
    assert weekly.update(config) == 0 and not hasattr(jobs[-1], "previous_book")

    config.write_text(config.read_text() + "build: {product: p, variant: v, target: t, toolchain: c, probe: [ci]}\n")
    monkeypatch.setattr("sdd.config.validate_profiles", lambda *a: None)
    artifact = dict(build_id="1", sha256="edges", dependencies={"ged/port.cpp": ["common/port.cpp"]})
    monkeypatch.setattr("sdd.weekly_build.resolve", lambda *a: dict(artifact))
    assert weekly.update(config) == 0
    assert json.loads(jobs[-1].dependencies.read_bytes())["source_commit"] == jobs[-1].commit
    count = len(jobs)
    assert weekly.update(config) == 0 and len(jobs) == count
    artifact["build_id"] = "2"
    assert weekly.update(config) == 0 and len(jobs) == count + 1
    state = tmp_path / "output/current.json"
    baseline = state.read_bytes()
    monkeypatch.setattr("sdd.weekly_build.resolve", lambda *a: pytest.fail("unexpected build"))
    assert weekly.update(config, check=True) == 0 and state.read_bytes() == baseline


def test_real_repositories_and_wiki(tmp_path, monkeypatch):
    repos = {}
    for key in ("common", "ged", "mcd", "aidl"):
        path = tmp_path / key
        path.mkdir()
        weekly.git(path, "init", "-q", "-b", "develop")
        if key == "aidl":
            (path / "IPort.aidl").write_text("interface IPort {}")
        else:
            (path / "port.cpp").write_text("void Port::stop() {}")
        commit(path)
        repos[key] = dict(path=key, role="vendor" if key in ("ged", "mcd") else key)
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "index.md").write_text("[[Port]]")
    page = wiki / "Port.md"
    sha = weekly.git(tmp_path / "ged", "rev-parse", "HEAD")
    page.write_text("ownership ged@" + sha)
    config = dict(repositories=repos, wiki="wiki", output="private", writer="a", reviewer="b")
    path = tmp_path / "weekly.yaml"
    path.write_text(yaml.safe_dump(config))
    monkeypatch.setattr("sdd.config.load", lambda *a, **kw: SimpleNamespace(agent=SimpleNamespace(max_input_chars=96000)))
    calls = []

    def run(args):
        calls.append(args)
        found = inventory(args.repo, args.commit, [])["files"]
        assert found["aidl/IPort.aidl"]["symbols"] == ["IPort"]
        assert len(found) == 4
        assert args.wiki_guide["repositories"]["ged"]["role"] == "vendor"
        args.out.mkdir()
        (args.out / "site-check.json").write_text("{}")
        return 0
    monkeypatch.setattr("sdd.design_study.__main__.run", run)
    assert weekly.update(path) == weekly.update(path) == 0
    assert len(calls) == 1 and calls[0].wiki_guide["wiki"]["Port.md"] == "ownership ged@" + sha
    assert calls[0].wiki_guide["verified"]["ged@" + sha]["paths"] == ["port.cpp"]
    state = tmp_path / "private/current.json"
    baseline = state.read_bytes()
    for n in range(2):
        (tmp_path / "mcd/port.cpp").write_text(f"int value = {n};")
        commit(tmp_path / "mcd")
    page.write_text("revised")
    monkeypatch.setattr("sdd.design_study.__main__.run", lambda args: 1)
    assert weekly.update(path) == 1 and state.read_bytes() == baseline
    monkeypatch.setattr("sdd.design_study.__main__.run", run)
    assert weekly.update(path) == 0
    assert calls[-1].wiki_guide["wiki"]["Port.md"] == "revised"
    history = json.loads((calls[-1].out.parent / "history.json").read_bytes())
    assert len(history["mcd"]["commits"]) == 2 and not history["common"]["commits"]


def test_weekly_schedule_and_print_protocol(tmp_path, monkeypatch, capsys):
    config = tmp_path / "weekly.yaml"
    config.write_text("schedule: {time: '06:15', timezone: UTC, weekday: 5}")
    monkeypatch.setattr(sys, "argv", ["weekly", str(config), "--print-cron"])
    assert weekly.main() == 0
    assert "15 6 * * 5 " in capsys.readouterr().out
    cfg = SimpleNamespace(runner="opencode", command=["opencode-perm", "-p"], model="", args=[])
    assert arguments(cfg) == []
    cfg.model = "unexpected"
    with pytest.raises(ValueError):
        arguments(cfg)



def test_uncertain_wiki_scope():
    coverage = dict(partial=[], skipped=[], deleted=[])
    refs = {"vendor@1234567": dict(pages=["design.md"], commit="1234567", paths=["port.cc"])}
    assert weekly.wiki_impact(["design.md"], refs, {}, coverage) == {"vendor/port.cc"}
    assert weekly.wiki_impact(["index.md"], refs, {}, coverage) is None
    for key in coverage:
        assert weekly.wiki_impact(["design.md"], refs, {}, dict(coverage, **{key: ["design.md"]})) is None



def test_wiki_lineage_uses_pinned_blobs_and_repository_names(tmp_path):
    roots, tips, pages = {}, {}, {}
    for name in ("a", "b"):
        root = tmp_path / name
        root.mkdir()
        weekly.git(root, "init", "-q", "-b", "develop")
        (root / "port [1].cc").write_text("initial")
        commit(root)
        cited = weekly.git(root, "rev-parse", "HEAD")
        pages[name + ".md"] = name + "@" + cited
        (root / ("port [1].cc" if name == "a" else "other.cc")).write_text("updated")
        commit(root)
        roots[name], tips[name] = root, weekly.git(root, "rev-parse", "HEAD")
        (root / "port [1].cc").write_text("not committed")
    refs = weekly.verify_references(pages, roots, tips)
    assert refs[pages["a.md"]]["changed_since"] == ["port [1].cc"]
    assert refs[pages["b.md"]]["changed_since"] == []


def test_source_only_preflight_and_unchanged_repositories(tmp_path, monkeypatch, capsys):
    root = tmp_path / "board"
    root.mkdir()
    weekly.git(root, "init", "-q", "-b", "develop")
    (root / "IPort.aidl").write_text("interface IPort {}")
    commit(root)
    path = tmp_path / "weekly.yaml"
    settings = dict(repositories={"board": dict(path="board", role="interface")}, wiki=None,
                    writer="write", reviewer="review", output="private")
    path.write_text(yaml.safe_dump(settings))
    monkeypatch.setattr("sdd.config.load", lambda *a, **kw: SimpleNamespace(agent=SimpleNamespace(kind="cli")))
    assert weekly.update(path, check=True) == 0
    result = json.loads(capsys.readouterr().out)
    assert not result["unchanged"] and result["wiki_pages"] == 0
    assert result["repositories"]["board"]["role"] == "interface"
    assert not (tmp_path / "private").exists()
    state, *_ = weekly.changes(tmp_path, settings, {})
    git = weekly.git
    commands = []

    def traced(root, cmd, *args):
        commands.append(cmd)
        return git(root, cmd, *args)

    monkeypatch.setattr(weekly, "git", traced)
    _, _, _, _, logs = weekly.changes(tmp_path, settings, state)
    assert logs["board"]["paths"] == logs["board"]["commits"] == []
    assert not {"diff", "log", "merge-base"}.intersection(commands)
    settings["wiki"] = "missing"
    path.write_text(yaml.safe_dump(settings))
    with pytest.raises(FileNotFoundError):
        weekly.update(path, check=True)
