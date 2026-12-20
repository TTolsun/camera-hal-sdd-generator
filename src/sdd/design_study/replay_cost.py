"""Measure archived Claude usage and replay stdin assembly without running an agent."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from .review_checkpoint import decoded_response
from ..call_records import load_record
from ..cli_agent import build_prompt, evidence_prompt, select_prompt


TOKEN_FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def stage(data):
    if "answers" in data and "sources" in data:
        return "source_review"
    if "article" in data and "task" in data:
        return "reader"
    if "feedback" in data and "previous" in data:
        return "repair"
    if "sources" in data:
        return "reanalysis" if "previous" in data else "draft"
    return "other"


def audit(roots):
    counts = Counter()
    outputs, receipts, matched = set(), set(), set()
    groups, outcomes, prompts = {}, Counter(), set()
    for root in roots:
        for path in root.rglob("*.stdout.txt"):
            if path.resolve() in outputs:
                continue
            outputs.add(path.resolve())
            raw = json.loads(path.read_bytes())
            for key in TOKEN_FIELDS:
                counts[key] += raw["usage"][key]
                counts["tokens"] += raw["usage"][key]
            counts["calls"] += 1
            counts["duration_sum_ms"] += raw["duration_ms"]
            counts["list_usd"] += raw["total_cost_usd"]
        for path in root.rglob("*.receipt.json"):
            if path.resolve() in receipts:
                continue
            receipts.add(path.resolve())
            record = load_record(path)
            meta = record.receipt["provider"]
            stdout = (path.parents[2] / meta["stdout_path"]).resolve()
            if stdout in matched or stdout not in outputs or hashlib.sha256(stdout.read_bytes()).hexdigest() != meta["stdout_sha256"]:
                raise ValueError("Unmatched output")
            matched.add(stdout)
            req = record.request
            args = req["system"], req["user"], req["response_schema"]
            old = build_prompt(*args)
            packet = evidence_prompt(*args)
            v1 = packet if packet and len(packet) <= len(old) else old
            original = {None: old, "evidence-v1": packet,
                        "evidence-v2": evidence_prompt(*args, compact=True)}[meta.get("prompt_format")]
            if not original or hashlib.sha256(original.encode()).hexdigest() != meta["prompt_sha256"]:
                raise ValueError("Prompt mismatch")
            new, version = select_prompt(*args)
            try:
                data = json.loads(req["user"])
            except ValueError:
                data = {}
            if not isinstance(data, dict):
                data = {}
            group = groups.setdefault(stage(data), Counter())
            usage = json.loads(stdout.read_bytes())
            group["calls"] += 1
            group["duration_ms"] += usage["duration_ms"]
            group["tokens"] += sum(usage["usage"][key] for key in TOKEN_FIELDS)
            signature = (meta["prompt_sha256"], record.receipt["model"])
            group["repeated_inputs"] += int(signature in prompts)
            prompts.add(signature)
            if stage(data) == "source_review" and isinstance(data["answers"], dict):
                verdict = decoded_response(record)
                if isinstance(verdict, dict):
                    outcomes.update(v.get("outcome", "other") for v in verdict.values() if isinstance(v, dict))
            if stage(data) == "repair" and isinstance(data["previous"], dict) and "sections" in data["previous"]:
                changes = decoded_response(record).get("changes", [])
                group["returned_sections"] += len(changes)
                group["original_sections"] += len(data["previous"]["sections"])
            counts["replayed"] += 1
            counts[version or "plain"] += 1
            for label, text in (("archive", original), ("phase0", v1), ("phase6", new)):
                counts[label + "_bytes"] += len(text.encode())
                counts[label + "_chars"] += len(text)
    if not receipts:
        raise ValueError("No receipts")
    counts['unpaired'] = len(outputs - matched)
    return dict(counts, stages=groups, outcomes=outcomes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path)
    print(json.dumps(audit(parser.parse_args().roots), indent=2))
