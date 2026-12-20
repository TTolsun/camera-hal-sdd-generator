"""Measure prompt envelopes offline. No calls, verdicts or manuscript writes."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sdd.call_records import iter_records
from sdd.cli_agent import select_prompt
from sdd.design_study.replay_cost import audit
from sdd.design_study import compact, evaluation, revision_review
from sdd.editorial import repair_prompt, revision_prompt
from sdd.prompting import style_rules


class Captured(Exception):
    pass


def measure(article, data, style):
    """Hold the manuscript, source excerpts and reader answer size fixed across revisions."""
    answers = list(data["answers"].values())
    tasks = [a["task"] for a in answers]
    sources = data["sources"]
    counts = Counter()
    inputs = hashlib.sha256()
    reviews = hashlib.sha256()

    def capture(stage, system, payload, schema):
        user = json.dumps(payload, ensure_ascii=False)
        inputs.update(stage.encode() + b"\0" + user.encode() + b"\0")
        wire = select_prompt(system, user, schema)[0]
        if stage != "draft":
            reviews.update(stage.encode() + b"\0" + wire.encode() + b"\0")
        counts[stage] += len(wire)
        counts["system"] += len(system)

    def judge(system, payload, schema):
        if "task" in payload:
            capture("reader", system, payload, schema)
            return {k: v for k, v in answers[tasks.index(payload["task"])].items() if k != "task"}
        capture("technical", system, payload, schema)
        raise Captured

    def draft(system, payload, schema):
        capture("draft", system, payload, schema)
        raise Captured

    def design(system, payload, schema):
        capture("design", revision_prompt("design", system), payload, schema)
        raise Captured

    with patch.object(revision_review, "invoke", return_value=design):
        for run in (lambda: compact.first_draft(sources, tasks[0], draft, style, 12),
                    lambda: evaluation.evaluate(article, sources, tasks, judge),
                    lambda: revision_review.final_review(SimpleNamespace(final=None), None, article, tasks)):
            try:
                run()
            except Captured:
                continue
            raise ValueError("Expected to stop before any verdict")
    return dict(chars=dict(counts), payload_sha256=inputs.hexdigest(), review_sha256=reviews.hexdigest())


def report(rows, style):
    """Report actual historical totals separately from a fixed four-stage projection."""
    roots = [Path(row["root"]).resolve() for row in rows.values()]
    if any(a == b or a in b.parents or b in a.parents for n, a in enumerate(roots) for b in roots[:n]):
        raise ValueError("Duplicate chapter archive")
    archived = audit(roots)
    if archived["unpaired"]:
        raise ValueError("Incomplete archive")
    projected = {}
    extra = Counter()
    for (name, row), root in zip(rows.items(), roots, strict=True):
        article = Path(row["article"]).read_text("utf8")
        if hashlib.sha256(article.encode()).hexdigest() != row["sha"]:
            raise ValueError("Manuscript changed")
        reviews = []
        for record in iter_records(root):
            payload = json.loads(record.request["user"])
            role = record.receipt_path.parents[2].name
            if role == "generation" and isinstance(payload, dict) and "feedback" in payload:
                role = "write"
            hint = repair_prompt(role, "", payload)
            if hint:
                extra[role] += 1
                extra["chars"] += len(hint)
                extra["lines"] += hint.count("\n")
                extra["examples"] += int(" → " in hint)
            if isinstance(payload, dict) and {"article", "answers", "sources"} <= payload.keys():
                reviews.append(payload)
        if not reviews:
            raise ValueError("Missing technical review")
        # Pilot records can predate the published text. Never issue an approval.
        sample = next((r for r in reviews if r["article"] == article), reviews[0])
        projected[name] = dict(matched=sample["article"] == article, **measure(article, sample, style))
    totals = Counter()
    for row in projected.values():
        totals.update(row["chars"])
    totals["all_prompts"] = sum(totals[k] for k in ("reader", "technical", "design", "draft"))
    return dict(archived=archived, projection=projected, chars=totals, repair_hint_projection=dict(extra))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--style", type=Path, default=Path("style/README.md"))
    args = parser.parse_args()
    print(json.dumps(report(json.loads(args.manifest.read_bytes()),
                            style_rules(args.style.read_text("utf8"))), indent=2))
