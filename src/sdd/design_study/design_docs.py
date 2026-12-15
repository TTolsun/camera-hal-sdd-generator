"""Locate revision-pinned design rationale without consulting a working tree."""
from collections import defaultdict
from io import BytesIO
from pathlib import PurePosixPath
import re
import subprocess

from ..matching import match_any
from .analysis import _DOCS, _LIMIT


_EXTENSIONS = _DOCS | {".adr", ".asciidoc", ".markdown", ".mdx", ".org"}
_REASONS = re.compile(
    r"\b(?:rationale|alternatives?|trade[- ]?offs?|because|instead|rejected|constraints?|"
    r"consequences|drawbacks?|problems?|solutions?|prevents?|why|decisions?)\b|"
    r"설계 이유|대안|제약|단점|결정|때문", re.I)
_DESIGN = re.compile(r"(?:^|[/_.-])(?:design|architecture|adr|decisions?|rationale)(?:[/_.-]|$)", re.I)
_STOP = {"an", "and", "as", "at", "by", "for", "from", "in", "is", "of", "on", "or", "the", "to", "with"}


def _tokens(value):
    split = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", value)
    return {s.lower() for s in re.findall(r"[A-Za-z][A-Za-z0-9]+", value + " " + split)} - _STOP


def _rank(name, text, terms, stems):
    """Prefer passages explaining a relevant decision over repeated API names."""
    filename = _tokens(PurePosixPath(name).stem)
    title = filename | _tokens(text[:240])
    topic = terms | stems
    document = filename | _tokens(text)
    if not topic & document:
        return None
    base = (8 * bool(_DESIGN.search(name)) + 5 * len(terms & title)
            + 4 * len(stems & filename) + 2 * len(stems & title) + 3 * len(terms & document))
    best = None
    for start in range(0, len(text), 450):
        passage = text[start:start + 900]
        words = _tokens(passage)
        if not (words | title) & topic:
            continue
        reasons = list(_REASONS.finditer(passage))
        score = base + 4 * len(terms & words) + 2 * len(stems & words) + min(len(reasons), 5) * 3
        position = next((m.start() for m in re.finditer(r"[A-Za-z0-9]+", passage)
                         if _tokens(m[0]) & topic), 0)
        center = start + (reasons[0].start() if reasons else position)
        if best is None or score > best[0]:
            best = score, center
    return best


def discover(repo, commit, paths, terms, exclude, budget):
    """Return exact snippets and half-open Unicode offsets into the pinned UTF-8 blobs."""
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
        raise ValueError("Expected a full commit hash")
    if type(budget) is not int or budget < 0:
        raise ValueError("Invalid design document budget")

    def git(*args, data=None):
        return subprocess.run(["git", "--no-replace-objects", *args], cwd=repo, input=data,
                              check=True, capture_output=True).stdout

    if git("cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("Expected a commit object")
    keywords = _tokens(" ".join(terms))
    stems = _tokens(" ".join(PurePosixPath(path).stem for path in paths))
    skipped = defaultdict(list)
    report = dict(source_commit=commit, examined={}, ranges={}, skipped=skipped,
                  non_document_count=0, remaining={})
    ranked = []

    def scan(batch):
        stream = BytesIO(git("cat-file", "--batch", data=b"".join(oid + b"\n" for _, oid, _ in batch)))
        for name, oid, size in batch:
            if stream.readline().split() != [oid, b"blob", str(size).encode()]:
                raise ValueError(f"Unexpected Git object for {name}")
            blob = stream.read(size)
            if stream.read(1) != b"\n":
                raise ValueError(f"Incomplete Git object for {name}")
            try:
                text = blob.decode("utf-8")
            except UnicodeDecodeError:
                skipped["encoding"].append(name)
                continue
            if "\0" in text or not text.strip():
                skipped["binary_or_empty"].append(name)
                continue
            report["examined"][name] = len(text)
            score = _rank(name, text, keywords, stems)
            if score is None:
                skipped["unrelated"].append(name)
                continue
            ranked.append((-score[0], name, score[1], oid))

    batch, total = [], 0
    for entry in git("ls-tree", "-rlz", commit).split(b"\0")[:-1]:
        meta, raw = entry.split(b"\t", 1)
        mode, kind, oid, size = meta.split()
        name = raw.decode("utf-8")
        path = PurePosixPath(name)
        if path.suffix.lower() not in _EXTENSIONS and path.name.lower() not in {"readme", "design", "architecture"}:
            report["non_document_count"] += 1
        elif mode not in (b"100644", b"100755") or kind != b"blob":
            skipped["nonregular"].append(name)
        elif re.search(r"[\\:\x00-\x1f]", name) or match_any(name, exclude):
            skipped["excluded"].append(name)
        elif int(size) > _LIMIT * 4:
            skipped["large"].append(name)
        else:
            batch.append((name, oid, int(size)))
            total += int(size)
            if total >= 4_000_000 or len(batch) >= 256:
                scan(batch)
                batch, total = [], 0
    if batch:
        scan(batch)

    excerpts = {}
    for _, name, center, oid in sorted(ranked):
        if not budget:
            skipped["budget"].append(name)
            continue
        text = git("cat-file", "blob", oid.decode("ascii")).decode("utf-8")
        width = min(budget, len(text))
        start = max(0, min(center - width // 3, len(text) - width))
        end = start + width
        key = "design/" + name
        excerpts[key] = text[start:end]
        report["ranges"][key] = [[start, end]]
        report["remaining"][key] = [[a, b] for a, b in [(0, start), (end, len(text))] if a < b]
        budget -= width
    return excerpts, report
