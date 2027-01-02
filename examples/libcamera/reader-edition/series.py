"""Run the frozen continuous trial with fresh CLI calls, without changing the public pin."""
import argparse
import json
from pathlib import Path

from replay import HERE, baseline, historical_edition, read

from sdd.config import load
from sdd.edition_series import measure, replay, routes
from sdd.llm import Agent
from sdd.source_git import file_at


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cfg = load(HERE.parent / "sdd.yaml", require_explicit_cli=True)
    case = read("series-case.json")
    paths = json.loads(file_at(HERE, case["edition"], "reading-paths.json"))
    start = baseline(historical_edition(case["edition"]), case)
    args.output.mkdir(parents=True)
    save(args.output / "start.json", dict(routes=routes(start, paths), size=measure(start),
                                         source=case["base"], manuscript=case["inputs"]))

    def agent_for(commit):
        return Agent(cfg.agent, args.output / commit)

    changes = {}
    for report, after in replay(args.source, case["base"], case["head"], start, paths,
                                agent_for, windows=case["windows"]):
        sha = report["head"]
        save(args.output / sha / "proposal.json", report)
        print(sha, report["status"], *report["paragraphs"], flush=True)
        if after is None:
            raise SystemExit(2)
        if report["paragraphs"]:
            changes[sha] = sorted(report["paragraphs"])
            save(args.output / sha / "chapters.json", after)
    # The expected scope is never included in the CLI inputs.
    if changes != case["expected"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
