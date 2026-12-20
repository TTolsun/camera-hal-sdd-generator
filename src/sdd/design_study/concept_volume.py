"""Revisit a verified design book in bounded rounds, then edit the entire volume."""
import argparse
from hashlib import sha256
from functools import partial
from pathlib import Path
from types import SimpleNamespace

from ..config import load
from ..site_build import digest
from . import problem_survey, replan
from .book_publication import articles, read
from .origin_volume import load_volume
from .origins import chapter_input
from .problems import _pin
from .replanned_book import markdown


def _options(args, **changes):
    return SimpleNamespace(**(vars(args) | changes))


def baseline(args, cfg, review):
    manifest = read(args.book / "book.json")
    base = _options(args, commit=manifest["source_commit"])
    ko = articles(base.book, base.commit, cfg.visuals.max_nodes)
    paths = set()
    for i, name in enumerate(list(ko)[1:], 1):
        paths.update(chapter_input(base, cfg, i, manifest["chapters"][str(i)], ko[name]))
    nav = replan._menu(base, ko)
    if (nav.get("primary") is not True or nav["source_commit"] != base.commit or
            [p["path"] for p in nav["pages"]] != [k[:-3]+".html" for k in ko]):
        raise ValueError("기준 목차와 원고를 확인하세요.")
    identity = replan.identity(base, cfg, review)
    refs = {}
    if base.origins:
        if read(base.origins / "edition.json") != identity["edition"]:
            raise ValueError("설계 결정 검토판이 다릅니다.")
        ko, refs = load_volume(base.origins, ko, base.commit, cfg.visuals.max_nodes, by_section=bool(base.replan))
    if base.replan:
        ko, refs = replan.publication(base, cfg, review, ko, refs)
        nav = read(base.replan / "navigation.json")
        identity["replan"] = digest(base.replan / "replan.json")
    options = dict(inputs=identity, target=args.commit, rounds=args.rounds, width=args.width)
    if args.evidence_lines != 8:
        options["evidence_lines"] = args.evidence_lines
    _pin(args, args.out / "baseline.json", options)
    return base.commit, ko, nav, refs, paths


def discover(args, cfg, ko, paths, previous, ask_at):
    if not args.verify:
        args.out.mkdir(parents=True, exist_ok=True)
    records = {}
    error = None
    for i in range(1, 4):
        def ask(system, payload, schema):
            records.update(payload["records"])
            if error:
                payload = dict(payload, correction=error)
            return ask_at(cfg.agent, args.out / f"survey-{i}")(system, payload, schema)
        try:
            result = problem_survey.survey(args, cfg, ko, paths, ask, previous)
            break
        except ValueError as exc:
            if i == 3 or not records:
                raise
            error = str(exc)[:400]
    selected = []
    for problem in result:
        if len(selected) < args.width and not any(p["anchor"] == problem["anchor"] for p in selected):
            selected.append(problem)
    _pin(args, args.out / "selection.json", dict(candidates=result, selected=selected))
    return selected, records


def run(args, cfg, review):
    ask_at = partial(replan.archived, verify=args.verify)
    old, ko, nav, refs, paths = baseline(args, cfg, review)
    from .edition_delta import check_delta
    delta = check_delta(args, cfg, old, ko, ask_at(review.agent, args.out / "delta"), references=refs)
    _pin(args, args.out / "delta.json", delta)
    previous, cases, ledger = [], [], []
    for i in range(1, args.rounds + 1):
        current = _options(args, out=args.out / f"round-{i}", round_index=i-1)
        selected, records = discover(current, cfg, ko, paths, previous, ask_at)
        if args.phase == "discover":
            return
        if not selected:
            break
        from .case_cycle import collect
        results = collect(current, cfg, review, ko, selected, records, ask_at)
        for item, case in results:
            ledger.append(item)
            previous.append(item["problem"])
            if case:
                cases.append(case)
                name = case["owner"]
                ko[name] = ko[name].rstrip() + "\n\n" + case["story"].strip() + "\n"
                links = refs.setdefault(name[:-3]+".html", [])
                links.extend(link for link in item["links"] if link not in links)
                paths.update(item["sources"])
    if args.phase != "write":
        return
    return finish(args, cfg, review, ko, nav, refs, ledger, cases, ask_at)


