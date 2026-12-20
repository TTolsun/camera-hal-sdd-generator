"""Offline inventory for interrupted runs. Never issue a new review verdict."""
import argparse
import json
from pathlib import Path

from .reuse import digest, section_index
from .reader_edit import READER_TASKS, reader_probe


def inventory(root, state):
    rows = {}
    verified = state["verified"]
    checks = state.get("cross_checks", {})
    if not verified or checks.keys() - verified.keys():
        raise ValueError("Invalid chapter set")
    def inside(name):
        path = (root / name).resolve()
        path.relative_to(root.resolve())
        return path

    root = root.resolve()
    for key, original in verified.items():
        spec = json.loads(inside(key + ".json").read_bytes())
        if spec["source_commit"] != state["source"]:
            raise ValueError(f"{key}: source mismatch")
        if digest((inside(original["folder"]) / "article.md").read_bytes()) != original["sha256"]:
            raise ValueError(f"{key}: changed manuscript")
        check = checks.get(key)
        revised = check and check["passed"]
        folder = inside(check["path"] if revised else original["folder"])
        artifacts = {name: (folder / name).read_bytes() for name in
                     ("article.md", "draft.json", "knowledge.json", "evaluation.json")}
        hashes = {name: digest(raw) for name, raw in artifacts.items()}
        if revised and hashes != check["files"]:
            raise ValueError(f"{key}: revision mismatch")
        if json.loads(artifacts["evaluation.json"])["passed"] is not True:
            raise ValueError(f"{key}: failed chapter")
        draft = json.loads(artifacts["draft.json"])
        knowledge = json.loads(artifacts["knowledge.json"])
        feedback = ""
        if check and not revised:
            failed = inside(check["path"]) / "evaluation.json"
            raw = failed.read_bytes()
            if digest(raw) != check["files"]["evaluation.json"] or json.loads(raw)["passed"] is not False:
                raise ValueError(f"{key}: invalid pending evaluation")
            feedback = json.loads(raw)["feedback"]
        rows[key] = dict(title=draft.get("title", ""), tasks=len(spec.get("tasks", [])),
                         feedback=feedback, spec=digest((root / (key + ".json")).read_bytes()),
                         folder=folder.relative_to(root).as_posix(), hashes=hashes,
                         probes={str(i): reader_probe(s["lead"]) for i, s in enumerate(draft["sections"], 1)},
                         sections=len(draft["sections"]), evidence=section_index(draft, knowledge),
                         pending=bool(check and not revised))
    return dict(reader_tasks=READER_TASKS, source=state["source"], base=state["base"], count=len(rows),
                sections=sum(r["sections"] for r in rows.values()),
                pending=[k for k, v in rows.items() if v["pending"]], chapters=rows)


def seed(root, report, key, commit, limit):
    """Restore writing inputs only. Never skip analysis or either independent test."""
    from .author import checked, markdown
    row = report["chapters"][key]
    folder = (root / row["folder"]).resolve()
    folder.relative_to(root.resolve())
    spec = (root / (key + ".json")).read_bytes()
    if (commit != report["source"] or digest(spec) != row["spec"]
            or json.loads(spec)["source_commit"] != commit):
        raise ValueError("Checkpoint inputs changed")
    raw = {name: (folder / name).read_bytes() for name in
           ("article.md", "draft.json", "knowledge.json", "evaluation.json")}
    if {k: digest(v) for k, v in raw.items()} != row["hashes"]:
        raise ValueError("Checkpoint content changed")
    draft, knowledge = (json.loads(raw[k + ".json"]) for k in ("draft", "knowledge"))
    checked(draft, knowledge, limit)
    if markdown(draft, max_nodes=limit) != raw["article.md"].decode():
        raise ValueError("Draft and article differ")
    note = "기존 글의 근거와 독자 판단을 다시 확인하고 필요한 절만 수정하세요."
    return draft, knowledge, note + row["feedback"]


def work_plan(report, targets, costs):
    """Schedule editorial work, never carry over source or reading verdicts."""
    if targets["source"] != report["source"] or targets["base"] != report["base"]:
        raise ValueError("Plan and checkpoint differ")
    changes = targets["sections"]
    if changes.keys() - report["chapters"].keys():
        raise ValueError("Unknown chapter")
    stages = costs["stages"]

    def estimate(names):
        return {field: round(sum(stages[n][field] / stages[n]["calls"] for n in names))
                for field in ("tokens", "duration_ms")}

    plan = {}
    for key, row in sorted(report["chapters"].items()):
        edit = changes.get(key, {})
        if (edit.keys() - row["probes"].keys() or row["tasks"] < 1
                or any(not isinstance(reason, str) or not reason.strip() for reason in edit.values())):
            raise ValueError(f"{key}: invalid section or task")
        watch = [i for i, probe in row["probes"].items() if len(probe["identifiers"]) >= 2]
        checks = ["reader"] * row["tasks"] + ["source_review"]
        action = "pending" if row["pending"] else "evidence" if edit else "read" if watch else "retain"
        calls = (["reanalysis"] if action in ("pending", "evidence") else []) + checks
        plan[key] = dict(title=row["title"], action=action, sections=edit, inspect=watch,
                         manuscript=row["hashes"]["article.md"], calls=calls, estimate=estimate(calls),
                         previous=estimate(["reanalysis", *checks]), fresh=estimate(["draft", *checks]))
    return dict(source=report["source"], base=report["base"], chapters=plan,
                totals={variant: {field: sum(row[variant][field] for row in plan.values())
                                  for field in ("tokens", "duration_ms")}
                        for variant in ("estimate", "previous", "fresh")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("state", type=Path)
    parser.add_argument("--targets", type=Path)
    parser.add_argument("--costs", type=Path)
    args = parser.parse_args()
    if bool(args.targets) != bool(args.costs):
        parser.error("--targets and --costs are required together")
    report = inventory(args.root, json.loads(args.state.read_bytes()))
    if args.targets:
        report = work_plan(report, json.loads(args.targets.read_bytes()), json.loads(args.costs.read_bytes()))
    print(json.dumps(report, indent=2, ensure_ascii=False))
