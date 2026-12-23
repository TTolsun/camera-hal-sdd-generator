"""Review a complete generated guide, including what readers see outside the graph."""
from pathlib import Path

from .auto_views import load_result
from .behavior_review import definitions
from .config import load
from .design_study.analysis import corpus
from .design_study.revision_review import final_review, review
from .state_io import json_digest, read_json, save, text_digest
from .trial_workspace import reject_symlinks


class ChapterRejection(ValueError):
    """All required chapter checks must pass before publication."""


def run(args):
    if not args.config or args.out.exists():
        raise ValueError("Use an explicit config and a new output directory")
    limit = load(Path(args.config).resolve(), require_explicit_cli=True).visuals.max_nodes
    directory = reject_symlinks(args.views, recursive=True)
    manifest = read_json(directory/"input.json")
    commit, ranges = manifest["source_commit"], manifest["ranges"]
    sources = corpus(args.repo, commit, list(ranges), "source", windows=ranges)
    if manifest["evidence_sha"] != {key: text_digest(v) for key, v in sources.items()}:
        raise ValueError("Source fingerprint mismatch")
    if "behavior_model" not in manifest:
        raise ValueError("Expected a projected behavior model")
    article = (directory/"article.md").read_text("utf8")
    views = load_result(directory, article, commit, limit)
    prior = ""
    if args.prior:
        previous = reject_symlinks(args.prior, recursive=True)
        prior = (previous/"article.md").read_text("utf8")
        load_result(previous, prior, commit, limit)
        if args.out.resolve().is_relative_to(previous.resolve()):
            raise ValueError("Use an independent review directory")
    if args.out.resolve().is_relative_to(directory.resolve()):
        raise ValueError("Use an independent review directory")
    tasks = read_json(args.tasks)
    if not isinstance(tasks, list) or len(tasks) < 2:
        raise ValueError("Expected vendor and onboarding tasks")
    behavior = definitions(read_json(directory/"review-criteria.json"))
    args.out.mkdir(parents=True)
    save(args.out/"input.json", dict(manifest=manifest, prior=text_digest(prior), tasks=tasks,
                                     behavior=behavior, views_sha=json_digest(views)))
    projected = None
    if "edition" in manifest["behavior_model"]:
        from .behavior_edition import pages
        projected = pages(article, manifest["behavior_model"])
        atlas = read_json(args.plan).get("atlas") if getattr(args,"plan",None) else None
        if atlas is not None:
            from .uml_atlas import project
            page, extra, evidence = project(args,atlas,commit,limit)
            if any(k in sources and sources[k]!=v for k,v in evidence.items()):
                raise ValueError("Inconsistent architecture sources")
            sources.update(evidence)
            views = [*views,*extra]
            projected.append((projected[-1][0],"architecture.md",page))
        article = "\n\n".join(group + "\n\n" + body for group, _, body in projected)
        save(args.out/"edition.json", dict(article=article))
    result = review(article, sources, tasks, args, args.out, prior_article=prior, behavior=behavior, views=views)
    replay = getattr(args, "verify_chapter", None)
    if replay:
        from .design_study.revision_review import invoke
        verdict = final_review(args, args.out, article, tasks, views=views,
                               replay=invoke(args.final, replay, "design", verify_only=True))
        save(args.out/"design.json", verdict)
        passed = result["passed"] and verdict["passed"]
    else:
        passed = result["passed"] and final_review(args, args.out, article, tasks, views=views)["passed"]
    from . import review_impact
    if review_impact.enabled(views) and "edition" in manifest["behavior_model"]:
        design = read_json(args.out/"design.json") if result["passed"] else None
        approved = review_impact.report(args.out, directory, manifest["behavior_model"], result, design)
        if approved != passed:
            raise ValueError("Inconsistent severity decision")
    save(args.out/"status.json", dict(passed=passed, article_sha=text_digest(article),
                                      views_sha=json_digest(views)))
    if not passed:
        raise ChapterRejection("Chapter review rejected; inspect evaluation.json and design.json")
    if projected:
        from .behavior_edition import write_pages
        if atlas is not None:
            from .uml_atlas import embed
            group, slug, body = projected[-1]
            projected[-1] = group, slug, embed(body,args.out/"atlas",extra)
        write_pages(args.out, projected)
    return 0