def edit_volume(args, cfg, review, ko, nav, cases, ask_at, *, legacy=False, archived_rules=False,
                legacy_opening=False):
    """Apply the same editorial and independent review cycle to both book formats."""
    from .concept_polish import polish
    from .concept_titles import arrange
    from .volume_judge import judge

    def editorial(agent, folder):
        ask = ask_at(agent, folder)

        if archived_rules:
            return ask

        def ask_strict(system, payload, schema):
            system = system.replace("문제와 질문은 본문 도입에 남기세요.", "문제는 본문 도입에 남기세요.")
            return ask(system + "\n질문은 내부 조사에만 사용합니다. 장·절과 한영 메뉴는 구체적인 명사구, "
                       "본문은 사례와 조건을 담은 평서문으로 쓰세요. 문제, 대안 비교, 선택과 검증을 이어 배치하세요. "
                       "짧은 항목에서 그림을 생략할 때는 "
                       "표 또는 인접 그림으로 충분한지 검토하고 복잡한 조건과 예외를 보존하세요.",
                       payload, schema)
        return ask_strict

    def validate(pages, menu):
        if archived_rules:
            return
        from .concept_titles import check_article, concept
        titles = set()
        for name, text in pages.items():
            if name != "index.md":
                check_article(text, titles=titles)
        for lang in ("ko", "en"):
            seen = set()
            for row in menu["pages"][1:]:
                concept(row[lang], seen, english=lang == "en")

    feedback = None
    for i in range(1, 7):
        folder = args.out / f"edit-{i}"
        try:
            pages, menu, plan = arrange(ko, nav, editorial(cfg.agent, folder / "planning"), feedback,
                                        legacy_opening=legacy_opening)
            validate(pages, menu)
        except ValueError as exc:
            feedback = dict(error=str(exc)[:500], instruction="필요한 수정만 하고 기존 문단을 최대한 유지하세요.")
            continue
        menu["source_commit"] = args.commit
        verdict = judge(ko, pages, menu, cases, editorial(review.agent, folder / "review"))
        repairs = []
        if not legacy and verdict["issues"] and feedback and feedback.get("issues"):
            # Replanning headings cannot remove duplicate passages or illustrations.
            issues = verdict["issues"]
            for turn in range(1, 4):
                try:
                    corrected, revision, changes = polish(
                        pages, plan, issues, editorial(cfg.agent, folder / f"polish-{turn}"), boundaries=True,
                        legacy_opening=legacy_opening)
                    validate(corrected, menu)
                    retained = {r["covered_by"] for repair in repairs for r in repair["changes"]["replacements"]}
                    if any(r["id"] in retained for r in changes["replacements"] + changes["boundaries"]):
                        raise ValueError("앞선 교정에서 상세 설명을 남기기로 한 절은 유지하세요.")
                except ValueError as exc:
                    issues = [*issues, str(exc)[:500]]
                    continue
                if corrected == pages:
                    break
                pages, plan = corrected, revision
                repairs.append(dict(turn=turn, changes=changes, issues=issues))
                notes = dict(repairs=repairs, headings={s["id"]: s["heading"] for c in plan["chapters"]
                                                         for s in c["sections"]})
                verdict = judge(ko, pages, menu, cases, editorial(review.agent, folder / f"check-{turn}"),
                                corrections=notes)
                if not verdict["issues"]:
                    break
                issues = verdict["issues"]
        if verdict["issues"]:
            feedback = dict(issues=verdict["issues"], previous=plan)
            continue
        return pages, menu, dict(plan=plan, repairs=repairs, verdict=verdict, passes=i)
    raise ValueError(f"전권 편집 검토 실패. {str(feedback)[:700]}")


