"""Extend a chapter's pinned evidence without displacing earlier source windows."""
from functools import cache
import json

from ..cli_schema import validate_original
from .analysis import _record, corpus
from .explore import _PICK
from .followup import _rank, _sample, _SELECT, _unread


_SEP = "\n…\n"


def expand(repo, commit, files, sources, bounds, gap, budget, ask):
    """Return the expanded corpus and the exact delta for the research log."""
    if sources.keys() != bounds.keys() or not sources.keys() <= files.keys():
        raise ValueError("장별 소스 목록과 조사 범위 또는 색인이 다릅니다.")
    available = budget - sum(map(len, sources.values()))
    if available < 0:
        raise ValueError("기존 장별 발췌가 소스 한도를 넘습니다.")
    result = dict(sources)
    ranges = {path: [list(pair) for pair in items] for path, items in bounds.items()}
    report = dict(source_commit=commit, gap=gap, candidates=[], ranges={}, remaining="")

    @cache
    def read(path):
        return corpus(repo, commit, [path], "source")[path]

    def excerpt(path):
        text = read(path)
        return _SEP.join(text[a:b] for a, b in ranges[path])

    exhausted = set()
    for path, original in sources.items():
        text = read(path)
        unseen = list(_unread(text, bounds[path]))
        if not original or excerpt(path) != original:
            raise ValueError(f"기존 발췌가 지정한 커밋의 조사 범위와 다릅니다. {path}")
        if not any(text[a:b].strip() for a, b in unseen):
            exhausted.add(path)
    if available < 64:
        report["remaining"] = "추가 발췌를 담을 입력 한도가 부족합니다."
        return result, ranges, report

    seeds = [dict(evidence=[dict(file=path) for path in sources])]
    ranked = _rank(files, seeds, gap["terms"])
    candidates = [p for p in ranked if p not in exhausted][:24]
    report["candidates"] = candidates
    if not candidates:
        report["remaining"] = "추가로 확인할 소스 후보가 없습니다."
        return result, ranges, report
    rows = [dict(id=i, path=p, symbols=files[p]["symbols"][:12], partial=p in sources)
            for i, p in enumerate(candidates, 1)]
    schema = _record(picks={"type": "array", "items": _PICK, "maxItems": min(3, available // 64)})
    choice = ask(_SELECT + "\npartial이 참이면 앞서 읽은 구간 밖에서만 찾습니다.",
                 dict(gap=gap, candidates=rows), schema)
    validate_original(json.dumps(choice), schema)
    picks = choice["picks"]
    ids = [p["id"] for p in picks]
    if any(type(i) is not int or not 1 <= i <= len(rows) for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("추가 조사 파일 번호가 후보에 없거나 중복됩니다.")
    report["picks"] = picks
    for i, pick in enumerate(picks):
        path = candidates[pick["id"] - 1]
        limit = available // (len(picks) - i)
        if path in sources:
            limit -= len(_SEP)
        extra = _sample(read(path), bounds.get(path, []), pick["anchors"], limit)
        if extra:
            report["ranges"][path] = extra
            ranges[path] = sorted(ranges.get(path, []) + extra)
            result[path] = excerpt(path)
            available -= len(result[path]) - len(sources.get(path, ""))
    if available < 0:
        raise ValueError("추가 조사 결과가 소스 한도를 넘습니다.")
    if not report["ranges"]:
        report["remaining"] = "후보에서 추가로 읽을 구간을 선택하지 못했습니다."
    return result, ranges, report
