"""Bind a reviewed volume and its English edition to immutable article content."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re

from ..site_build import digest
from .architecture_view import render as overview
from .author import markdown
from .book_translation import translate, _assemble, _slots
from .book_view import render


def read(path):
    return json.loads(path.read_bytes())


def checked(folder, number, verdict):
    """Recover the material actually sent to the independent judge."""
    prefix = folder / "review" / f"{number:03}_study"
    if read(prefix.with_suffix(".response.md")) != verdict:
        raise ValueError(f"검토 기록이 응답과 다릅니다. {folder}")
    return json.loads(prefix.with_suffix(".md").read_text(encoding="utf-8").split("\n<!-- user -->\n", 1)[1])


def articles(base: Path, commit: str, limit: int) -> dict[str, str]:
    inputs, manifest = read(base / "inputs.json"), read(base / "book.json")
    outline, model = inputs["outline"], inputs["model"]
    if (not (commit == inputs["source_commit"] == manifest["source_commit"])
            or digest(base / "book.md") != manifest["sha256"]):
        raise ValueError("설계서 커밋과 본문 해시를 확인하세요.")
    folder = base / f"pass-{manifest['passes']}"
    verdict = read(folder / "review.json")
    review = checked(folder, 1, verdict)
    numbers = list(range(1, len(outline["chapters"]) + 1))
    public = {k: outline[k] for k in ("title", "premise", "deferred")}
    public["chapters"] = [dict(chapter=i, **{k: v for k, v in chapter.items() if k != "task"})
                          for i, chapter in enumerate(outline["chapters"], 1)]
    if (verdict["issues"] or sorted(c["chapter"] for c in verdict["coverage"]) != numbers
            or review["outline"] != public
            or review["architecture"] != model or review["principles"] != inputs["principles"]
            or review.get("edition") != read(base / "edition.json")
            or read(folder / "chapters.json")["accepted"] != manifest["chapters"]):
        raise ValueError("전권 검토와 설계서가 다릅니다.")
    body = {}
    for i in numbers:
        item = manifest["chapters"][str(i)]
        origin = item["origin"]
        if not re.fullmatch(rf"pass-[1-6]/chapter-{i:02}/[1-6]", origin):
            raise ValueError("장별 원고 위치가 올바르지 않습니다.")
        path = base / origin
        spec = read(path.parent / "inputs.json")
        grade = read(path / "evaluation.json")
        proof = read(path / "evidence.json")
        judgment = checked(path, 2, grade["evaluations"])
        article = markdown(read(path / "draft.json"), max_nodes=limit)
        answer = grade["answers"]["task_1"]
        reader = checked(path, 1, {k: v for k, v in answer.items() if k != "task"})
        if (not grade["passed"] or set(grade["evaluations"]) != {"task_1"}
                or grade["evaluations"]["task_1"]["outcome"] != "pass"
                or reader != dict(article=article, task=answer["task"])
                or judgment["answers"] != grade["answers"]
                or grade["answers"]["task_1"]["task"] != outline["chapters"][i-1]["task"]
                or judgment["article"] != article or (path / "article.md").read_bytes() != article.encode()
                or sha256(article.encode()).hexdigest() != item["sha256"]
                or not (proof["source_commit"] == spec["source_commit"] == spec["study"]["source_commit"] == commit)
                or proof["sha256"] != {k: sha256(v.encode()).hexdigest() for k, v in judgment["sources"].items()}):
            raise ValueError(f"{i}장 원고와 소스 대조 기록이 다릅니다.")
        body[i] = article
    if (review["articles"] != [dict(chapter=i, body=body[i]) for i in numbers]
            or (base / "book.md").read_bytes() not in (
                render(outline, model, body, limit).encode(),
                render(outline, model, body, limit, archived_numbers=True).encode())):
        raise ValueError("검토한 장과 발행할 장이 다릅니다.")
    intro = "# " + outline["title"] + "\n\n" + outline["premise"] + "\n\n" + overview(model, limit).split("\n\n", 1)[1]
    return {"index.md": intro, **{f"chapter-{i:02}.md": text for i, text in body.items()}}


def translate_pages(ko, cfg, review, out, caller, save, jobs, commit, *, concepts=False):
    """Reuse only reviewed translations of unchanged pages within this publication."""
    if not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", commit):
        raise ValueError("번역할 소스의 전체 커밋 해시가 필요합니다.")
    profiles = [vars(cfg.agent), vars(review.agent)]
    if concepts:
        profiles.append("concept-headings-v1")

    def page(name):
        text = ko[name]
        key = sha256(json.dumps([commit, profiles, text], sort_keys=True).encode()).hexdigest()
        root = out / Path(name).stem
        path = root / key
        # Only a successful run writes article.md. Preserve interrupted or rejected
        # rounds for diagnosis and start a separate attempt on the next invocation.
        attempt = 1
        while path.exists() and not (path / "article.md").is_file():
            attempt += 1
            path = root / f"{key}-{attempt}"
        if not path.exists():
            return translate(text, cfg, review, path, caller, save, rounds=5, concepts=concepts)
        folder = max((p for p in path.iterdir() if p.is_dir() and p.name.isdecimal()),
                     key=lambda p: int(p.name))
        verdict = read(folder / "review.json")
        english = (path / "article.md").read_text(encoding="utf-8")
        _, spans = _slots(text, cfg.visuals.max_nodes)
        if (verdict["issues"] or checked(folder, 1, verdict) != dict(original=text, translation=english)
                or _assemble(text, spans, read(folder / "translations.json")) != english):
            raise ValueError(f"영문판과 검토 기록이 다릅니다. {name}")
        return english

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        pages = dict(zip(ko, pool.map(page, ko), strict=True))
    if concepts:
        from .concept_titles import check_article
        titles = set()
        for text in pages.values():
            check_article(text, english=True, titles=titles)
    return pages
