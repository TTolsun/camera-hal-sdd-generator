"""Find historically documented decisions without reading unpinned refs or worktrees."""
from pathlib import PurePosixPath
import re
import subprocess

from .analysis import _code
from .design_docs import _EXTENSIONS
from .evidence_filter import skip_path, skip_text


_LIMIT = 4096
_HASH = re.compile(r"[a-f0-9]{40}(?:[a-f0-9]{24})?")
_REASON = re.compile(
    r"\b(?:instead|rather than|otherwise|because|alternative|trade-?off|avoid|"
    r"prevent|cannot|can't|undesirable|drawback|however|problem|in order to|"
    r"previously|limitation|race|deadlock|workaround|no longer|would require)\b", re.I)
_COSMETIC = re.compile(r"\b(?:typos?|formatting|spelling|whitespace|indentation|copyright|cosmetic)\b", re.I)
_TRAILER = re.compile(r"^(?:[\w-]+-by|co-authored-by|cc|fixes|link|bug|change-id|"
                      r"message-id|references|base-commit|reported-and-tested-by):", re.I)


def _clean(raw):
    lines = raw.decode("utf-8", "replace").strip().splitlines()
    for i, line in enumerate(lines):
        if i and _TRAILER.match(line.strip()):
            lines = lines[:i]
            break
    return re.sub(r"<?[^\s<>@]+@[^\s<>@]+>?", "[email]", "\n".join(lines)).strip()


def _score(message, terms):
    subject, _, body = message.partition("\n")
    lower = message.casefold()
    hits = sum(1 + 2 * (term in subject.casefold()) for term in terms if term in lower)
    return (min(18, 2 * hits) + min(4, len(set(_REASON.findall(body)))) * 3
            + min(3, len(body) // 140) - 24 * bool(_COSMETIC.search(subject)))


def discover(repo, commit, paths, terms, exclude, budget, *, previous=()):
    """Return historical messages and line counts, never evidence of present behavior."""
    if (not isinstance(commit, str) or not _HASH.fullmatch(commit)
            or type(budget) is not int or budget < 0):
        raise ValueError("Expected a full revision and a nonnegative character budget")

    def git(*args):
        result = subprocess.run(["git", "--no-replace-objects", "--literal-pathspecs", *args],
                                cwd=repo, capture_output=True, timeout=90)
        if result.returncode:
            raise ValueError(result.stderr.decode("utf-8", "replace"))
        return result.stdout

    if git("cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("Expected a commit")
    shallow = git("rev-parse", "--is-shallow-repository").strip() == b"true"
    eligible, skipped = [], {}
    for name in paths:
        if not isinstance(name, str) or re.search(r"[\\:\x00-\x1f]", name):
            raise ValueError("Invalid history path")
        path = PurePosixPath(name)
        if not path.parts or path.is_absolute() or ".." in path.parts or str(path) != name:
            raise ValueError("Invalid history path")
        if reason := skip_path(path, exclude):
            skipped[name] = reason
        elif not _code(path) and path.suffix.lower() not in _EXTENSIONS:
            skipped[name] = "unsupported"
        elif name not in eligible:
            eligible.append(name)
    report = dict(source_commit=commit, shallow=shallow, paths=[], examined=[], selected=[],
                  skipped=skipped, remaining="Merges, earlier names and paths outside the selection were not searched.")
    if shallow:
        report["remaining"] += " Shallow boundaries and older history are unavailable."
    if not eligible or budget == 0:
        report["remaining"] += " No eligible paths or no budget."
        return {}, report
    tree = git("ls-tree", "-z", commit, "--", *eligible)
    regular = {entry.split(b"\t", 1)[1].decode() for entry in tree.split(b"\0")
               if entry.startswith((b"100644 blob ", b"100755 blob "))}
    for name in eligible:
        if name in regular:
            report["paths"].append(name)
        else:
            skipped[name] = "absent or not a regular file"
    if not report["paths"]:
        return {}, report

    # NUL-separated records keep multiline messages and unusual filenames distinct.
    # Disable rename inference: an excluded predecessor must not enter a summary.
    raw = git("log", "--full-history", "--no-merges", "--no-show-signature", "--no-notes",
              "--no-ext-diff", "--no-textconv", "--no-renames", "--numstat", "-z",
              "--format=%H%x00%B", "--encoding=UTF-8", f"--max-count={_LIMIT + 1}",
              *(["--min-parents=1"] if shallow else ["--root"]), commit, "--", *report["paths"])
    keys = {t.strip().casefold() for t in terms if t.strip()}
    tokens = raw.split(b"\0")[:-1]
    candidates = []
    i = 0
    while i < len(tokens):
        if len(report["examined"]) == _LIMIT:
            report["remaining"] += f" Only the first {_LIMIT} matching commits were scanned."
            break
        sha = tokens[i].decode("ascii")
        if not _HASH.fullmatch(sha) or i + 1 >= len(tokens):
            raise ValueError("Malformed history record")
        message = tokens[i + 1]
        report["examined"].append(sha)
        i += 2
        changes = []
        while i < len(tokens) and b"\t" in tokens[i]:
            plus, minus, name = tokens[i].decode().lstrip("\n").split("\t", 2)
            if name in regular and plus.isdecimal() and minus.isdecimal():
                changes.append(f"{name} +{plus} -{minus}")
            i += 1
        # Check before removing trailers and email addresses: either operation
        # can hide part of a credential marker in the original message.
        if reason := skip_text(message.decode("utf-8", "replace")):
            skipped["history/" + sha] = reason
            continue
        message = _clean(message)
        if message and changes:
            candidates.append((_score(message, keys), sha, message, changes))

    excerpts = {}
    for score, sha, message, changes in sorted(candidates, key=lambda row: -row[0]):
        if "history/" + sha in previous:
            skipped["history/" + sha] = "previously selected"
            continue
        if score < 0 or budget < 100:
            break
        summary = "\n".join(changes[:4]) + "\n\n"
        limit = min(2400, budget - len(summary))
        if limit < 80:
            continue
        text = summary + (message if len(message) <= limit else message[:limit - 2] + "\n…")
        excerpts["history/" + sha] = text
        budget -= len(text)
        report["selected"].append(dict(commit=sha, changes=changes[:4], score=score,
                                       truncated=len(message) > limit or len(changes) > 4))
    report["remaining"] += " Only selected messages and path-limited change counts are included, not full patches."
    return excerpts, report
