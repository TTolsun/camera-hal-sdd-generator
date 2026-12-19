"""Summarize archived CLI requests without reopening model sessions."""
from collections import Counter, defaultdict
import hashlib
import json

from .call_records import iter_records
from .cli_agent import token_usage


def summarize(records):
    by_tag = defaultdict(Counter)
    requests, systems = set(), set()
    for record in records:
        receipt, request = record.receipt, record.request
        if receipt.get("cli_call") is not True:
            continue
        tag = receipt["tag"]
        group = by_tag[tag]
        group["calls"] += 1
        system = request["system"]
        group["system_chars"] += len(system)
        group["user_chars"] += len(request["user"])
        digest = hashlib.sha256(system.encode()).digest()
        if digest in systems:
            group["repeated_system_chars"] += len(system)
        systems.add(digest)
        key = receipt["request_sha256"]
        if key in requests:
            group["repeated_requests"] += 1
        requests.add(key)
        provider = receipt.get("provider") or {}
        native = provider.get("provider") or {}
        event = dict(type=native.get("completion_event"), usage=native.get("usage"))
        usage = token_usage(provider.get("runner"), json.dumps(event))
        if usage is None:
            group["unmeasured"] += 1
        else:
            group["measured"] += 1
            group["input_tokens"] += usage["input"]
            group["output_tokens"] += usage["output"]
            if provider.get("runner") == "claude":
                counters = native["usage"]
                for field in ("cache_read_input_tokens", "cache_creation_input_tokens"):
                    group[field] += counters[field]
                details = counters.get("output_tokens_details")
                thinking = details.get("thinking_tokens") if isinstance(details, dict) else None
                if type(thinking) is int and 0 <= thinking <= usage["output"]:
                    group["thinking_tokens"] += thinking
    total = Counter()
    for counts in by_tag.values():
        total.update(counts)
    return dict(scope="저장된 CLI 응답 기준. 영수증 없는 실패는 제외. 중복은 경로순 집계",
                totals=total, by_tag=by_tag)


def run(args):
    report = summarize(iter_records(args.archive))
    if not report["totals"]["calls"]:
        raise ValueError("CLI 영수증이 없습니다.")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0
