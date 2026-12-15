"""Mount a separately reviewed volume in a bilingual reader site."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import posixpath
import shutil
import tempfile
from types import SimpleNamespace

import yaml

from .. import reader_edition
from ..config import load
from ..site_build import MANIFEST, digest, verify_site
from ..site_paths import owned_path
from .__main__ import caller, save
from .book_downloads import build_downloads
from .book_pages import build_pages
from .book_publication import articles, read, translate_pages
from .book_search import combine_search


def menu(edition, navigation, chapters, commit):
    pages = navigation["pages"]
    legacy = {p["path"].removesuffix(".md") + ".html": p["group"] for p in edition.pages}
    expected = set(legacy) | {"book/" + p for p in chapters}
    if (navigation["source_commit"] != commit or len(pages) != len(expected)
            or {p["path"] for p in pages} != expected
            or any(p["group"] not in edition.groups or legacy.get(p["path"], p["group"]) != p["group"]
                   or any(not isinstance(p[k], str) or not p[k].strip() for k in ("ko", "en")) for p in pages)):
        raise ValueError("사이드바의 그룹, 항목과 소스 커밋을 확인하세요.")
    return list(legacy), pages


def mount(stage, edition, pages, legacy, lang):
    prefix = "en/" if lang == "en" else ""
    base = "book/" + prefix
    rows, entries = [], []
    for page in pages:
        name = page["path"]
        target = base + name[5:] if name.startswith("book/") else prefix + name
        entries.append(dict(page, path=target.removesuffix(".html") + ".md"))
        rows.append((edition.groups[page["group"]][lang], page[lang], posixpath.relpath(target, base)))
    view = SimpleNamespace(groups=edition.groups, pages=entries)
    for name in legacy:
        current = prefix + name
        path = owned_path(stage, current)
        doc = path.read_text(encoding="utf-8")
        slot = reader_edition._part(r'(<aside id="sidebar">.*?<nav aria-label="[^"]+">).*?</nav>', doc, "menu")
        nav = reader_edition._navigation(view, "", lang, current)
        doc = doc[:slot.start()] + slot[1] + nav + "</nav>" + doc[slot.end():]
        if name == "index.html":
            label = "Software Design" if prefix else "소프트웨어 설계서"
            link = posixpath.relpath(base + "index.html", prefix or ".")
            # Keep navigation in the existing breadcrumb. A new paragraph before
            # the article changes both the reviewed introduction and figure positions.
            intro = f'<span>·</span> <a class="design-book" href="{link}">{label}</a>'
            crumb = reader_edition._part(r'(<p class="breadcrumb">.*?)</p>', doc, "breadcrumb")
            if 'class="design-book"' not in crumb[1]:
                doc = doc[:crumb.start()] + crumb[1] + " " + intro + "</p>" + doc[crumb.end():]
            if intro not in doc:
                raise ValueError("시작 페이지에서 설계서 링크를 확인하세요.")
        path.write_text(doc, encoding="utf-8", newline="\n")
    return rows


def manifest(root, data, paths):
    data.pop("build_id", None)
    data["outputs"] = {name: digest(owned_path(root, name)) for name in sorted(paths)}
    data["build_id"] = sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    save(root / MANIFEST, data)


def assemble(stage, cfg, site, navigation, ko, en, commit, manuscript):
    edition = reader_edition.load(cfg)
    chapters = [n.removesuffix(".md") + ".html" for n in ko]
    legacy, pages = menu(edition, yaml.safe_load(navigation.read_bytes()), chapters, commit)
    parent = read(site / MANIFEST)
    if parent["schema"] != 1:
        raise ValueError("Unsupported reader site")
    for name, expected in parent["outputs"].items():
        source = owned_path(site, name)
        if digest(source) != expected:
            raise ValueError(f"기존 사이트 파일이 변경됐습니다. {name}")
        if name == "book/" + MANIFEST:
            continue
        if name.startswith("book/"):
            raise ValueError("기존 사이트와 설계서 경로가 겹칩니다.")
        target = owned_path(stage, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    nav = {lang: mount(stage, edition, pages, legacy, lang) for lang in ("ko", "en")}
    url = cfg.site.public_url
    options = replace(cfg.site, public_url=url.rstrip("/") + "/book/" if url else "",
                      mermaid_dir=str((site / "assets/mermaid").resolve()) if cfg.site.mermaid_dir else "")
    settings = SimpleNamespace(root=cfg.root, visuals=cfg.visuals, site=options)
    book = stage / "book"
    build_pages(book, settings, ko, en, commit, nav)
    build_downloads(book, settings, ko, en, commit)
    combine_search(stage, dict.fromkeys(nav, legacy), chapters)
    inputs = dict(source_commit=commit, navigation=digest(navigation), manuscript=manuscript)
    manifest(book, dict(schema=1, **inputs, human_review="pending"),
             [p.relative_to(book).as_posix() for p in book.rglob("*") if p.is_file()])
    parent["inputs"]["design_book"] = inputs
    manifest(stage, parent, [p.relative_to(stage).as_posix() for p in stage.rglob("*")
                             if p.is_file() and (book not in p.parents or p == book / MANIFEST)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "review-config", "navigation", "site", "book", "translations", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    cfg, review = (load(p, require_explicit_cli=True) for p in (args.config, args.review_config))
    if (args.config.resolve() == args.review_config.resolve()
            or any(a.kind != "cli" for a in (cfg.agent, review.agent)) or cfg.site.require_approval):
        parser.error("독립 CLI 검토 설정과 자동 검토본의 게시 정책을 확인하세요.")
    if args.out.exists() or args.out.resolve().is_relative_to(args.site.resolve()):
        parser.error("기존 사이트 밖에 새 출력 경로를 지정하세요.")
    if any(args.translations.resolve().is_relative_to(root.resolve()) for root in (args.site, args.out)):
        parser.error("번역과 검토 기록은 공개 사이트 밖에 저장하세요.")
    ko = articles(args.book, args.commit, cfg.visuals.max_nodes)
    en = translate_pages(ko, cfg, review, args.translations, caller, save, args.jobs, args.commit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        stage = Path(temp) / "site"
        assemble(stage, cfg, args.site, args.navigation, ko, en, args.commit, digest(args.book / "book.md"))
        print(verify_site(stage))
        stage.rename(args.out)


if __name__ == "__main__":
    main()
