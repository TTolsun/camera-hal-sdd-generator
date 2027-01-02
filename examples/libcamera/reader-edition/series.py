"""Run the frozen continuous trial with fresh CLI calls, without changing the public pin."""
import argparse
import json
from pathlib import Path

from replay import HERE, baseline, historical_edition, read

from sdd.config import load, validate_profiles
from sdd.state_io import save
from sdd.edition_series import measure, replay, routes
from sdd.llm import Agent
from sdd.source_git import file_at


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cfg = load(HERE.parent / "sdd.yaml", require_explicit_cli=True)
    review_file = HERE / "review.yaml"
    review = load(review_file, require_explicit_cli=True)
    validate_profiles(HERE.parent / "sdd.yaml", review_file, cfg, review)
    case = read("series-case.json")
    paths = json.loads(file_at(HERE, case["edition"], "reading-paths.json"))
    start = baseline(historical_edition(case["edition"]), case)
    args.output.mkdir(parents=True)
    save(args.output / "start.json", dict(routes=routes(start, paths), size=measure(start),
                                         source=case["base"], manuscript=case["inputs"]))

    def agent_for(commit):
        return Agent(cfg.agent, args.output / commit / "draft")

    def reviewer_for(commit):
        return Agent(review.agent, args.output / commit / "review")

    for report, after in replay(args.source, case["base"], case["head"], start, paths,
                                agent_for, windows=case["windows"], reviewer_for=reviewer_for):
        sha = report["head"]
        # Evaluate only after inference. Never feed a missed change into the
        # next decision or give the model the expected targets.
        matched = after is not None and sorted(report["paragraphs"]) == case["expected"].get(sha, [])
        report["scope_check"] = "matched" if matched else "unresolved"
        if matched and report["paragraphs"]:
            save(args.output / sha / "chapters.json", after)
        save(args.output / sha / "proposal.json", report)
        print(sha, report["status"], report["scope_check"], *report["paragraphs"], flush=True)
        if not matched:
            raise SystemExit(2)


if __name__ == "__main__":
    main()
