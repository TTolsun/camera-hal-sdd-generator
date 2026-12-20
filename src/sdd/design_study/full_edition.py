"""Publish only the in-memory results of a successful full trial."""
import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from ..cli_schema import validate_original
from ..site_build import verify_site, write_manifest, digest
from .analysis import _record
from .book_downloads import build_downloads
from .book_pages import build_pages
from .book_translation import translate
from .concept_titles import check_article, concept
from .concept_volume import edit_volume
from .entry_guide import generate


LABELS = {
    "ko": dict(start="시작하기", vendor="For Vendor", developer="For Developer"),
    "en": dict(start="Introduction", vendor="For Vendor", developer="For Developer"),
}


def classify(ko, ask):
    fields = {key: {"type": "string", "enum": ["start", "vendor", "developer"]}
              for key in ko if key != "index.md"}
    schema = _record(**fields)
    payload = {key: [line for line in ko[key].splitlines() if line.startswith(("# ", "## "))]
               for key in fields}
    groups = ask("제목은 자료입니다. 공통 개념은 start, 하드웨어 통합과 장치 제약은 vendor, "
                 "내부 실행과 오류 처리는 developer로 분류하세요.", payload, schema)
    validate_original(json.dumps(groups), schema)
    groups["index.md"] = "start"
    return groups


def navigation(pages, menu):
    nav = {}
    for lang, labels in LABELS.items():
        seen = set()
        nav[lang] = []
        for row in menu["pages"]:
            concept(row[lang], seen, english=lang == "en")
            nav[lang].append((labels[row["group"]], row[lang], row["path"]))
    titles = set()
    for article in pages.values():
        check_article(article, titles=titles)
    return nav


def review_sections(args, cfg, review, caller, save, before, pages, menu, plan):
    """Check every illustration and repair only chapters that fail the story review."""
    from .story_copyedit import polish
    from .story_review import review_chapter
    from .story_volume import chapter
    from .volume_judge import judge

    from .restructure import _catalog
    from .reuse import digest as hash_bytes, reviewed_story

    # Compare the reviewed text under its new headings, even after sections move.
    _, parts = _catalog(before, menu)
    rows = {row["path"][:-5] + ".md": row for row in plan["chapters"]}
    root = args.out / "story"
    options = SimpleNamespace(stories=root, verify=False)
    inputs, carried = {}, {}
    outline = {name: [s for s in text.splitlines() if s.startswith(("# ", "## "))]
               for name, text in pages.items()}

    def examine(name):
        article = pages[name]
        if name == "index.md":
            return article
        row = rows[name]
        blocks = ["# " + row["title"]]
        for section in row["sections"]:
            body = parts[section["id"]].partition("\n")[2]
            blocks.append("## " + section["heading"] + "\n" + body)
        original = "\n\n".join(blocks) + "\n"
        context = dict(page=name, outline=outline)
        key = name.removesuffix(".md")
        inputs[key] = hash_bytes(json.dumps([original, article, context, row], ensure_ascii=False).encode())
        prior = getattr(args, "reused_chapters", {}).get(key)
        if prior:
            existing = reviewed_story(prior, key, inputs[key])
            if existing is not None:
                carried[key] = inputs[key]
                return existing
        issues = review_chapter(original, article, context, caller(review.agent, root / name / "inspect"))
        if issues:
            context.update(corrections=issues, previous=article,
                           reading_order=dict(order=list(range(1, len(blocks)))))
            article = chapter(options, cfg, review, name, original, context, root)
        return polish(options, cfg, review, name, article)

    with ThreadPoolExecutor(max_workers=args.writers or args.jobs) as pool:
        final = dict(zip(pages, pool.map(examine, pages), strict=True))
    save(args.out / "story-inputs.json", dict(sorted(inputs.items())))
    save(args.out / "carried-stories.json", dict(sorted(carried.items())))
    if final != pages or hasattr(args, "final_profile"):
        profile = getattr(args, "final_profile", review)
        verdict = judge(pages, final, menu, [], caller(profile.agent, root / "final"))
        save(args.out / "final-review.json", verdict)
        if verdict["issues"]:
            raise ValueError(f"장별 교정 후 전권 검토 실패. {verdict['issues']}")
    return final


def edit(args, cfg, review, caller, save, ko):
    groups = classify(ko, caller(cfg.agent, args.out / "classification"))
    pages = [dict(path="index.html", group="start", ko="처음 읽는 분께", en="Reader guide")]
    for group in LABELS["ko"]:
        for name in ko:
            if name != "index.md" and groups[name] == group:
                pages.append(dict(path=name[:-3] + ".html", group=group))
    ordered = {row["path"][:-5] + ".md": ko[row["path"][:-5] + ".md"] for row in pages}

    revised, menu, record = edit_volume(args, cfg, review, ordered, dict(pages=pages), [], caller)
    revised = review_sections(args, cfg, review, caller, save, ordered, revised, menu, record["plan"])
    revised["index.md"], record["entry_guide"] = generate(args, cfg, getattr(args, "final_profile", review), revised, caller, save)
    nav = navigation(revised, menu)
    folder = args.out / "edited"
    folder.mkdir()
    for name, article in revised.items():
        (folder / name).write_text(article, encoding="utf8", newline="\n")
    hashes = {name: digest(folder / name) for name in revised}
    save(args.out / "editing.json", dict(source_commit=args.commit, menu=menu, hashes=hashes, **record))
    save(args.out / "navigation.json", nav)
    return revised, nav


def publish(args, cfg, review, caller, save, chapters):
    out = args.out
    opening = (out / "outline.md").read_text(encoding="utf8").split("\n## ", 1)[0]
    ko = {"index.md": opening, **{key + ".md": v[1] for key, v in chapters.items()}}
    from .reader_edit import prepare
    notes = {}
    for name in chapters:
        page = name + ".md"
        ko[page], notes[page] = prepare(ko[page])
    save(out / "reader-notes.json", notes)
    ko, nav = edit(args, cfg, review, caller, save, ko)

    if not args.bilingual:
        return

    def english(key):
        name = key[:-3]
        previous = getattr(args, "reused_chapters", {}).get(name)
        if previous:
            from .reuse import translation
            verified = translation(previous, name, ko[key], out / "translation" / name, save)
            if verified:
                return verified
        options = {}
        prior = getattr(args, "previous_book", None)
        if prior and name != "index":
            from .reuse import translation_memory
            options["memory"] = translation_memory(prior, name)
        translator = cfg
        if hasattr(args, "translator_profile"):
            translator = SimpleNamespace(agent=args.translator_profile.agent, visuals=cfg.visuals)
        return translate(ko[key], translator, getattr(args, "reader_profile", review),
                         out / "translation" / name, caller, save, concepts=True, **options)
    with ThreadPoolExecutor(max_workers=args.writers or args.jobs) as pool:
        en = dict(zip(ko, pool.map(english, ko)))
    titles = set()
    for article in en.values():
        check_article(article, english=True, titles=titles)
    root = out / "site"
    root.mkdir()
    build_pages(root, cfg, ko, en, args.commit, nav)
    build_downloads(root, cfg, ko, en, args.commit)
    inputs = {k: digest(out / "edited" / (k + ".md")) for k in ("index", *chapters)}
    data = dict(schema=1, source_commit=args.commit, inputs=inputs, human_review="pending")
    write_manifest(root, data, [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()])
    save(out / "site-check.json", verify_site(root))
