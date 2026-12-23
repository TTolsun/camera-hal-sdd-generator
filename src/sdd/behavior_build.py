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


def _publish(cfg, root, views, chapter, commit):
    from .export_site import export_site
    page = (chapter/"pages/developer.md").read_text("utf8")
    accepted = auto_views.load_result(views, page, commit, cfg.visuals.max_nodes)
    cfg.sdd_dir = chapter/"pages"
    cfg.paths["sections_file"] = chapter/"sections.yaml"
    cfg.set_figure_views({"developer.md": accepted})
    export_site(cfg, root/"site", include_source_commit=False)
    _check_site(root/"site", views, chapter)
    return read_json(root/"site/site-manifest.json")["build_id"]


def _metrics(root, started):
    times = list(root.rglob("time.json"))
    reused = list(root.rglob("*reuse.json"))
    if (root/"verified.json").exists() and (root/"result.json").exists():
        reused = times
    save(root/"metrics.json", dict(seconds=round(time.monotonic()-started, 3),
         new=len(times)-len(reused), reused=len(reused),
         failed=sum(not read_json(t)["returned"] for t in times)))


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
    if not args.config or args.out.exists() or args.jobs < 1:
        raise ValueError("Use an explicit config, positive jobs and a new output")
    args.out = args.out.resolve()
    inputs = (args.reuse, args.verify, args.check_render, getattr(args, "resume_publication", None))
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
