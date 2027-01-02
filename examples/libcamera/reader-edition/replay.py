"""Exercise the active manuscript updater on real parent/commit pairs without publishing."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from sdd.config import load
from sdd.edition_update import paragraphs, propose, revised_chapters
from sdd.llm import Agent
from sdd.source_git import file_at, resolve_commit
from sdd.state_io import json_digest


HERE = Path(__file__).resolve().parent


def read(name):
    return json.loads((HERE / name).read_bytes())


def historical_edition(commit):
    """Read the original control group even after live chapters move or disappear."""
    def original(name):
        text = file_at(HERE, commit, name)
        if text is None:
            raise ValueError(f"Need generator history at {commit} for {name}")
        return json.loads(text)

    return {key: original(f"chapters/{key}.json") for key in original("book.json")["chapters"]}


def baseline(chapters, case):
    # Only the affected assertions describe the historical parent. Other prose
    # is a fixed control, not a claim about the contents of a past release.
    snapshot = deepcopy(chapters)
    rows = paragraphs(snapshot)
    for key, text in case["before"].items():
        rows[key][:] = text
    if json_digest(snapshot) != case["inputs"]:
        raise ValueError("Recheck the historical inputs against this edition")
    return snapshot


def compare(before, report, expected):
    if report["status"] == "review":
        return "review"
    after = revised_chapters(before, report)
    left, right = paragraphs(before), paragraphs(after)
    actual = {key for key, value in left.items() if right[key] != value}
    if actual != set(expected):
        return "mismatch"
    return "matched"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--case", action="append", help="Case key in history-cases.json")
    args = parser.parse_args()
    cfg = load(HERE.parent / "sdd.yaml", require_explicit_cli=True)
    manifest = read("history-cases.json")
    chapters = historical_edition(manifest["edition"])
    windows = read("update-windows.json")
    args.output.mkdir(parents=True)
    failed = False
    for key in args.case or manifest["cases"]:
        case = manifest["cases"][key]
        head, base = case["commit"], case["parent"]
        if resolve_commit(args.source, head + "^1") != base:
            raise ValueError(f"Unexpected parent of {head}")
        before = baseline(chapters, case)
        folder = args.output / head
        folder.mkdir()
        result = propose(args.source, base, head, before, Agent(cfg.agent, folder), windows=windows)
        # Expected targets and editorial findings are deliberately not model inputs.
        result["scope_check"] = compare(before, result, case["expected"])
        failed |= result["scope_check"] != "matched"
        (folder / "proposal.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)
                                              + "\n", encoding="utf8")
        print(key, result["scope_check"], result["status"], *result["paragraphs"], flush=True)
    if failed:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
