import json
from pathlib import Path

import pytest

from sdd.book_plan import cross_reference, repeated_passages, review_keys, validate_plan


def test_report_only_substantial_same_language_passages():
    text = "Same   content."
    pages = {"a": {"ko": text, "en": text}, "b": {"ko": "## Heading\n\nSame content."}}
    result = repeated_passages(pages, 8)
    assert len(result) == 1
    assert result[0]["language"] == "ko" and result[0]["pages"] == ["a", "b"]
    assert not repeated_passages(pages, 20)


def test_review_reused_sentence_without_merging_distinct_conditions():
    common = "기존 요청이 끝나면 버퍼를 돌려줍니다."
    text = f"정상 경로입니다. {common}\n\n```text\n\n{common}\n\n```\n\n{common} 취소 여부는 별도로 확인합니다."
    matches = repeated_passages({"one": {"ko": text}}, 12)
    assert len(matches) == 1
    assert matches[0]["locations"] == [dict(page="one", paragraph=i) for i in (1, 2)]
    assert not repeated_passages({"one": {"ko": common}}, 12)
    repeated = repeated_passages({"one": {"ko": f"{common} {common}"}}, 12)
    assert repeated[0]["locations"] == [dict(page="one", paragraph=1)] * 2


def example():
    inventory = {"entry": ["install"], "result": ["measure", "trace"]}
    plan = {
        "entry": dict(concept="Start", tasks={"install": "Setup"}, depends=[],
                      owner="install", counter="Missing device"),
        "result": dict(concept="Return", tasks={"measure": "Acceptance", "trace": "Debug"},
                       owner="trace", depends=["entry"], counter="No callback"),
    }
    pages = {p: dict(ko="장치 " + p, en="Device " + p) for v in inventory.values() for p in v}
    return plan, inventory, list(inventory), pages, {"entry": "rev1", "result": "rev2"}


def test_review_follows_prerequisites_and_both_languages():
    args = example()
    original = review_keys(*args)
    args[-1]["entry"] = "rev3"
    changed = review_keys(*args)
    assert all(changed[t] != original[t] for t in original)
    args[3]["measure"]["en"] += " revised"
    latest = review_keys(*args)
    assert changed["entry"] == latest["entry"]
    assert changed["result"] != latest["result"]


@pytest.mark.parametrize("corrupt", [
    lambda p, i, s, a, e: p.pop("result"),
    lambda p, i, s, a, e: p["result"].update(owner="install"),
    lambda p, i, s, a, e: p["entry"].update(depends=["result"]),
    lambda p, i, s, a, e: p["result"].update(concept="S T A R T"),
    lambda p, i, s, a, e: p["result"]["tasks"].update(trace="Acceptance"),
    lambda p, i, s, a, e: a.pop("trace"),
    lambda p, i, s, a, e: a["trace"].pop("en"),
    lambda p, i, s, a, e: a["trace"].update(ko=a["measure"]["ko"]),
    lambda p, i, s, a, e: e.pop("entry"),
])
def test_reject_changed_scope_or_ownership(corrupt):
    args = example()
    corrupt(*args)
    with pytest.raises(ValueError):
        review_keys(*args)


def test_public_example_and_reading_destination():
    root = Path(__file__).resolve().parents[1] / "examples/libcamera/system-map"
    chapters = json.loads((root / "chapters.json").read_bytes())
    inventory = {k: list(v.values()) if isinstance(v, dict) else v for k, v in chapters.items()}
    validate_plan(json.loads((root / "book-plan.json").read_bytes()), inventory)
    titles = {"trace": {"startup": {"ko": "시작", "en": "Start"}}}
    labels = {"ko": "등록 오류", "en": "Registration failure"}
    assert cross_reference("trace", "startup", labels, titles)[0] == "[등록 오류](trace.md#startup)"
    with pytest.raises(ValueError):
        cross_reference("trace", "missing", labels, titles)
