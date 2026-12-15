"""Write all chapters, then repair and recheck the manuscript as a whole."""
from concurrent.futures import ThreadPoolExecutor
from copy import copy
import hashlib

from .book_input import load_plan
from .book_review import audit
from .book_view import render


def compose(args, cfg, review, caller, save, prepare, study):
    outline, model, specs, principles = load_plan(args.book, args.commit, cfg)
    chapters = outline["chapters"]
    numbers = list(range(1, len(chapters) + 1))
    shared = dict(title=outline["title"], premise=outline["premise"], purpose=model["purpose"],
                  contents=[dict(number=i, title=c["title"], goal=c["goal"], requires=c["requires"],
                                 topics=[principles[n - 1]["name"] for n in c["concepts"]])
                            for i, c in enumerate(chapters, 1)])
    articles, accepted, issues = {}, {}, []
    args.out.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        sources = list(pool.map(lambda spec: prepare(args, cfg, review, spec), specs))
    edition = None
    if getattr(args, "edit", False):
        from .editor import plan_edition, brief_for
        from .inventory import inventory
        files = inventory(args.repo, args.commit, cfg.exclude)["files"]
        edition = plan_edition(outline, model, principles, caller(cfg.agent, args.out / "editor"))
        save(args.out / "edition.json", edition)
    save(args.out / "inputs.json", dict(source_commit=args.commit, outline=outline, model=model, principles=principles,
         generator=cfg.agent.label, reviewer=review.agent.label, rounds=args.rounds, passes=args.book_passes))
    targets = numbers
    retries = {}
    for index in range(1, args.book_passes + 1):
        folder = args.out / f"pass-{index}"
        folder.mkdir()
        previous_bounds = [item[2] for item in sources]

        def produce(i):
            local = copy(args)
            local.out = folder / f"chapter-{i:02}"
            if i in retries:
                local.previous, local.history, sources[i - 1] = retries[i]
            spec = specs[i - 1]
            brief = dict(shared, chapter=i, architecture=spec["architecture"],
                         assigned=[principles[n - 1] for n in chapters[i - 1]["concepts"]])
            if edition:
                brief["edition"] = brief_for(edition, i)
                local.research_files = files
            if issues:
                requests = [item for item in issues if item["chapter"] == i]
                related = sorted({j for item in requests for j in item["related"]})
                if edition and related and i not in retries:
                    local.peers = {j: previous_bounds[j - 1] for j in related}
                brief.update(requests=requests, original=articles[i],
                             related=[dict(chapter=j, article=articles[j]) for j in related])
            result = study(local, cfg, review, spec, brief=brief, prepared=sources[i - 1])
            if result is None:
                return i, None, getattr(local, "retry", None)
            # Each worker owns one distinct chapter. A rewrite must retain its
            # previous source windows even when it identifies no further gap.
            path, article, sources[i - 1] = result
            return i, path.relative_to(args.out).as_posix(), article

        # All revisions see the same previously reviewed edition, regardless of job order.
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(produce, targets))
        failed = []
        retries = {}
        for i, origin, text in results:
            if not origin:
                failed.append(i)
                if text:
                    retries[i] = text
                continue
            articles[i] = text
            accepted[i] = dict(origin=origin, sha256=hashlib.sha256(text.encode()).hexdigest())
        save(folder / "chapters.json", dict(targets=targets, failed=failed, accepted=accepted))
        if failed:
            print(f"장별 검토를 통과하지 못했습니다. {failed}")
            if index < args.book_passes and len(retries) == len(failed):
                targets = failed
                continue
            return 1
        manuscript = render(outline, model, articles, cfg.visuals.max_nodes)
        verdict = audit(outline, model, articles, caller(review.agent, folder / "review"),
                        principles=principles, edition=edition)
        save(folder / "review.json", verdict)
        issues = verdict["issues"]
        if not issues:
            save(args.out / "book.json", dict(schema=1, source_commit=args.commit, passes=index,
                 chapters=accepted, sha256=hashlib.sha256(manuscript.encode()).hexdigest()))
            (args.out / "book.md").write_text(manuscript, encoding="utf-8", newline="\n")
            print(args.out / "book.md")
            return 0
        targets = sorted({item["chapter"] for item in issues})
    print(f"전체 검토에서 남은 지적이 {len(issues)}건입니다. {folder}")
    return 1
