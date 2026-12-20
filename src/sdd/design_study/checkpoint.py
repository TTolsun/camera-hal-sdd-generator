"""Offline inventory for interrupted runs. Never issue a new review verdict."""
import argparse
import json
from pathlib import Path

from .reuse import digest, section_index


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
        rows[key] = dict(folder=folder.relative_to(root).as_posix(), hashes=hashes,
                         sections=len(draft["sections"]), evidence=section_index(draft, knowledge),
                         pending=bool(check and not revised))
    return dict(source=state["source"], base=state["base"], count=len(rows),
                sections=sum(r["sections"] for r in rows.values()),
                pending=[k for k, v in rows.items() if v["pending"]], chapters=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("state", type=Path)
    args = parser.parse_args()
    print(json.dumps(inventory(args.root, json.loads(args.state.read_bytes())), indent=2))
