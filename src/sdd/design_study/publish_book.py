"""Mount a separately reviewed volume in a bilingual reader site."""
import argparse
from dataclasses import replace
from hashlib import sha256
from html import escape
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


def primary_menu(edition, spec, chapters, commit):
    pages = spec["pages"]
    if (spec["source_commit"] != commit or [page["path"] for page in pages] != chapters
            or [p["group"] for p in pages] != [g for g in edition.groups for p in pages if p["group"] == g]
            or {p["group"] for p in pages} != set(edition.groups)
            or any(not isinstance(page[k], str) or not page[k].strip()
                   for page in [*pages, spec["titles"]] for k in ("ko", "en"))):
        raise ValueError("설계서의 소스 커밋, 장 순서, 메뉴 이름과 그룹을 확인하세요.")
    return {lang: [(edition.groups[p["group"]][lang], p[lang], p["path"]) for p in pages]
            for lang in ("ko", "en")}


def redirect(stage, path, destination):
    target = owned_path(stage, path)
    if target.exists() or not owned_path(stage, destination).is_file():
        raise ValueError(f"잘못된 이전 주소 연결입니다. {path}")
    target.parent.mkdir(parents=True, exist_ok=True)
    href = escape(posixpath.relpath(destination, posixpath.dirname(path)))
    target.write_text('<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex">'
                      f'<meta http-equiv="refresh" content="0;url={href}">'
                      f'<title>SDD</title><a href="{href}">SDD</a>', encoding="utf-8")


def compatibility(stage, outputs, chapters, aliases):
    """Keep inbound URLs out of navigation, search and the downloadable volume."""
    mapping = {name + ".html": dest for dest, names in aliases.items() for name in names}
    if not set(mapping.values()) <= set(chapters) or len(mapping) != sum(map(len, aliases.values())):
        raise ValueError("이전 주소의 연결 대상이나 중복을 확인하세요.")
    targets = set(chapters) | {"glossary.html", "component-index.html"}
    for path in outputs:
        if not path.endswith(".html") or path.startswith("book/") or (stage / path).exists():
            continue
        prefix = "en/" if path.startswith("en/") else ""
        name = posixpath.basename(path)
        dest = name if name in targets else mapping.get(name, "index.html")
        redirect(stage, path, prefix + dest)
    for prefix in ("", "en/"):
        for name in chapters:
            redirect(stage, "book/" + prefix + name, prefix + name)
        for source in (stage / prefix / "download").rglob("*"):
            if source.is_file():
                rel = source.relative_to(stage).as_posix()
                if rel.endswith(".html"):
                    redirect(stage, "book/" + rel, rel)
                else:
                    target = stage / "book" / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)


def primary_site(stage, cfg, site, spec, ko, en, commit, inputs, parent, edition, chapters, references=None):
    nav = primary_menu(edition, spec, chapters, commit)
    for name, expected in parent["outputs"].items():
        if digest(owned_path(site, name)) != expected:
            raise ValueError(f"기존 사이트 파일이 변경됐습니다. {name}")
    options = replace(cfg.site, mermaid_dir=str((site / "assets/mermaid").resolve()) if cfg.site.mermaid_dir else "")
    settings = SimpleNamespace(root=cfg.root, visuals=cfg.visuals, site=options)
    primary = SimpleNamespace(site=site, titles=spec["titles"], references=references or {},
                              source_url=options.source_url if references and options.source_link == "github" else "")
    build_pages(stage, settings, ko, en, commit, nav, primary=primary)
    build_downloads(stage, settings, ko, en, commit)
    compatibility(stage, parent["outputs"], chapters, spec["aliases"])
    book = stage / "book"
    manifest(book, dict(schema=1, **inputs, role="compatibility"),
             [p.relative_to(book).as_posix() for p in book.rglob("*") if p.is_file()])
    data = dict(schema=1, inputs=dict(design_book=inputs), source_commit=commit, human_review="pending")
    manifest(stage, data, [p.relative_to(stage).as_posix() for p in stage.rglob("*")
                           if p.is_file() and (book not in p.parents or p == book / MANIFEST)])


def assemble(stage, cfg, site, navigation, ko, en, commit, manuscript, *, origins=None, references=None,
             replan=None, concepts=None, stories=None):
    edition = reader_edition.load(cfg)
    chapters = [n.removesuffix(".md") + ".html" for n in ko]
    spec = yaml.safe_load(navigation.read_bytes())
    parent = read(site / MANIFEST)
    if parent["schema"] != 1:
        raise ValueError("Unsupported reader site")
    inputs = dict(source_commit=commit, navigation=digest(navigation), manuscript=manuscript)
    if origins is not None or replan is not None or concepts is not None:
        if spec.get("primary") is not True or references is None:
            raise ValueError("설계 근거 자료는 기본 설계서의 장별 참고 자료와 함께 지정하세요.")
        if origins is not None:
            inputs["origins"] = origins
        if replan is not None:
            inputs["replan"] = replan
        if concepts is not None:
            inputs["concepts"] = concepts
            if stories is not None:
                inputs["stories"] = stories
    elif references is not None:
        raise ValueError("설계 근거 자료의 입력 해시가 필요합니다.")
    if spec.get("primary") is True:
        return primary_site(stage, cfg, site, spec, ko, en, commit, inputs, parent, edition, chapters, references)
    legacy, pages = menu(edition, spec, chapters, commit)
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
    manifest(book, dict(schema=1, **inputs, human_review="pending"),
             [p.relative_to(book).as_posix() for p in book.rglob("*") if p.is_file()])
    parent["inputs"]["design_book"] = inputs
    manifest(stage, parent, [p.relative_to(stage).as_posix() for p in stage.rglob("*")
                             if p.is_file() and (book not in p.parents or p == book / MANIFEST)])


