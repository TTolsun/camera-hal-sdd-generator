"""Resolve optional compiler evidence once, after validating a single-repository plan."""
from fnmatch import fnmatchcase

import yaml

from .. import weekly_build
from .routes import check
from .witness import dependencies


def settings(path):
    config = yaml.safe_load(path.read_text("utf8"))
    weekly_build.validate_spec(config["build"])
    patterns = config["when_selected"]
    if not isinstance(patterns, list) or not patterns or not all(
            isinstance(p, str) and p.strip() for p in patterns):
        raise ValueError("when_selected requires file patterns")
    return config


def collect(args, snap, goals, plan, save):
    config = settings(args.build_config)
    paths = list(snap["files"])
    check(plan, goals, paths)
    selected = sorted({paths[p["file"] - 1] for ch in plan["chapters"] for p in ch["picks"]})
    matches = [p for p in selected if any(fnmatchcase(p, pat) for pat in config["when_selected"])]
    report = dict(source_commit=args.commit, matched=matches, action="not-needed")
    log = args.out / "build-decision.json"
    if not matches:
        save(log, report)
        return None
    report["action"] = "pending"
    save(log, report)
    stages = []
    evidence = weekly_build.resolve(args.build_config.resolve().parent, config["build"],
                                    {"source": args.commit}, {}, repo=str(args.repo.resolve()), stages=stages, indexed=paths)
    if evidence is None:
        save(log, dict(report, action="skipped", stages=stages))
        return None
    data = dict(source_commit=args.commit, **evidence)
    dependencies(snap, data)
    args.dependencies = args.out / "dependencies.json"
    save(args.dependencies, data)
    save(log, dict(report, stages=stages, action="triggered" if "trigger" in stages else "reused",
                   build_id=data["build_id"], sha256=data["sha256"]))
    return data
