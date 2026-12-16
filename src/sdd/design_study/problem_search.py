"""Find complementary evidence windows for one design question in a fixed Git tree."""
from collections import defaultdict
from io import BytesIO
from pathlib import PurePosixPath
import re
import subprocess

from ..matching import match_any
from .analysis import _CODE
from .design_docs import _DESIGN, _EXTENSIONS, _REASONS, _tokens
from .followup import _unread


_SEP = "\n…\n"
_SENSITIVE = re.compile(
    r"(?:^|[/_.-])(?:secrets?|credentials?|passwords?|tokens?|private[-_]?keys?|"
    r"auth|kubeconfig|env|settings|deploy(?:ment)?|vault)(?:[/_.-]|$)|"
    r"(?:^|[/_.-])(?:local|config|private|production)(?:[_.-][^/]*)?\.ya?ml$", re.I)
_CREDENTIAL = re.compile(
    r"-----BEGIN [\w ]*PRIVATE KEY-----|(?:password|passwd|secret|api[_-]?key|access[_-]?token|"
    r"private[_-]?key|authorization|client[_-]?secret|token|access[_-]?key)['\"]?\s*[:=]|"
    r"://[^\s/@]+:[^\s/@]+@", re.I)
_SCHEMA = re.compile(
    r"(?mi)^\s*(?:openapi|swagger|definitions|schemas?|messages?|properties|controls?|"
    r"enums?|interfaces?|commands?|parameters?|fields?|methods?|tags?|types?)\s*:")
_TEST = re.compile(r"(?:^|[/_.-])(?:tests?|unittests?|testing|specs?)(?:[/_.-]|$)", re.I)


def _kind(path):
    suffix = path.suffix.lower()
    if suffix in _EXTENSIONS or path.name.lower() in ("readme", "design", "architecture"):
        return "document"
    if suffix in {".yaml", ".yml", ".proto", ".aidl", ".idl"}:
        return "api"
    if suffix in _CODE | {".rs", ".py", ".java", ".kt", ".mm"}:
        if _TEST.search(str(path)):
            return "test"
        return "header" if suffix.startswith(".h") else "implementation"
    return None


def _batches(git, commit, exclude, skipped):
    batch, total = [], 0
    for entry in git("ls-tree", "-rlz", "--full-tree", commit).split(b"\0")[:-1]:
        meta, raw = entry.split(b"\t", 1)
        mode, kind, oid, size = meta.split()
        try:
            name = raw.decode()
        except UnicodeDecodeError:
            skipped["path_encoding"].append(raw.decode(errors="backslashreplace"))
            continue
        path = PurePosixPath(name)
        role = _kind(path)
        if mode not in (b"100644", b"100755") or kind != b"blob":
            skipped["nonregular"].append(name)
        elif (re.search(r"[\\:\x00-\x1f]", name) or any(part.startswith(".") for part in path.parts)
              or match_any(name, exclude)):
            skipped["excluded"].append(name)
        elif not role:
            skipped["unsupported"].append(name)
        elif _SENSITIVE.search(name):
            skipped["sensitive"].append(name)
        elif int(size) > 2_000_000:
            skipped["large"].append(name)
        else:
            batch.append((name, oid, int(size), role))
            total += int(size)
            if total >= 4_000_000 or len(batch) >= 256:
                yield batch
                batch, total = [], 0
    if batch:
        yield batch


def _blobs(git, batch):
    payload = b"".join(row[1] + b"\n" for row in batch)
    stream = BytesIO(git("cat-file", "--batch", data=payload))
    for name, oid, size, role in batch:
        if stream.readline().split() != [oid, b"blob", str(size).encode()]:
            raise ValueError(f"Unexpected Git object for {name}")
        raw = stream.read(size)
        if stream.read(1) != b"\n":
            raise ValueError(f"Incomplete Git object for {name}")
        yield name, role, raw


