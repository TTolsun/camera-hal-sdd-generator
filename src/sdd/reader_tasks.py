"""Chapter tasks, writing instructions and local review dependencies."""
from __future__ import annotations

import posixpath
import re

from .config import section_output
from .document_metadata import split_frontmatter
from .state_io import json_digest, save
from .editorial import READER_GOALS, READER_RULES as RULES

ROLES = {
    "vendor": "고객사가 기본 제공 범위와 설정·구현할 지점을 찾고 적용 조건과 확인 방법을 판단하게 합니다.",
    "developer": "신입이 대표 동작에서 책임을 나눈 효과와 결과가 갈리는 분기를 이해하고 첫 함수와 다음 객체를 찾게 합니다.",
    "team": "다른 팀이 입력과 출력, 맡은 일과 책임 경계를 알게 합니다.",
    "start": "처음 온 독자가 제품의 가치와 전체 구조를 이해하고 한 프레임을 따라 읽을 장을 고르게 합니다.",
}


def role(section):
    profile = section.get("reader_profile") or ""
    group = section.get("group")
    if profile == "team":
        return "team"
    if not profile and not group and re.search(r"vendor|고객사", str(section.get("reader", "")), re.I):
        return "vendor"
    if profile.startswith("vendor") or (not profile and group in ("For Vendor", "For Vendors")):
        return "vendor"
    if group in ("시작하기", "Introduction") or section.get("kind") == "index":
        return "start"
    return "developer"


def ownership(section, cfg):
    options = cfg.documentation.settings()
    if not options.get("enabled"):
        return []
    rel = section_output(section) if "id" in section else section.get("output")
    return [f["primary"] for f in options.get("features", []) if isinstance(f, dict)
            and f.get("primary") and (rel == f["primary"] or section.get("id") in f.get("sections", []))]


def guidance(section, cfg=None):
    return "\n" + ROLES[role(section)] + " " + RULES + (owner_guidance(section, cfg) if cfg else "")


def for_section(system, section, cfg):
    """Keep archived and custom templates exact unless they include the policy."""
    if RULES not in system:
        return system
    return system + "\n" + ROLES[role(section)] + owner_guidance(section, cfg)


def owner_guidance(section, cfg):
    rules = ""
    for task in (section.get("reader_scope") or {}).get("tasks", []):
        if task.get("criteria"):
            rules += f" ‘{task['goal']}’에서 반드시 답할 질문은 " + " ".join(
                READER_GOALS[key] for key in task["criteria"])
    if owners := ownership(section, cfg):
        if "id" in section and section_output(section) in owners:
            rules += " 이 장이 맡은 질문은 적용 조건부터 판단 근거까지 설명합니다."
        else:
            rules += " 관련 기능의 상세 설명은 대표 장에 두되 현재 질문에 답할 조건은 이 장에도 씁니다."
    return rules


def plan(section, cfg):
    scope = section.get("reader_scope") or {}
    tasks = scope.get("tasks", [])
    questions = ([task["goal"] for task in tasks]
                 or [r["question"] for r in section.get("design_requirements", []) if r.get("question")]
                 or [t["question"] for t in section.get("design_topics", []) if t.get("question")]
                 or section.get("answers") or [f"{section['title']}에서 독자가 판단할 내용과 그 근거는 무엇입니까?"])
    if isinstance(questions, str):
        questions = [questions]
    return dict(role=role(section), reader=section.get("reader", ""), questions=questions,
                criteria={key: [n for n, task in enumerate(tasks, 1) if key in task.get("criteria", [])]
                          for key in READER_GOALS if any(key in t.get("criteria", []) for t in tasks)},
                requirements=[r["question"] for r in section.get("design_requirements", []) if r.get("question")],
                owners=ownership(section, cfg),
                completion=[t["completion"] for t in tasks],
                optional=[o["location"] for o in scope.get("optional", [])],
                family=section.get("reader_family"), policy=guidance(section, cfg))


def body(path):
    _, text = split_frontmatter(path.read_text("utf8"))
    text = re.split(r'(?m)^\?\?\? note "근거와 검토 정보"', text)[0]
    text = re.sub(r"(?m)^다음 단계: \[.*$", "", text)
    return re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()


def inventory(cfg):
    """Build a local plan, never a verdict. Navigation alone is not a prerequisite."""
    from .document_health import page_path, retired_paths
    from .routes import page_name
    from .book_plan import repeated_passages

    retired = retired_paths(cfg)
    sections = {section_output(s): s for s in cfg.sections() if section_output(s) not in retired}
    if any(s.get("kind") == "per-scenario" for s in sections.values()):
        owned = {s.get("scenario") for s in sections.values()}
        for scenario in cfg.scenarios():
            if scenario["id"] not in owned:
                rel = f"scenarios/{scenario['id']}.md"
                sections.setdefault(rel, dict(id=scenario["id"], output=rel,
                                              title=scenario.get("title", scenario["id"])))
    plans = {rel: plan(s, cfg) for rel, s in sections.items()}
    texts = {}
    for rel, item in plans.items():
        path = page_path(cfg, rel)
        if path.is_file():
            texts[rel] = body(path)
        related = {page_name(link) for link in item["optional"]} | set(item["owners"])
        related.update(page_name(r["to"]) for r in sections[rel].get("routes") or [] if r.get("to"))
        for target in re.findall(r'\]\(([^()\s#]+\.md)(?:#[^)]*)?\)', texts.get(rel, "")):
            related.add(posixpath.normpath(posixpath.join(posixpath.dirname(rel), target)))
        if rel in item["owners"]:
            related.update(p for p, other in plans.items() if rel in other["owners"])
        if item["family"]:
            related.update(p for p, other in plans.items() if other["family"] == item["family"])
        item["related"] = sorted((related & plans.keys()) - {rel})
        item["body"] = json_digest(texts[rel]) if rel in texts else None

    repeats = repeated_passages({p: {"ko": text} for p, text in texts.items()})
    for match in repeats:
        for rel in match["pages"]:
            item = plans[rel]
            item["related"] = sorted(set(item["related"]).union(match["pages"]) - {rel})
    save(cfg.build_dir / "first-read-plan.json", dict(goals=READER_GOALS, chapters=plans, repeated_candidates=repeats,
                                                     semantic_review="not-run", human_review="not-run"))
    return plans, texts


def review_keys(plans):
    """Invalidate dependants, including cycles, without propagating through next-page links."""
    keys = {}
    for rel in plans:
        seen, todo = set(), [rel]
        while todo:
            other = todo.pop()
            if other not in seen:
                seen.add(other)
                todo.extend(plans[other]["related"])
        keys[rel] = json_digest([rel, {p: plans[p] for p in sorted(seen)}])
    return keys
