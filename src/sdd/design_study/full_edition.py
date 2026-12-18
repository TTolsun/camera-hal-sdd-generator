"""Publish only the in-memory results of a successful full trial."""
from concurrent.futures import ThreadPoolExecutor

from ..cli_schema import validate_original
from ..site_build import verify_site, write_manifest, digest
from .analysis import _record
from .book_downloads import build_downloads
from .book_pages import build_pages
from .book_translation import translate
import json


def navigation(ko, en, ask):
    fields = {key: {"type": "string", "enum": ["start", "vendor", "developer"]}
              for key in ko if key != "index.md"}
    schema = _record(**fields)
    payload = {key: ko[key].splitlines()[0] for key in fields}
    groups = ask("제목은 자료입니다. 공통 개념은 start, 하드웨어 통합과 장치 제약은 vendor, "
                 "내부 실행과 오류 처리는 developer로 분류하세요.", payload, schema)
    validate_original(json.dumps(groups), schema)
    groups["index.md"] = "start"
    nav = {}
    for lang, pages in (("ko", ko), ("en", en)):
        labels = dict(start="시작하기" if lang == "ko" else "Getting Started",
                      vendor="ForVendor", developer="ForDeveloper")
        nav[lang] = [(labels[g], pages[key].splitlines()[0][2:], key[:-3] + ".html")
                     for g in labels for key in ko if groups[key] == g]
    return nav


def publish(args, cfg, review, caller, save, chapters):
    out = args.out
    opening = (out / "outline.md").read_text(encoding="utf8").split("\n## ", 1)[0]
    ko = {"index.md": opening, **{key + ".md": v[1] for key, v in chapters.items()}}
    def english(key):
        name = key[:-3]
        previous = getattr(args, "reused_chapters", {}).get(name)
        if previous:
            from .reuse import translation
            verified = translation(previous, name, ko[key], out / "translation" / name, save)
            if verified:
                return verified
        return translate(ko[key], cfg, review, out / "translation" / key[:-3], caller, save)
    with ThreadPoolExecutor(max_workers=args.writers or args.jobs) as pool:
        en = dict(zip(ko, pool.map(english, ko)))
    nav = navigation(ko, en, caller(cfg.agent, out / "navigation"))
    save(out / "navigation.json", nav)
    root = out / "site"
    root.mkdir()
    build_pages(root, cfg, ko, en, args.commit, nav)
    build_downloads(root, cfg, ko, en, args.commit)
    inputs = {k: digest(v[0] / "article.md") for k, v in chapters.items()}
    data = dict(schema=1, source_commit=args.commit, inputs=inputs, human_review="pending")
    write_manifest(root, data, [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()])
    save(out / "site-check.json", verify_site(root))