def publish_concepts(args, cfg, review):
    from .concept_volume import publication
    nav = args.concepts / "navigation.json"
    volume = args.concepts / "volume.json"
    stories = getattr(args, "stories", None)
    manuscript = (stories or args.concepts) / "book.md"
    tracked = (nav, volume, manuscript)
    if stories:
        tracked += (stories / "story.json",)
    before = [digest(p) for p in tracked]
    if stories:
        from .story_volume import run
        ko, refs = run(SimpleNamespace(**vars(args), verify=True), cfg, review)
    else:
        ko, refs = publication(args, cfg, review)
    en = translate_pages(ko, cfg, review, args.translations, caller, save, args.jobs, args.commit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        stage = Path(temp) / "site"
        assemble(stage, cfg, args.site, nav, ko, en, args.commit, before[2],
                 references=refs, concepts=before[1], stories=before[3] if stories else None)
        if before != [digest(p) for p in tracked]:
            raise ValueError("출판 중 재구성 판본이 변경됐습니다.")
        print(verify_site(stage))
        stage.rename(args.out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "review-config", "navigation", "site", "book", "translations", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--origins", type=Path, help="검토를 마친 설계 결정 원고와 origins.json이 있는 디렉터리")
    parser.add_argument("--replan", type=Path, help="재기획한 전권 원고와 검토 기록")
    parser.add_argument("--concepts", type=Path, help="반복 조사와 개념 목차의 전권 검토 기록")
    parser.add_argument("--stories", type=Path, help="개념 목차에 따라 재집필하고 검토한 전권 기록")
    parser.add_argument("--repo", type=Path, help="재기획 기록에 사용한 Git 저장소")
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    if args.stories and not args.concepts:
        parser.error("--stories에는 기준판 --concepts가 필요합니다.")
    if bool(args.replan or args.concepts) != bool(args.repo):
        parser.error("--replan 또는 --concepts와 --repo를 함께 지정하세요.")
    cfg, review = (load(p, require_explicit_cli=True) for p in (args.config, args.review_config))
    if (args.config.resolve() == args.review_config.resolve()
            or any(a.kind != "cli" for a in (cfg.agent, review.agent)) or cfg.site.require_approval):
        parser.error("독립 CLI 검토 설정과 자동 검토본의 게시 정책을 확인하세요.")
    if args.out.exists() or args.out.resolve().is_relative_to(args.site.resolve()):
        parser.error("기존 사이트 밖에 새 출력 경로를 지정하세요.")
    if any(args.translations.resolve().is_relative_to(root.resolve()) for root in (args.site, args.out)):
        parser.error("번역과 검토 기록은 공개 사이트 밖에 저장하세요.")
    if args.concepts:
        return publish_concepts(args, cfg, review)
    ko = articles(args.book, args.commit, cfg.visuals.max_nodes)
    origins = references = None
    if args.origins is not None:
        from .origin_volume import edition_identity, load_volume
        identity = edition_identity(args.commit, digest(args.book / "book.md"), cfg, review)
        if read(args.origins / "edition.json") != identity:
            raise ValueError("설계 결정 검토 시 사용한 원고·집필 규칙·제외 경로·설정을 확인하세요.")
        origins = digest(args.origins / "origins.json")
        options = {"by_section": True} if args.replan else {}
        ko, references = load_volume(args.origins, ko, args.commit, cfg.visuals.max_nodes, **options)
    navigation, replan = args.navigation, None
    manuscript = digest(args.book / "book.md")
    if args.replan:
        from .replan import publication
        replan = digest(args.replan / "replan.json")
        navigation = args.replan / "navigation.json"
        nav_hash = digest(navigation)
        ko, references = publication(args, cfg, review, ko, references)
    en = translate_pages(ko, cfg, review, args.translations, caller, save, args.jobs, args.commit)
    if args.replan and (digest(args.replan / "replan.json") != replan or digest(navigation) != nav_hash
                        or digest(args.book / "book.md") != manuscript):
        raise ValueError("번역 중 재기획 입력이 변경됐습니다.")
    if args.origins is not None and digest(args.origins / "origins.json") != origins:
        raise ValueError("번역 중 설계 결정 원고의 입력 기록이 변경됐습니다.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        stage = Path(temp) / "site"
        assemble(stage, cfg, args.site, navigation, ko, en, args.commit, manuscript,
                 origins=origins, references=references, replan=replan)
        print(verify_site(stage))
        stage.rename(args.out)


if __name__ == "__main__":
    main()
