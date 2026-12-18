"""Project one reviewed answer into a reading path, text and source anchors."""
import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from . import export_site as site
from .design_study.publish_book import manifest
from .site_build import verify_site
from .source_links import source_link_template


def plain(value):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError("한 줄 평문이 필요합니다.")
    return re.sub(r"[^\w .,()가-힣]", lambda m: f"&#{ord(m[0])};", value)


def project(answer, links, limit):
    steps = answer["steps"]
    if not 1 <= len(steps) <= limit:
        raise ValueError(f"그림 노드 수 {len(steps)}개, 허용 1~{limit}개")
    body = [plain(answer["summary"]), "## 확인 순서"]
    graph = ["flowchart TD"]
    for i, step in enumerate(steps, 1):
        label = step["label"]
        if not re.fullmatch(r"[\w ]{1,60}", label) or not label.strip():
            raise ValueError("그림 이름은 짧은 단어로 적으세요.")
        graph.append(f'  S{i}["{i}. {label}"]')
        if i > 1:
            graph.append(f"  S{i-1} --> S{i}")
        if not step["refs"] or any(ref not in links for ref in step["refs"]):
            raise ValueError("확인하지 않은 근거입니다.")
        body.extend([f"## {i}. {label}", plain(step["text"]),
                     " · ".join(links[ref] for ref in step["refs"])])
    diagram = "\n".join(graph)
    body.insert(2, "```mermaid\n" + diagram + "\n```")
    body.extend(["## 이 근거로 확인할 수 없는 범위", plain(answer["limit"])])
    return "\n\n".join(body), diagram


def render(cfg, answer, evidence, commit, target, mermaid):
    """Caller supplies commit-checked windows. Always build into a new directory."""
    if not re.fullmatch("[a-f0-9]{40}", commit):
        raise ValueError("전체 소스 커밋이 필요합니다.")
    links = {}
    for ref in evidence:
        match = re.fullmatch(r"([\w./-]+)#L([1-9]\d*)-L([1-9]\d*)", ref)
        if not match or ".." in ref or int(match[2]) > int(match[3]):
            raise ValueError(ref)
        url = source_link_template(cfg.site).format(url=cfg.site.source_url, commit=commit,
                                                    file=match[1], line=int(match[2]))
        links[ref] = f"[{ref}]({url})" if cfg.site.source_url else f"`{ref}`"
    title = answer["title"]
    if not re.fullmatch(r"[\w .()-]{1,120}", title):
        raise ValueError("잘못된 제목")
    body, diagram = project(answer, links, cfg.visuals.max_nodes)
    target = Path(target).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent) as tmp:
        work = Path(tmp)
        stage = work / "site"
        # The standalone note has no cross-document consistency report.
        cfg = replace(cfg, sdd_dir=work, paths={})
        rel = "index.md"
        (work / rel).write_text(f"# {title}\n\n{body}\n", encoding="utf8", newline="\n")
        content, toc, headings = site._render(body, rel, {rel}, None, "", commit)
        pages = {rel: (title, dict(source_commit=commit, generation_method="case-note",
                                   status="needs-review"), content, toc)}
        assets, terms = site._write_assets(cfg, stage, str(Path(mermaid).resolve()), {},
                                           site.glossary.Glossary([], set(), False))
        site._write_pages(cfg, stage, [("설계 질문", title, rel)], {}, pages, {}, {"pages": {}},
                          {rel: diagram}, f"assets/mermaid/{site.MERMAID_ENTRY}",
                          title=cfg.site.title, asset_version=assets, terms_version=terms)
        search = [{"title": title, "page": title, "url": "index.html"}]
        search.extend(site._heading_search(headings, title, rel))
        site._write_search(stage, pages, search, [])
        inputs = {k: hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()
                  for k, v in dict(answer=answer, evidence=evidence).items()}
        manifest(stage, dict(schema=1, source_commit=commit, inputs=inputs, human_review="pending"),
                 [p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file()])
        result = verify_site(stage)
        stage.rename(target)
        return result
