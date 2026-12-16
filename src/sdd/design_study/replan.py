"""Replan a reviewed book around an independently discovered design problem."""
import argparse
from functools import partial
import json
from pathlib import Path
from types import SimpleNamespace

import yaml

from ..cli_schema import validate_original
from ..config import load
from ..site_build import digest
from .__main__ import caller, save
from .book_publication import articles, read
from .origin_volume import edition_identity, load_volume
from .origins import chapter_input, pin_data
from .problems import _pin, discover, investigate


def archived(agent, root, *, verify=False):
    """Reuse complete validated responses only with an identical prompt and pinned edition."""
    def invoke(system, payload, schema):
        request = dict(system=system, payload=payload, schema=schema)
        i = 1
        while (folder := root / f"call-{i}").exists():
            if (folder / "accepted.json").exists() and read(folder / "input.json") == request:
                answer = read(folder / "accepted.json")
                transcript = (folder / "cli/001_study.md").read_text(encoding="utf-8")
                instructions, user = transcript.split("\n<!-- user -->\n", 1)
                if (instructions.strip() != "<!-- system -->\n" + system.strip()
                        or json.loads(user) != payload or read(folder / "cli/001_study.response.md") != answer
                        or read(folder / "cli/001_study.schema.json") != schema):
                    raise ValueError("실제 CLI 기록과 저장한 결과가 다릅니다.")
                validate_original(json.dumps(answer), schema)
                return answer
            i += 1
        if verify:
            raise FileNotFoundError(f"현재 입력과 일치하는 CLI 검토 기록이 없습니다. {root}")
        folder.mkdir(parents=True)
        save(folder / "input.json", request)
        result = caller(agent, folder / "cli")(system, payload, schema)
        validate_original(json.dumps(result), schema)
        save(folder / "accepted.json", result)
        return result

    def ask(system, payload, schema):
        try:
            return invoke(system, payload, schema)
        except ValueError as exc:
            # A failed call has no replayable response. Only retry editorial errors.
            raise RuntimeError(f"CLI 응답 또는 기록 검증 실패. {root}: {exc}") from exc
    return ask


def identity(args, cfg, review):
    return dict(edition=edition_identity(args.commit, digest(args.book / "book.md"), cfg, review),
                navigation=digest(args.navigation) if args.navigation else None,
                origins=digest(args.origins / "origins.json")
                if args.origins else None)


def _menu(args, ko):
    if args.navigation:
        return yaml.safe_load(args.navigation.read_bytes())
    pages = [dict(path=name[:-3]+".html", group="book", ko=body.splitlines()[0][2:],
                  en=f"Chapter {i}" if i else "Overview") for i, (name, body) in enumerate(ko.items())]
    return dict(primary=True, pages=pages, source_commit=args.commit)


def run(args, cfg, review, ko, refs, paths, *, verify=False):
    from .replanned_book import edit
    args.verify = verify
    ask_at = partial(archived, verify=verify)
    nav = _menu(args, ko)
    problems = discover(args, cfg, ko, paths, ask_at(cfg.agent, args.out / "discovery"))
    _pin(args, args.out / "problems.json", problems)
    if not problems or args.phase == "discover":
        if verify:
            raise ValueError("검토한 설계 문제가 없습니다.")
        print(f"발견한 설계 문제 {len(problems)}건")
        return
    problem = problems[0]
    records = investigate(args, cfg, problem, ko[problem["anchor"]], lambda p: ask_at(cfg.agent, p))
    if args.phase == "write":
        return edit(args.out, cfg, review, ko, nav, refs, problem, records, ask_at, verify=verify)


def publication(args, cfg, review, ko, refs):
    """Replay the same selection, checks and edit using the pinned tree. Never call a model."""
    if identity(args, cfg, review) != read(args.replan / "base.json"):
        raise ValueError("재기획한 책의 원고·목차·검토 설정이 다릅니다.")
    paths = set()
    for item in read(args.book / "book.json")["chapters"].values():
        paths.update(read(args.book / item["origin"] / "evidence.json")["ranges"])
    params = SimpleNamespace(**dict(vars(args), out=args.replan, phase="write"))
    return run(params, cfg, review, ko, refs or {}, paths, verify=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "review-config", "book", "repo", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--navigation", type=Path)
    parser.add_argument("--origins", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--phase", choices=["discover", "research", "write"], default="write")
    args = parser.parse_args()
    cfg, review = (load(p, require_explicit_cli=True) for p in (args.config, args.review_config))
    if args.config.resolve() == args.review_config.resolve() or any(c.agent.kind != "cli" for c in (cfg, review)):
        parser.error("집필과 검토용 CLI 설정을 따로 지정하세요.")
    if any(args.out.resolve().is_relative_to(root.resolve()) for root in (args.book, args.origins) if root):
        parser.error("기존 원고 밖에 별도 경로를 사용하세요.")
    ko = articles(args.book, args.commit, cfg.visuals.max_nodes)
    base = identity(args, cfg, review)
    nav = _menu(args, ko)
    if (nav.get("primary") is not True or nav["source_commit"] != args.commit
            or [row["path"] for row in nav["pages"]] != [p[:-3]+".html" for p in ko]):
        parser.error("기존 기본 독자판의 목차와 커밋을 확인하세요.")
    args.out.mkdir(parents=True, exist_ok=True)
    pin_data(args.out / "base.json", base)
    manifest = read(args.book / "book.json")
    paths = set()
    for i, name in enumerate(list(ko)[1:], 1):
        paths.update(chapter_input(args, cfg, i, manifest["chapters"][str(i)], ko[name]))
    refs = {}
    if args.origins:
        if read(args.origins / "edition.json") != base["edition"]:
            parser.error("설계 배경 검토판과 현재 설정이 다릅니다.")
        ko, refs = load_volume(args.origins, ko, args.commit, cfg.visuals.max_nodes, by_section=True)
    run(args, cfg, review, ko, refs, paths, verify=(args.out / "replan.json").exists()
        and args.phase == "write")


if __name__ == "__main__":
    main()
