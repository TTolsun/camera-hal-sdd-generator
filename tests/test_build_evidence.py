import json
from types import SimpleNamespace

import pytest
import yaml

from sdd.design_study import build_evidence as build
from sdd.state_io import save


def test_build_after_valid_plan_only(tmp_path, monkeypatch):
    config = tmp_path / "build.yaml"
    config.write_text(yaml.safe_dump(dict(when_selected=["vendor/*.cpp"],
        build=dict(product="x", variant="v", target="hal", toolchain="compiler", probe=["inspect"]))))
    args = SimpleNamespace(build_config=config, repo=tmp_path, commit="abc", out=tmp_path)
    snap = dict(source_commit="abc", files={"main.cpp": {}, "vendor/a.cpp": {}, "a.h": {}})
    pick = dict(file=1, symbols=["read"])
    row = dict(title="topic", task="explain", prior=[], picks=[pick])
    plan = dict(title="book", premise="decision", chapters=[row, row])
    calls = []
    artifact = dict(build_id="1", sha256="h", dependencies={"vendor/a.cpp": ["a.h"]})

    def resolve(base, spec, pins, changes, *, repo, stages, indexed):
        assert pins == {"source": "abc"} and list(snap["files"]) == indexed
        stages.append("probe")
        calls.append(repo)
        return artifact

    monkeypatch.setattr(build.weekly_build, "resolve", resolve)
    assert build.collect(args, snap, {}, plan, save) is None
    assert not calls
    pick["file"] = 4
    with pytest.raises(ValueError):
        build.collect(args, snap, {}, plan, save)
    assert not calls
    pick["file"] = 2
    result = build.collect(args, snap, {}, plan, save)
    assert len(calls) == 1 and result == json.loads(args.dependencies.read_bytes())
    report = json.loads((tmp_path / "build-decision.json").read_bytes())
    assert report["action"] == "reused" and report["matched"] == ["vendor/a.cpp"]
    artifact["dependencies"]["vendor/a.cpp"] = ["unknown.h"]
    with pytest.raises(ValueError):
        build.collect(args, snap, {}, plan, save)