def _windows(name, role, text, seen, terms, words, width):
    # Exact symbols and phrases outweigh individual words from camelCase identifiers.
    stem = _tokens(PurePosixPath(name).stem)
    base = 3 * len(stem & words) + 5 * bool(_DESIGN.search(name))
    for lo, hi in _unread(text, seen):
        for start in range(lo, hi, max(1, width // 2)):
            end = min(hi, start + width)
            passage = text[start:end]
            folded = passage.lower()
            tokens = set(re.findall(r"[a-z0-9]+|[가-힣]+", folded))
            exact = [term for term in terms if term in (folded if len(term) > 3 else tokens)]
            matches = tokens & words
            if exact or (len(matches) >= 2 and role != "test"):
                score = base + 9 * len(exact) + 3 * len(matches)
                if role == "document":
                    score += 2 * min(4, len(_REASONS.findall(passage)))
                anchor = max(exact or matches, key=lambda t: (len(t), t))
                focus = start + folded.index(anchor)
                yield -score, name, start, end, focus
            if end == hi:
                break


def scan(repo, commit, exclude, terms, *, budget=40000, prior=None, anchor=None):
    """Return only new windows. Ranges are half-open character offsets in the original blobs."""
    if (not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit)
            or type(budget) is not int or budget < 0):
        raise ValueError("Expected a full commit hash and nonnegative character budget")
    if not isinstance(terms, list) or not terms or any(not isinstance(t, str) or not t.strip() for t in terms):
        raise ValueError("Expected nonempty search terms")
    if prior is not None and (not isinstance(prior, dict) or prior.get("source_commit") != commit
                              or not isinstance(prior.get("ranges"), dict)):
        raise ValueError("Prior evidence must refer to the same commit")
    previous = prior.get("seen", prior["ranges"]) if prior else {}

    def git(*args, data=None):
        return subprocess.run(["git", "--no-replace-objects", "--literal-pathspecs", *args],
                              cwd=repo, input=data, check=True, capture_output=True).stdout

    if git("cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("Expected a commit object")
    keywords = sorted({term.strip().lower() for term in terms})
    words = _tokens(" ".join(keywords))
    skipped = defaultdict(list)
    examined, files, ranked = {}, {}, []
    width = min(2600, max(256, budget // 5))
    for batch in _batches(git, commit, exclude, skipped):
        for entry, (name, role, raw) in zip(batch, _blobs(git, batch), strict=True):
            try:
                text = raw.decode()
            except UnicodeDecodeError:
                skipped["encoding"].append(name)
                continue
            if not text.strip() or re.search(r"[\x00-\x08\x0e-\x1f\x7f]", text):
                skipped["binary_or_empty"].append(name)
            elif _CREDENTIAL.search(text):
                skipped["sensitive"].append(name)
            elif name.lower().endswith((".yaml", ".yml")) and not _SCHEMA.search(text):
                skipped["non_api_yaml"].append(name)
            else:
                examined[name] = len(text)
                if (name == anchor and role == "document" and name not in previous
                        and len(text) <= budget // 2):
                    # Keep the original problem, rejected options and outcome together.
                    rows = [(-100000, name, 0, len(text), 0)]
                else:
                    rows = list(_windows(name, role, text, previous.get(name, []), keywords, words, width))
                if rows:
                    files[name] = entry
                    ranked.extend(rows)
                else:
                    skipped["no_new_match"].append(name)

    # Give distinct kinds of evidence a first pass, then rank additional windows globally.
    ranked.sort()
    leaders = {}
    for row in ranked:
        leaders.setdefault(files[row[1]][3], row)
    ranges = {}
    left = budget
    for _, name, start, end, focus in [*leaders.values(), *ranked]:
        if left <= 0:
            break
        pairs = ranges.get(name, [])
        if any(start < b and end > a for a, b in pairs):
            continue
        cost = len(_SEP) if pairs else 0
        available = left - cost
        if available <= 0:
            continue
        if end - start > available:
            start = max(start, min(focus - available // 3, end - available))
            end = start + available
        ranges.setdefault(name, []).append([start, end])
        left -= end - start + cost
    records, seen, remaining = {}, dict(previous), {}
    for name, _, raw in _blobs(git, [files[name] for name in ranges]):
        text = raw.decode()
        # Consecutive hits contain no omitted text and may support a single quote.
        merged = []
        for start, end in sorted(ranges[name]):
            if merged and merged[-1][1] == start:
                merged[-1][1] = end
            else:
                merged.append([start, end])
        ranges[name] = merged
        records[name] = _SEP.join(text[a:b] for a, b in ranges[name])
        seen[name] = sorted([*previous.get(name, []), *ranges[name]])
        remaining[name] = [list(pair) for pair in _unread(text, seen[name])]
    skipped["budget"] = sorted(files.keys() - ranges.keys())
    return records, dict(source_commit=commit, terms=terms, examined=examined, skipped=dict(skipped),
                         ranges=ranges, seen=seen, remaining=remaining,
                         roles={name: files[name][3] for name in ranges})
