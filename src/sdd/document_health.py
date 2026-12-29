"""Deterministic document lifecycle checks. Passing is never semantic approval.

The baseline is the last successful generation/build, not the last audit attempt.
Feature ownership and retirements are explicit, source-controlled configuration.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import PurePosixPath

from .state_io import save
from .config import section_output, DOCUMENTATION_DEFAULTS as DEFAULTS
from .document_metadata import split_frontmatter as _split
from .facts.model import KnowledgeModel




def settings(cfg):
    options = cfg.documentation.settings()
    for rel in options.get('pages', {}):
        page_path(cfg, rel)
    return options




def page_path(cfg, rel):
    if not isinstance(rel, str) or not rel:
        raise ValueError("Document path must be a nonempty string")
    p = PurePosixPath(rel)
    target = (cfg.sdd_dir / rel).resolve()
    if (p.is_absolute() or ".." in p.parts or "\\" in rel or ":" in rel
            or p.suffix != ".md" or str(p) != rel
            or not target.is_relative_to(cfg.sdd_dir.resolve())):
        raise ValueError(f"Unsafe document path: {rel}")
    return target


def _hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def paragraphs(text):
    """Measure prose, excluding generated tables, code, excerpts and metadata.

    Keep inline identifiers: two paragraphs about different symbols aren't duplicates.
    """
    _, body = _split(text)
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    # SourceDetails adds one inspector per scoped excerpt. Its location/hash
    # boilerplate is evidence metadata, not an expanding reader explanation.
    # Match only generated lines, retaining any real prose inside a note.
    body = re.sub(r'(?m)^\?\?\? note "소스 근거: [^"\n]+"\s*$', '', body)
    body = re.sub(r'(?m)^    `[^`\n]+:\d+`에서 시작하는 발췌입니다\. '
                  r'종료 줄은 \d+이며, 아래 원문을 설명과 대조할 수 있습니다\.\s*$', '', body)
    body = re.sub(r'(?m)^    SHA-256: `[0-9a-f]{64}`\s*$', '', body)
    body = re.sub(r"(?ms)^\s*(`{3,}|~{3,})[^\n]*\n.*?^\s*\1\s*$", "", body)
    body = re.split(r'(?m)^(?:\?\?\? note "근거와 검토 정보"|## (?:근거와 검토 정보|다음 단계)\s*$)', body)[0]
    # Reused source navigation is not prose. Match only the generated link list,
    # so a sentence merely beginning with this label still receives normal checks.
    evidence_link = r"\[[^\]\n]+:\d+\]\(#source-[0-9a-f]{16}\)"
    evidence_nav = re.compile(r"근거 원문: " + evidence_link + r"(?: · " + evidence_link + r")*")
    lines = ["" if (re.match(r"\s*(?:#{1,6}\s|\||>|<|\[.*\]:|다음 단계:)", line)
                    or evidence_nav.fullmatch(line.strip())) else line
             for line in body.splitlines()]
    return [re.sub(r"\s+", " ", block).strip() for block in
            re.split(r"\n\s*\n", "\n".join(lines)) if block.strip()]


def inventory(cfg):
    pages = {}
    for path in sorted(cfg.sdd_dir.rglob("*.md")):
        rel = path.relative_to(cfg.sdd_dir).as_posix()
        page_path(cfg, rel)
        text = path.read_text(encoding="utf-8")
        meta, _ = _split(text)
        blocks = paragraphs(text)
        pages[rel] = {"sha256": _hash(text), "chars": sum(map(len, blocks)),
                      "markdown_chars": len(text), "source_commit": str(meta.get("source_commit", "")),
                      "blocks": blocks, "method": meta.get("generation_method", "")}
    return pages


def _save(path, data):
    save(path, data, sort_keys=True)


def baseline(cfg):
    path = cfg.build_dir / "document-baseline.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != 1 or not isinstance(data.get("pages"), dict):
        raise ValueError("Unsupported document baseline")
    return data


def prepare(cfg):
    """Persist the pre-generation baseline once, so a failed retry cannot ratchet it."""
    if not settings(cfg).get("enabled"):
        return
    outputs = [section_output(s) for s in cfg.sections()]
    if len(outputs) != len(set(outputs)):
        raise ValueError("Multiple sections would overwrite the same document")
    for rel in outputs:
        page_path(cfg, rel)
    if baseline(cfg) is None:
        pages = inventory(cfg)
        _save(cfg.build_dir / "document-baseline.json", {"schema": 1, "pages": pages})


def retired_paths(cfg):
    if not settings(cfg).get("enabled"):
        return set()
    return {entry["path"] for entry in settings(cfg).get("retired_pages", [])}


def audit(cfg, model=None):
    options = settings(cfg)
    model = model or KnowledgeModel.load(cfg.facts_path)
    current = inventory(cfg)
    previous = (baseline(cfg) or {}).get("pages", {})
    sections = cfg.sections()
    expected = {}
    findings = []

    def finding(rule, pages, action, detail):
        findings.append({"rule": rule, "pages": sorted(set(pages)), "action": action, "detail": detail})

    for section in sections:
        rel = section_output(section)
        page_path(cfg, rel)
        if rel in expected:
            finding("duplicate-output", [rel], "merge", "Two sections own the same output path.")
        expected[rel] = section
    section_ids = [s["id"] for s in sections]
    if len(section_ids) != len(set(section_ids)):
        raise ValueError("Section ids must be unique for document ownership")
    if any(s.get("kind") == "per-scenario" for s in sections):
        for scenario in cfg.scenarios():
            rel = f"scenarios/{scenario['id']}.md"
            page_path(cfg, rel)
            if any(s.get('scenario') == scenario['id'] for s in sections):
                if scenario['id'] not in model.scenarios:
                    finding('missing-scenario', [rel], 'refresh', 'Configured scenario was not extracted.')
                continue
            if rel in expected:
                finding("duplicate-output", [rel], "merge", "Scenario and section output paths collide.")
            expected[rel] = {"kind": "scenario"}
            if scenario["id"] not in model.scenarios:
                finding("missing-scenario", [rel], "refresh", "Configured scenario was not extracted.")

    retired = set()
    for entry in options.get("retired_pages", []):
        if not isinstance(entry, dict) or set(entry) != {"path", "sha256", "reason", "replacements"}:
            raise ValueError("retired_pages requires path, sha256, reason, replacements")
        rel = entry["path"]
        page_path(cfg, rel)
        if rel in retired or rel in expected:
            raise ValueError(f"Retirement conflicts with active or repeated page: {rel}")
        if (not isinstance(entry["reason"], str) or not entry["reason"].strip()
                or not isinstance(entry["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
                or not isinstance(entry["replacements"], list)):
            raise ValueError(f"Invalid retirement: {rel}")
        for replacement in entry["replacements"]:
            page_path(cfg, replacement)
            if replacement not in expected or replacement not in current:
                finding("missing-replacement", [rel, replacement], "refresh", "Retirement replacement is not an active page.")
        old = current.get(rel) or previous.get(rel)
        if old and old["sha256"] != entry["sha256"]:
            finding("changed-retirement", [rel], "review", "Retired content changed; reconcile its unique information first.")
        retired.add(rel)

    for rel, section in expected.items():
        if rel not in current and section.get("kind") != "manual":
            finding("missing-page", [rel], "add", "Generate the configured page before publishing.")
    for rel in sorted((set(current) | set(previous)) - set(expected) - retired):
        finding("unowned-page", [rel], "retire-or-map", "Map the page to a section or declare a fingerprint-bound retirement.")

    blocks = defaultdict(list)
    active = {rel: page for rel, page in current.items() if rel not in retired}
    for rel, page in active.items():
        limits = {**options["limits"], **options.get("pages", {}).get(rel, {})}
        if limits["max_chars"] is not None and page["chars"] > limits["max_chars"]:
            finding("page-too-long", [rel], "split", f"Prose has {page['chars']} characters; limit is {limits['max_chars']}.")
        if limits["max_markdown_chars"] is not None and page["markdown_chars"] > limits["max_markdown_chars"]:
            finding("page-artifact-too-long", [rel], "split", "Markdown including tables and code exceeds its configured limit.")
        before = previous.get(rel, {}).get("chars", 0)
        if (limits["max_growth_ratio"] is not None and before
                and page["chars"] - before >= limits["min_growth_chars"]
                and page["chars"] / before > limits["max_growth_ratio"]):
            finding("page-growth", [rel], "review-or-split", f"Prose grew from {before} to {page['chars']} characters.")
        if (rel in expected and expected[rel].get("kind") != "manual"
                and page["source_commit"] != model.meta.get("source_commit")):
            finding("stale-page", [rel], "refresh", "Page and facts source commits differ.")
        for block in page["blocks"]:
            if len(block) >= limits["duplicate_min_chars"]:
                blocks[block].append(rel)
    exceptions = {}
    for rule in options.get("required_repetitions", []):
        if (not isinstance(rule, dict) or set(rule) != {"sha256", "pages", "reason"}
                or not isinstance(rule["sha256"], str) or not re.fullmatch("[0-9a-f]{64}", rule["sha256"])
                or not isinstance(rule["reason"], str) or not rule["reason"].strip()
                or not isinstance(rule["pages"], list) or len(rule["pages"]) < 2):
            raise ValueError("Specify the paragraph digest, exact pages and reason for required repetition")
        for rel in rule["pages"]:
            page_path(cfg, rel)
        key = (rule["sha256"], tuple(sorted(rule["pages"])))
        if len(set(rule["pages"])) != len(rule["pages"]) or key in exceptions:
            raise ValueError("Duplicate required repetition or page")
        exceptions[key] = rule
    kept = []
    for block, locations in sorted(blocks.items()):
        if len(locations) > 1:
            digest = _hash(block)
            rule = exceptions.get((digest, tuple(sorted(locations))))
            if rule:
                kept.append(rule)
                continue
            finding("duplicate-prose", locations, "review-context",
                    f"Repeated paragraph ({len(locations)} occurrences): {block[:120]}")
            findings[-1]["sha256"] = digest

    ids = set()
    by_id = {s["id"]: s for s in sections}
    features = []
    for feature in options.get("features", []):
        if (not isinstance(feature, dict) or set(feature) - {"id", "primary", "sections", "scenarios", "symbols", "reader_profile"}
                or not isinstance(feature.get("id"), str) or not feature["id"].strip()
                or feature["id"] in ids):
            raise ValueError("Feature must have a unique id and supported contract fields")
        ids.add(feature["id"])
        primary = feature.get("primary")
        page_path(cfg, primary)
        if primary not in expected or primary not in active:
            finding("feature-primary", [primary], "add-or-map", f"Feature {feature['id']} needs one active primary document.")
        for field in ("sections", "scenarios", "symbols"):
            values = feature.get(field, [])
            if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
                raise ValueError(f"Feature {field} must be a string list")
            for value in values:
                if field == "sections":
                    present = value in by_id and section_output(by_id[value]) in active
                elif field == "scenarios":
                    present = (value in model.scenarios and f"scenarios/{value}.md" in expected
                               and f"scenarios/{value}.md" in active)
                else:
                    present = value in model.classes or value in model.functions
                if not present:
                    finding("feature-contract", [primary], "refresh-or-retire",
                            f"Feature {feature['id']} is missing {field}: {value}")
        features.append({"id": feature["id"], "primary": primary,
                         **({'reader_profile': feature['reader_profile']} if 'reader_profile' in feature else {})})

    from .reader_profiles import family_errors
    for error in family_errors(sections, options.get('features', []), enabled=options.get('enabled', False)):
        finding('reader-family', [section_output(s) for s in sections if s.get('reader_family')],
                'restore-required-contracts', error)

    report = {"schema": 1, "source_commit": model.meta.get("source_commit"),
              "status": "needs-review" if findings else "ok", "human_review": "not-performed",
              "pages": {rel: {k: v for k, v in page.items() if k not in {"blocks", "method"}}
                        for rel, page in active.items()},
              "features": features, "retired_pages": sorted(retired), "findings": findings,
              "required_repetitions": kept,
              "limitations": ["Exact prose repetition only; no semantic equivalence or contradiction detection.",
                              "Feature contracts are configured, not inferred from arbitrary code changes.",
                              "Split/merge/retirement decisions require preserving unique source-backed content."]}
    _save(cfg.build_dir / "document-health.json", report)
    lines = ["# 문서 수명주기 검사", "", f"상태: {report['status']} · 활성 원고 {len(active)}개", "",
             "자동 검사는 사람의 의미 승인이나 실기기 검증이 아닙니다.", ""]
    for item in findings:
        lines.append(f"- {item['rule']}: {', '.join(item['pages'])} → {item['action']}. {item['detail']}")
    for item in kept:
        lines.append(f"- 필수 반복 {', '.join(item['pages'])} — {item['reason']}")
    if not findings:
        lines.append("설정한 분량·중복·범위 검사에서 문제를 발견하지 못했습니다.")
    (cfg.build_dir / "document-health.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def enforce(cfg, model=None, *, draft_pages=None):
    if not settings(cfg).get("enabled"):
        return None
    report = audit(cfg, model)
    blockers = report["findings"]
    if draft_pages:
        protected = draft_pages | set((baseline(cfg) or {}).get("pages", {}))
        blockers = [f for f in blockers if f["rule"] not in {"missing-page", "missing-scenario"}
                    or protected.intersection(f["pages"])]
    if blockers:
        raise RuntimeError(f"Document lifecycle checks failed ({len(blockers)}); "
                           f"see {cfg.build_dir / 'document-health.md'}")
    return report


def checkpoint(cfg, report):
    if report is not None:
        _save(cfg.build_dir / "document-baseline.json", {"schema": 1, "pages": report["pages"]})