def finish(args, cfg, review, ko, nav, refs, ledger, cases, ask_at):
    previous = read(args.out / "volume.json") if args.verify else {}
    legacy = args.verify and "repairs" not in previous
    archived_rules = args.verify and "concept_policy" not in previous
    policy = previous.get("concept_policy", 1) if args.verify else 2
    if policy not in (1, 2):
        raise ValueError("지원하지 않는 전권 편집 기준입니다.")
    pages, menu, record = edit_volume(args, cfg, review, ko, nav, cases, ask_at,
                                      legacy=legacy, archived_rules=archived_rules, legacy_opening=policy == 1)
    if not archived_rules:
        record["concept_policy"] = policy
    output = args.out / "book.md"
    data = markdown(pages, cfg.visuals.max_nodes, archive=output.read_bytes() if args.verify else None)
    if not args.verify and not output.exists():
        output.write_bytes(data)
    if output.read_bytes() != data:
        raise ValueError("전권 원고가 심사본과 다릅니다.")
    _pin(args, args.out / "navigation.json", menu)
    _pin(args, args.out / "pages.json", pages)
    manifest = dict(source_commit=args.commit, baseline=read(args.out / "baseline.json"),
                    delta=digest(args.out / "delta.json"), references=refs, ledger=ledger, **record,
                    sha256=sha256(data).hexdigest())
    if legacy:
        del manifest["repairs"]
    _pin(args, args.out / "volume.json", manifest)
    return pages, refs


def _evidence_lines(record):
    lines = record.get("evidence_lines", 8)
    if type(lines) is not int or lines not in (8, 16, 24):
        raise ValueError("절별 근거 줄 수는 8, 16, 24 중 하나여야 합니다.")
    return lines


def publication(args, cfg, review):
    record = read(args.concepts / "volume.json")
    rounds, width = (record["baseline"][key] for key in ("rounds", "width"))
    lines = _evidence_lines(record["baseline"])
    if (record["source_commit"] != args.commit or type(rounds) is not int or type(width) is not int
            or not 1 <= rounds <= 6 or not 1 <= width <= 4):
        raise ValueError("전권 재구성 커밋과 조사 한도를 확인하세요.")
    return run(_options(args, verify=True, phase="write", out=args.concepts,
                        rounds=rounds, width=width, evidence_lines=lines), cfg, review)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "review-config", "repo", "book", "navigation", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--origins", type=Path)
    parser.add_argument("--replan", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--rounds", type=int, choices=range(1, 7), default=2)
    parser.add_argument("--width", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--evidence-lines", type=int, choices=(8, 16, 24),
                        help="한 절에서 선택할 수 있는 근거 줄 수. 새 판 기본 24")
    parser.add_argument("--phase", choices=["discover", "cases", "write"], default="write")
    args = parser.parse_args()
    cfg, review = (load(p, require_explicit_cli=True) for p in (args.config, args.review_config))
    if args.config.resolve() == args.review_config.resolve() or any(c.agent.kind != "cli" for c in (cfg, review)):
        parser.error("집필과 검토용 CLI 설정을 따로 지정하세요.")
    if any(args.out.resolve().is_relative_to(p.resolve()) for p in (args.book, args.origins, args.replan) if p):
        parser.error("기존 원고 밖에 새 출력 경로를 지정하세요.")
    args.out.mkdir(parents=True, exist_ok=True)
    existing = args.out / "baseline.json"
    capacity = _evidence_lines(read(existing)) if existing.exists() else 24
    if args.evidence_lines is None:
        args.evidence_lines = capacity
    elif existing.exists() and args.evidence_lines != capacity:
        parser.error("기준판과 근거 줄 수가 다릅니다. 새 출력 경로를 지정하세요.")
    args.verify = (args.out / "volume.json").exists()
    run(args, cfg, review)


if __name__ == "__main__":
    main()
