"""Find discriminating tests and additional files using pinned compiler dependency lists."""
from pathlib import PurePosixPath
import re


def dependencies(snapshot, data):
    if data is None:
        return {}
    if data.get("source_commit") != snapshot["source_commit"]:
        raise ValueError("컴파일 의존성의 커밋이 다릅니다.")
    edges = data["dependencies"]
    files = snapshot["files"]
    if not isinstance(edges, dict) or not edges:
        raise ValueError("빈 컴파일 의존성입니다.")
    for unit, headers in edges.items():
        if unit not in files or not isinstance(headers, list) or not headers or any(
                not isinstance(p, str) or p not in files or p == unit for p in headers):
            raise ValueError("색인에 없는 컴파일 의존성입니다.")
    return edges


def witnesses(files, picks, edges):
    """Keep ties ambiguous. Never infer a call or an active runtime path."""
    extra = {}
    names = {PurePosixPath(p).stem for p in picks}
    terms = {s.split("::")[-1] for group in picks.values() for s in group}
    terms = sorted(s for s in terms if len(s) >= 5)

    def score(path):
        hits = {s.split("::")[-1] for s in files[path]["symbols"]}.intersection(terms)
        return 4 * (PurePosixPath(path).stem in names) + len(hits)

    def choose(candidates, kind):
        ranked = sorted(((score(p), p) for p in candidates if p not in picks and p not in extra),
                        reverse=True)
        if ranked and ranked[0][0] and (len(ranked) == 1 or ranked[0][0] > ranked[1][0]):
            extra[ranked[0][1]] = kind

    tests = [p for p, item in files.items() if re.search(r"(^|/)tests?/", p, re.I)
             and set(item["includes"]).intersection(picks)]
    choose(tests, "test")
    peers = set()
    for unit, headers in edges.items():
        if unit in picks:
            peers.update(headers)
        if set(headers).intersection(picks):
            peers.add(unit)
    choose(peers, "compiler")
    return {p: terms[:24] for p in extra}, extra
