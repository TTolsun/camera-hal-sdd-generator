"""Reproducible reader edition build. Only the approved CLI supplies prose."""
from argparse import Namespace
from pathlib import Path
import tempfile
import time

from . import auto_views, behavior_chapter, behavior_model, review_impact
from .config import load
from .design_study.analysis import corpus
from .source_git import resolve_commit
from .state_io import save, read_json, json_digest, text_digest
from .trial_workspace import reject_symlinks


def configure(parser):
    for name in ("repo", "template", "plan", "tasks", "reader", "technical", "final", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--reuse", type=Path, help="Previously verified behavior-build directory")
    parser.add_argument("--revise-chapter", type=Path,
                        help="Recheck drafts and figure reviews from a rejected chapter round")
    parser.add_argument("--prepare-english", type=Path, metavar="CLI_PROFILE",
                        help="With --reuse, translate the verified edition into a private review catalog")
    parser.add_argument("--review-catalog", type=Path,
                        help="Revalidate a private English catalog against original translation receipts")
    parser.add_argument("--english-review", type=Path, help="Independent English review CLI profile")
    parser.add_argument("--verify-english", type=Path, help="Reproduce a reviewed bilingual build without new calls")
    parser.add_argument("--repair-english", type=Path, action="append",
                        help="Use a rejected English review, repeating in chronological order")
    parser.add_argument("--verify", type=Path, help="Check an existing edition without new calls")
    parser.add_argument("--check-render", type=Path, help="Diagnose an exported round without approving it")
    parser.add_argument("--resume-publication", type=Path,
                        help="Replay a reviewed round and regenerate the site after an export check failed")
    parser.add_argument("--theme", choices=("mintlify", "svelte", "svelte-dark"), help="Override the site theme for this build")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--skip-clang-uml", action="store_true")
    parser.set_defaults(fn=run)


def _views(args, draft, directory, prior=None, verify=False):
    changed = prior and read_json(prior/"input.json")["source_commit"] != read_json(draft/"input.json")["source_commit"]
    auto_views.run(Namespace(**{**vars(args), "out":directory}, article=draft/"article.md",
        evidence=draft/"input.json", changed_source=bool(changed), reuse_reviews=prior,
        verify_existing=verify, rounds=1, source_repairs=0, chapter_review=None,
        repair_from=None, review_from=None, resume_repairs=False, resume_figures=False))


def _configure_pages(cfg, views, chapter, commit):
    page = (chapter/"pages/developer.md").read_text("utf8")
    accepted = auto_views.load_result(views, page, commit, cfg.visuals.max_nodes)
    cfg.sdd_dir = chapter/"pages"
    cfg.paths["sections_file"] = chapter/"sections.yaml"
    cfg.set_figure_views({"developer.md": accepted})


def _publish(cfg, root, views, chapter, commit):
    from .export_site import export_site
    _configure_pages(cfg, views, chapter, commit)
    export_site(cfg, root/"site", include_source_commit=False)
    _check_site(root/"site", views, chapter)
    return read_json(root/"site/site-manifest.json")["build_id"]


def _prepare_english(args, cfg, previous, commit):
    from .localization_cli import prepare_catalog
    profile = args.prepare_english.resolve()
    translator = load(profile, require_explicit_cli=True)
    if translator.agent.kind != "cli":
        raise ValueError("English translation requires a CLI profile")
    _configure_pages(cfg, previous/"views", previous/"review", commit)
    cfg.set_translation_preview(profile, translator)
    target = args.out/"english-catalog.json"
    from .behavior_localization import labels, figures
    source = getattr(args, "review_catalog", None)
    units = labels(previous, cfg.visuals.max_nodes)
    archive = cfg.build_dir/"translation-prompts/cli"
    before = set(archive.glob("*.stdout.txt"))
    started = time.monotonic()
    try:
        report = prepare_catalog(cfg, target, translate=not source, figure_labels=units,
                                 recover_batches=bool(translator.review.cli_checkpoint and not source))
    finally:
        attempts = set(archive.glob("*.stdout.txt")) - before
        save(args.out/"translation-metrics.json", dict(seconds=round(time.monotonic()-started, 3),
             new=len(attempts), failed=sum(p.with_name(p.name.replace(".stdout.txt", ".failure.json")).exists()
                                           for p in attempts)))
    if source:
        from .translation_provenance import verified_catalog_units
        from .translation import fixed_translation
        original = read_json(source)
        current = read_json(target)
        for key in ("pages", "source_commit", "translation_contexts", "source_contexts"):
            if current[key] != original[key]:
                raise ValueError("Different translation inputs: " + key)
        proof = verified_catalog_units(translator.agent, current | {"strings": original["strings"]},
                                       [cfg.build_dir/"translation-prompts/calls"])
        if current["strings"].keys() != original["strings"].keys():
            raise ValueError("Different translation units")
        for key, value in original["strings"].items():
            if not value or (key not in proof and value != fixed_translation(key)):
                raise ValueError("Unverified English translation: " + key[:80])
        current["strings"] = original["strings"]
        if getattr(args, "repair_english", None):
            from .behavior_localization import repair_english
            repair_english(args, current, commit)
        save(target, current)
        report.update(missing_translations=0, verified_units=len(proof))
    if (report["missing_translations"] or read_json(target)["source_commit"] != commit
            or resolve_commit(args.repo, "HEAD") != commit):
        raise ValueError("Incomplete translation or changed source revision")
    from .site_localization import KOREAN
    strings = read_json(target)["strings"]
    def translate(value):
        return strings[value.strip()] if KOREAN.search(value) else value
    review = args.out/"english-figures"
    review.mkdir()
    localized = {}
    for i, (page, svg) in enumerate(figures(previous, cfg.visuals.max_nodes, translate), 1):
        if KOREAN.search(svg):
            raise ValueError("Untranslated English SVG")
        (review/f"{page}-{i}.svg").write_text(svg, encoding="utf8")
        localized.setdefault(page+".html", []).append(svg)
    if not localized and getattr(args, "english_review", None):
        raise ValueError("Missing English figure projections")
    if localized:
        from .export_site import _render_site
        from .behavior_edition import check_public_files
        cfg.set_translation_preview(profile, translator, target)
        preview = _render_site(cfg, args.out/"private-preview", full_document=True,
                               include_source_commit=False, localized_figures=localized)
        check_public_files(preview, read_json(previous/"views/input.json"), previous/"review/atlas/views.json")
        if getattr(args, "english_review", None):
            from .behavior_localization import review_english
            review_english(args, preview, strings, commit)
            if getattr(args, "verify_english", None):
                from .behavior_browser import verify
                from .export_site import export_site
                if resolve_commit(args.repo, "HEAD") != commit:
                    raise ValueError("Source changed before bilingual export")
                from .site_build import digest, verify_site
                staged = args.out/"candidate"
                export_site(cfg, staged, include_source_commit=False, localized_figures=localized)
                check_public_files(staged, read_json(previous/"views/input.json"),
                                   previous/"review/atlas/views.json")
                def payload(path):
                    return {p.relative_to(path):digest(p) for p in path.rglob("*")
                            if p.is_file() and p != path/"site-manifest.json"}
                if payload(staged) != payload(preview):
                    raise ValueError("Bilingual export differs from reviewed preview")
                verify(staged, args.out/"browser")
                verify_site(staged)
                if resolve_commit(args.repo, "HEAD") != commit:
                    raise ValueError("Source changed during browser checks")
                staged.rename(args.out/"site")
                print("Verified bilingual site and English review receipts", flush=True)
    save(args.out/"translation.json", dict(report, source_commit=commit,
         catalog_sha=json_digest(read_json(target)), profile_sha=text_digest(profile.read_text("utf8"))))
    if not getattr(args, "verify_english", None):
        print("Prepared private English review materials. No publication.", flush=True)
    return 0


def _metrics(root, started):
    times = list(root.rglob("time.json"))
    reused = list(root.rglob("*reuse.json"))
    if (root/"verified.json").exists() and (root/"result.json").exists():
        reused = times
    extra = root/"translation-metrics.json"
    translation = read_json(extra) if extra.exists() else {"new": 0, "failed": 0}
    replay = root/"english-review/replay.json"
    replay_count = read_json(replay)["calls"] if replay.exists() else 0
    save(root/"metrics.json", dict(seconds=round(time.monotonic()-started, 3),
         new=len(times)-len(reused)+translation["new"], reused=len(reused)+replay_count,
         failed=sum(not read_json(t)["returned"] for t in times)+translation["failed"]))


def _previous(root):
    root = reject_symlinks(root, recursive=True)
    status = read_json(root/"result.json")
    index = status["round"]
    if type(index) is not int or index not in range(1, 5):
        raise ValueError("Invalid previous round")
    from .site_build import verify_site
    verify_site(root/"site")
    accepted = root/f"round-{index}"
    manifest = read_json(accepted/"views/input.json")
    evidence = read_json(root/"evidence.json")
    if (status["build_id"] != read_json(root/"site/site-manifest.json")["build_id"]
            or status["source_commit"] != manifest["source_commit"]
            or evidence != {k:manifest[k] for k in ("source_commit", "ranges", "evidence_sha")}):
        raise ValueError("Previous edition does not match its evidence")
    if not read_json(accepted/"review/status.json")["passed"]:
        raise ValueError("Unapproved previous revision")
    return accepted, status


def _correct_source(plan, views, model):
    blocked = read_json(views/"source-status.json")["blocked"]
    review = read_json(views/"source/response.json")
    tasks = {f"figure_{i}":task for i,task in enumerate(plan["sections"], 1)}
    if not blocked or not set(blocked) <= tasks.keys():
        raise ValueError("Unidentified source defect")
    for key in blocked:
        task = tasks[key]
        findings = review[key]["findings"]
        if not findings:
            raise ValueError("Missing source counterexample")
        section = next(s for s in model["sections"] if s["id"] == task["id"])
        task["correction"] = dict(findings=findings, events=section["events"],
                                  instruction="소스 반례에 맞게 사건과 간선 조건을 고치세요. 필수 조건과 예외는 유지하세요.")


def _chapter_route(review):
    design = review/"design.json"
    if design.exists():
        issues = read_json(design)["defects"]
        visual = issues and all(issue["kind"] == "figure" for issue in issues)
    else:
        issues = [r for r in read_json(review/"evaluation.json")["evaluations"].values()
                  if not r["resolved"] or r["outcome"] != "pass"]
        visual = issues and all(issue["outcome"] == "visual" for issue in issues)
    if not visual:
        save(review/"revision.json", dict(target="chapter", blockers=issues))
        raise behavior_chapter.ChapterRejection(
            "Revise the chapter plan or text using revision.json, then use --revise-chapter with this round")


def _build(args):
    from .figure_repair import ModelRejection
    from . import extract
    cfg = load(Path(args.config).resolve(), require_explicit_cli=True)
    if getattr(args, "theme", None):
        if args.verify or args.check_render:
            raise ValueError("Use --reuse to publish a different theme")
        cfg.set_site_theme(args.theme)
    root = args.out
    plan = read_json(args.plan)
    if not plan.get("edition") or not plan.get("scope_by_files"):
        raise ValueError("Expected an edition with explicit section file scopes")
    files = sorted({name for item in plan["sections"] for name in item["files"]})
    for item in plan["sections"]:
        item["projection"] = True
        item["uml"] = True
        if not item.get("visual_checks"):
            raise ValueError("Specify visual_checks for every scenario")
    save(root/"plan.json", plan)
    commit = resolve_commit(args.repo, "HEAD")
    sources = corpus(args.repo, commit, files, "source")
    evidence = dict(source_commit=commit, ranges={k:[[0,len(v)]] for k,v in sources.items()},
                    evidence_sha={k:text_digest(v) for k,v in sources.items()})
    save(root/"evidence.json", evidence)
    identity = json_digest([review_impact.POLICY, plan, str(args.repo.resolve()), args.template.read_text("utf8"),
                            read_json(args.tasks), *[text_digest(Path(p).read_text("utf8")) for p in
                            (args.config, args.reader, args.technical, args.final)]])
    previous = None
    resume = getattr(args, "resume_publication", None)
    if args.reuse or args.verify or args.check_render or resume:
        if args.check_render or resume:
            from .site_build import verify_site
            previous = reject_symlinks(args.check_render or resume, recursive=True)
            directory = previous.parent
            verify_site(directory/"site")
            if (read_json(directory/"plan.json") != plan or read_json(directory/"evidence.json") != evidence
                    or read_json(previous/"views/input.json")["source_commit"] != commit):
                raise ValueError("Different rendering inputs")
        else:
            previous, status = _previous(args.reuse or args.verify)
            if identity != status["identity"]:
                raise ValueError("Different project, tasks, rules or profiles")
        _views(args, previous/"draft", previous/"views", verify=True)
        with tempfile.TemporaryDirectory() as temp:
            replay = Path(temp)/"review"
            behavior_chapter.run(Namespace(**{**vars(args), "out":replay}, prior=None,
                                          views=previous/"views", verify_chapter=previous/"review"))
            for file in replay.rglob("*"):
                if file.is_file() and file.read_bytes() != (previous/"review"/file.relative_to(replay)).read_bytes():
                    raise ValueError(f"Changed chapter result: {file.name}")
        if resume:
            # Never bless the failed export. Rebuild it in a fresh directory
            # only after reproducing the source, figure and chapter reviews.
            if previous.name not in {f"round-{i}" for i in range(1, 5)}:
                raise ValueError("Expected a reviewed round")
            from .behavior_edition import chapter_titles
            manifest = read_json(previous/"views/input.json")
            template, _ = chapter_titles(args.template.read_text("utf8"), manifest["behavior_model"], cfg.site.title)
            if template != manifest["behavior_template"]:
                raise ValueError("Different template for resumed publication")
            index = int(previous.name[-1])
            status = dict(identity=identity, round=index, source_commit=commit)
        if args.check_render:
            _check_site(directory/"site", previous/"views", previous/"review")
            print("Render diagnostic passed")
            return 0
        if args.verify:
            if evidence != read_json(args.verify/"evidence.json") or commit != status["source_commit"]:
                raise ValueError("Changed source revision")
            _check_site(args.verify/"site", previous/"views", previous/"review")
            save(root/"verified.json", status)
            print("Verified complete edition without new CLI calls")
            return 0
    cfg.facts_dir = root/"facts"
    extract.run(cfg, skip_comments=False, skip_clang_uml=args.skip_clang_uml)
    if read_json(cfg.facts_path)["meta"]["source_commit"] != commit:
        raise ValueError("Mixed extraction and evidence commits")
    if getattr(args, "prepare_english", None):
        if commit != status["source_commit"] or evidence != read_json(args.reuse/"evidence.json"):
            raise ValueError("Prepare English only from an identical reviewed source revision")
        return _prepare_english(args, cfg, previous, commit)
    prior = previous/"views" if previous else None
    if previous and commit == status["source_commit"]:
        # Replay has independently reconstructed the approved decisions.
        # Republish with the current assets, keeping the original immutable.
        import shutil
        original = previous.parent
        if evidence != read_json(original/"evidence.json") or plan != read_json(original/"plan.json"):
            raise ValueError("Changed input for identical-source reuse")
        accepted = root/previous.name
        shutil.copytree(previous, accepted)
        if previous.name != "round-1":
            shutil.copytree(original/"round-1/draft", root/"round-1/draft")
        if resolve_commit(args.repo, "HEAD") != commit:
            raise ValueError("Source changed during reuse")
        site = _publish(cfg, root, accepted/"views", accepted/"review", commit)
        save(root/"result.json", dict(status, build_id=site))
        save(root/"verified.json", status)
        print("Republished verified edition without new CLI calls", flush=True)
        return 0
    correction = feedback = None
    draft_source = args.reuse/"round-1/draft" if previous else None
    if getattr(args, "revise_chapter", None):
        rejected = reject_symlinks(args.revise_chapter, recursive=True)
        if (read_json(rejected/"review/status.json")["passed"] is not False
                or read_json(rejected.parent/"evidence.json") != evidence):
            raise ValueError("Expected a rejected chapter on the same source")
        draft_source = rejected/"draft"
        prior = rejected/"views"
        _views(args, draft_source, prior, verify=True)
    draft_plan = root/"plan.json"
    approved = read_json(prior/"input.json") if previous else None
    for index in range(1, 5):
        work = root/f"round-{index}"
        draft, views, review = work/"draft", work/"views", work/"review"
        print("Building", commit, work.name, flush=True)
        behavior_model.run(Namespace(jobs=args.jobs, config=args.config, repo=args.repo, template=args.template,
            evidence=root/"evidence.json", out=draft, draft_plan=None if correction else draft_plan,
            model=correction, visual_feedback=feedback,
            approved=approved if not correction else None,
            reuse_drafts=draft_source if not correction else None))
        if not correction:
            draft_source = draft
        try:
            _views(args, draft, views, prior)
        except ModelRejection:
            if index == 4:
                raise
            _correct_source(plan, views, read_json(draft/"model.json"))
            draft_plan = work/"corrected-plan.json"
            save(draft_plan, plan)
            correction = feedback = None
            prior = previous/"views" if previous else None
            continue
        except auto_views.FigureRejection:
            if index == 4:
                raise
            correction, prior, feedback = draft/"model.json", views, views/"1"
            continue
        try:
            behavior_chapter.run(Namespace(**{**vars(args), "out":review}, prior=None, views=views))
        except behavior_chapter.ChapterRejection:
            _chapter_route(review)
            if index == 4:
                raise
            correction, prior, feedback = draft/"model.json", views, review
            continue
        if resolve_commit(args.repo, "HEAD") != commit:
            raise ValueError("Source changed during build")
        site = _publish(cfg, root, views, review, commit)
        save(root/"result.json", dict(identity=identity, round=index, source_commit=commit, build_id=site))
        print("Verified", root/"site", flush=True)
        return 0


def run(args):
    if getattr(args, "repair_english", None):
        if not args.english_review or not args.review_catalog:
            raise ValueError("--repair-english requires --english-review and --review-catalog")
        if any(args.out.resolve().is_relative_to(folder.resolve()) for folder in args.repair_english):
            raise ValueError("Use an independent English repair directory")
    if getattr(args, "verify_english", None):
        if not args.english_review or not args.review_catalog:
            raise ValueError("--verify-english requires --english-review and --review-catalog")
        if args.out.resolve().is_relative_to(args.verify_english.resolve()):
            raise ValueError("Use an independent English verification directory")
    if getattr(args, "english_review", None) and not getattr(args, "prepare_english", None):
        raise ValueError("--english-review requires --prepare-english")
    if getattr(args, "review_catalog", None) and not getattr(args, "prepare_english", None):
        raise ValueError("--review-catalog requires --prepare-english")
    if getattr(args, "prepare_english", None) and not args.reuse:
        raise ValueError("--prepare-english requires --reuse of a reviewed edition")
    if not args.config or args.out.exists() or args.jobs < 1:
        raise ValueError("Use an explicit config, positive jobs and a new output")
    args.out = args.out.resolve()
    inputs = (args.reuse, args.verify, args.check_render, getattr(args, "resume_publication", None),
              getattr(args, "revise_chapter", None))
    if sum(bool(path) for path in inputs) > 1:
        raise ValueError("Use only one previous input")
    if (any(path and args.out.is_relative_to(path.resolve()) for path in inputs)
            or (getattr(args, "resume_publication", None)
                and args.out.is_relative_to(args.resume_publication.resolve().parent))):
        raise ValueError("Use an independent output directory")
    started = time.monotonic()
    args.out.mkdir(parents=True)
    try:
        return _build(args)
    finally:
        _metrics(args.out, started)


def _uml_shapes(root, notation):
    groups = [g for g in root.iter() if g.get("data-uml")==notation]
    if len(groups)!=1:
        raise ValueError("Missing UML diagram")
    return [[e.tag.split("}")[-1], dict(e.attrib)] for e in groups[0].iter()
            if e.tag.split("}")[-1] in ("path","circle","rect")]


def _check_site(site, views, chapter):
    from xml.etree import ElementTree
    from playwright.sync_api import sync_playwright
    from .design_study.reader_groups import LABELS
    from .behavior_edition import check_public_files
    check_public_files(site, read_json(views/"input.json"), chapter/"atlas/views.json")

    def check_navigation(page, current):
        labels = LABELS["ko"]
        groups = page.locator("#sidebar nav > details.nav-group")
        if groups.locator(":scope > summary").all_text_contents() != list(labels.values()):
            raise ValueError("Missing or reordered reader groups")
        paths = [["index", "glossary"], ["vendor"], ["developer"]]
        if (chapter/"atlas").exists():
            paths[-1].append("architecture")
        for i, names in enumerate(paths):
            links = groups.nth(i).locator("a")
            if links.evaluate_all("links => links.map(a => a.getAttribute('href'))") != [n+".html" for n in names]:
                raise ValueError("Missing or misplaced reader links")
            if i == 0 and links.all_text_contents() != ["문서 안내", "용어집"]:
                raise ValueError("Incorrect getting started links")
        active = groups.locator('a[aria-current="page"]')
        if active.count() != 1 or active.get_attribute("href") != current+".html":
            raise ValueError("Incorrect current page")
        picker = page.locator(".site-header details.language-selector")
        if picker.count() != 1 or not picker.locator("summary").is_visible():
            raise ValueError("Missing language selector")
        picker.locator("summary").click()
        if (not picker.locator('[lang="ko"]').is_visible()
                or not picker.locator('[lang="en"]').is_visible()):
            raise ValueError("Missing language choices")
        page.keyboard.press("Escape")

    def inspect_page(page, records, views):
        nodes = page.locator("article pre.mermaid[data-ready=true] > svg[data-view]")
        if nodes.count() != len(records):
            raise ValueError("Missing inline SVG")
        for i, view in enumerate(records):
            element = nodes.nth(i)
            root = ElementTree.parse(views/f"{i+1}.svg").getroot()
            texts = [e.text or "" for e in root.iter() if e.tag.endswith("}text")]
            if (element.get_attribute("data-view") != view["kind"]
                    or element.locator("text").all_text_contents() != texts):
                raise ValueError("Published SVG differs from reviewed diagram")
            notation = view.get("uml", {}).get("type")
            if notation and notation != "dependency":
                if notation == "class":
                    italic = element.locator("text").evaluate_all(
                        "nodes => nodes.flatMap((n,i) => getComputedStyle(n).fontStyle === 'italic' ? [i] : [])")
                    if italic != view["uml"]["notation"]["italic_text_indices"]:
                        raise ValueError("Published UML abstract notation differs from reviewed SVG")
                expected_shapes = _uml_shapes(root, notation)
                published = element.locator(f'g[data-uml="{notation}"]')
                if published.count() != 1:
                    raise ValueError("Missing published UML notation")
                shapes = published.evaluate("""g => Array.from(g.querySelectorAll('path,circle,rect'),
                    e => [e.localName, Object.fromEntries(Array.from(e.attributes, a => [a.name,a.value]))])""")
                if shapes != expected_shapes:
                    raise ValueError("Published UML symbols differ from the reviewed SVG")
            handle = element.element_handle()
            element.click()
            dialog = page.locator("#diagram-dialog[open] #diagram-canvas > svg")
            if not dialog.evaluate("(node,original)=>node===original", handle):
                raise ValueError("Incorrect expanded diagram")
            if notation and notation != "dependency":
                term = dialog.locator(".node text").first.text_content()
                page.locator("#node-search").fill(term)
                dialog.locator(".node.is-match").first.wait_for()
                page.locator("#node-search").fill("")
            page.locator("#zoom-in").click()
            page.locator("#zoom-fit").click()
            page.keyboard.press("Escape")
            page.wait_for_function(
                "svg => svg.isConnected && svg.matches('article pre.mermaid[data-ready=true] > svg[data-view]')",
                arg=handle)
            if not element.evaluate("(node,original)=>node===original", handle):
                raise ValueError("Diagram was not restored")

    records = read_json(views/"views.json")
    with sync_playwright() as engine:
        browser = engine.chromium.launch()
        if (chapter/"atlas").exists():
            geometry = browser.new_page()
            for svg in (chapter/"atlas").glob("*.svg"):
                auto_views._check_svg(geometry,svg.read_text("utf8"))
            geometry.close()
        for width in (390, 1366):
            page = browser.new_page(viewport={"width":width, "height":900})
            page.set_default_timeout(5000)
            for role in ("index", "glossary", "vendor", "developer"):
                page.goto((site/(role+".html")).resolve().as_uri())
                check_navigation(page, role)
                if role in ("index", "glossary"):
                    continue
                if page.locator("#search-open, #menu-toggle").evaluate_all("""buttons => buttons.some(b => {
                    if (!b.offsetWidth) return false;
                    const rect = b.getBoundingClientRect();
                    return rect.right > innerWidth || rect.left < 0 ||
                           rect.height > 2.8 * parseFloat(getComputedStyle(b).lineHeight);
                })"""):
                    raise ValueError("Header controls overflow or wrap vertically")
                expected = (chapter/"pages"/(role+".md")).read_text("utf8").splitlines()[0][2:]
                if page.locator("h1").first.inner_text().strip() != expected:
                    raise ValueError("Incorrect published reader titles or order")
            inspect_page(page, records, views)
            if (chapter/"atlas").exists():
                page.goto((site/"architecture.html").resolve().as_uri())
                check_navigation(page, "architecture")
                inspect_page(page, read_json(chapter/"atlas/views.json"),chapter/"atlas")
            page.close()
        browser.close()
