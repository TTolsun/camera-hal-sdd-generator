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
