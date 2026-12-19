"""Bind book chapters to the final independently reviewed discovery outputs."""
from collections import Counter
import json
from pathlib import Path
import re

from ..matching import match_any
from . import architecture, outline
from .architecture_view import context, render


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _review(root, prefix):
    rounds = [p for p in root.glob(prefix + "-*") if p.is_dir()]
    last = max(rounds, key=lambda p: int(p.name.split("-")[-1]))
    verdict = _read(last / "review.json")
    archive = last / "review"
    if (verdict["issues"] != [] or not verdict["rationale"].strip()
            or verdict != _read(archive / "001_study.response.md")):
        raise ValueError(f"최종 검토를 통과하지 못했습니다. {last}")
    prompt = (archive / "001_study.md").read_text(encoding="utf-8")
    return last, json.loads(prompt.split("\n<!-- user -->\n", 1)[1])


def _origins(directory, data):
    passes = Counter()
    followups = {}
    for i, finding in enumerate(data["findings"], 1):
        step = finding["step"]
        passes[step] += 1
        if finding["added"]:
            followups[i] = _read(directory / "integration" / f"pass-{step}" / f"result-{passes[step]}.json")
    groups = {}
    origins = []
    for i, concept in enumerate(data["concepts"], 1):
        if "group" in concept:
            group = concept["group"]
            if group not in groups:
                groups[group] = _read(directory / f"group-{group}" / "ranges.json")
            origins.append(groups[group])
        else:
            index = concept["followup"]
            result = followups[index]
            if (i not in data["findings"][index - 1]["added"] or
                    concept not in [dict(c, followup=index) for c in result["concepts"]]):
                raise ValueError("후속 조사와 개념의 출처가 다릅니다.")
            origins.append(result["ranges"])
    return origins


def _chapter(spec, commit, chapter, model, concepts, origins, cfg):
    ids = chapter["concepts"]
    expected = dict(source_commit=commit, goal=chapter["title"] + " " + chapter["goal"],
                    tasks=[chapter["task"]], architecture=context(model, ids))
    anchors, positions = spec["anchors"], spec["positions"]
    expected.update(files=list(anchors), anchors=anchors, positions=positions)
    if spec != expected or positions.keys() != anchors.keys() or not anchors:
        raise ValueError("장별 입력이 검토한 목차나 아키텍처와 다릅니다.")
    pairs = {}
    for path, quotes in anchors.items():
        if (match_any(path, cfg.exclude) or not isinstance(quotes, list) or not quotes
                or not isinstance(positions[path], list)):
            raise ValueError("장별 소스 목록을 확인하세요.")
        items = list(zip(quotes, positions[path], strict=True))
        if len(set(items)) != len(items) or any(type(pos) is not int or pos < 0 for _, pos in items):
            raise ValueError("장별 인용 위치가 올바르지 않습니다.")
        pairs[path] = items
    used = {}
    for n in ids:
        for item in concepts[n - 1]["evidence"]:
            path, quote = item["file"], item["quote"]
            bounds = origins[n - 1][path]
            match = next((p for p in pairs[path] if p[0] == quote and any(
                a <= p[1] and p[1] + len(quote) <= b for a, b in bounds)), None)
            if not match:
                raise ValueError("원래 조사 범위에 장별 인용이 없습니다.")
            if match not in used.setdefault(path, []):
                used[path].append(match)
    if pairs != used or list(used) != spec["files"]:
        raise ValueError("조사한 개념과 장별 인용 목록이 다릅니다.")


def load_plan(directory: Path, commit: str, cfg) -> tuple[dict, dict, list[dict], list[dict]]:
    try:
        inputs = _read(directory / "inputs.json")
        data = _read(directory / "architecture.json")
        inventory = _read(directory / "inventory.json")
        if (not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", commit) or
                any(d["source_commit"] != commit for d in (inputs, data, inventory)) or
                inputs["exclude"] != cfg.exclude or data["schema"] != 1):
            raise ValueError("검토한 소스 커밋과 설정을 확인하세요.")
        model, concepts = data["model"], data["concepts"]
        architecture._validate(model, len(concepts))
        _, checked = _review(directory / "integration", "check")
        folder, planned = _review(directory, "plan")
        book = _read(folder / "outline.json")
        outline._validate(book, len(concepts))
        if (checked["model"] != model or checked["concepts"] != concepts
                or checked["findings"] != data["findings"]
                or checked["article"] != render(model, cfg.visuals.max_nodes)
                or planned != dict(outline=book, concepts=concepts, architecture=model)
                or (directory / "outline.md").read_text(encoding="utf-8") not in (
                    outline.markdown(book), outline._render(book, archived_numbers=True))):
            raise ValueError("검토한 목차와 아키텍처가 현재 입력과 다릅니다.")
        origins = _origins(directory, data)
        paths = [directory / f"chapter-{i:02}.json" for i in range(1, len(book["chapters"]) + 1)]
        if set(paths) != set(directory.glob("chapter-*.json")):
            raise ValueError("목차와 장별 파일 수 또는 번호가 다릅니다.")
        specs = [_read(path) for path in paths]
        for spec, chapter in zip(specs, book["chapters"], strict=True):
            _chapter(spec, commit, chapter, model, concepts, origins, cfg)
        fields = ("name", "principle", "example", "limit")
        principles = [dict(id=i, **{k: c[k] for k in fields}) for i, c in enumerate(concepts, 1)]
        return book, model, specs, principles
    except (OSError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError(f"검토한 설계서 입력을 확인하세요. {exc}") from exc
