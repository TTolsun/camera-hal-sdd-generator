"""Find C/C++ implementation evidence at immutable revisions, without a build tree."""
from functools import lru_cache
from pathlib import PurePosixPath
import re
import subprocess

from . import source_git


_EXTENSIONS = ("c", "cc", "cpp", "cxx", "h", "hpp", "hxx", "hh")
_CALL = re.compile(r"\b([a-zA-Z_]\w*)\s*\(", re.ASCII)
_KEYWORDS = {"if", "for", "while", "return", "switch", "catch", "sizeof", "alignof", "decltype"}
# Only consider complete definitions. These are candidate witnesses, not a
# claim of overload resolution or of a particular preprocessor configuration.
_DEF = re.compile(
    r"^(?![ \t/#])[^;{}\n()]*?\b([A-Za-z_]\w*)\s*\([^;{}]*?\)"
    r"[ \t]*(?:const[ \t]*)?(?:noexcept[ \t]*)?(?:\n[ \t]*)?\{(?:[^{}\n]*\}|.*?^\})", re.M | re.S)
_PATH = re.compile(r"^\+\+\+ b/(.+)$", re.M)


def _lookup(repo, rev, names):
    alternatives = "|".join(sorted(names))
    pattern = (r"^([[:space:]]*#[[:space:]]*define[[:space:]]+|"
               r"[^[:space:]/#].*[^[:alnum:]_])(" + alternatives + r")[[:space:]]*\(")
    result = subprocess.run(
        ["git", "grep", "--no-textconv", "--no-color", "-I", "-z", "-E", pattern, rev,
         "--", *("*." + ext for ext in _EXTENSIONS)],
        cwd=repo, capture_output=True, encoding="utf8", errors="replace")
    if result.returncode not in (0, 1):
        raise ValueError(f"Source lookup failed: {result.stderr}")
    paths = {name: set() for name in names}
    for line in result.stdout.splitlines():
        path, _, code = line.partition("\0")
        if re.match(r"^(return|throw|co_return)\b", code):
            continue
        for name in names.intersection(_CALL.findall(code)):
            paths[name].add(path.removeprefix(rev + ":"))
    # Do not select one of several similarly named methods by file order.
    return {name: next(iter(files)) if len(files) == 1 else None for name, files in paths.items()}


def _macro_context(repo, rev, path, text, name, load):
    # Include adjacent helper macros and specializations, plus matching
    # implementations in the companion translation unit (e.g. RAII guards).
    for match in re.finditer(r"^[ \t]*#\s*define\s+" + name + r"\(", text, re.M):
        if match.start() > 0 and len(text) > 6000:
            begin = text.rfind("\n", 0, max(0, match.start() - 3500)) + 1
            stop = text.find("\n", match.end() + 1000)
            block = text[begin:stop if stop >= 0 else None]
        else:
            block = text
        yield path, name, block
        stem = PurePosixPath(path).stem
        if PurePosixPath(path).suffix not in (".h", ".hpp", ".hh", ".hxx"):
            break
        matches = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", "-z", rev], cwd=repo, encoding="utf8", errors="replace")
        for other in matches.split("\0"):
            if not other.endswith(tuple(stem + "." + ext for ext in _EXTENSIONS[:4])):
                continue
            if PurePosixPath(other).stem != stem:
                continue
            impl = load(rev, other)
            for m in _DEF.finditer(impl):
                if m[1] in block:
                    yield other, m[1], m[0]
            for doc in re.finditer(r"/\*\*(?:(?!\*/).)*\*/", impl, re.S):
                if name + "(" in doc[0] and len(doc[0]) <= 1600:
                    yield other, name, doc[0]
        break


def related(repo, base, head, delta, limit=18000):
    """Prefer direct calls and enclosing return paths. Keep unresolved names explicit."""
    @lru_cache(None)
    def load(rev, path):
        return source_git.file_at(repo, rev, path) or ""

    changed, names = {}, set()
    for patch in re.split(r"(?m)(?=^diff --git )", delta):
        path = _PATH.search(patch)
        if not path or not path[1].endswith(tuple("." + x for x in _EXTENSIONS)):
            continue
        changed[path[1]] = patch
        for line in re.findall(r"^[+-](?!\+\+ |-- )(.+)$", patch, re.M):
            names.update(_CALL.findall(line.partition("//")[0]))
    names -= _KEYWORDS
    if not changed:
        return []
    # Bound discovery work, never clip code to make it fit. Pinned project
    # windows are separate and always mandatory.
    ordered = sorted(names, key=lambda n: (-len(n), n))
    wanted = set(ordered[:48])
    items, resolved = {}, {}
    for side, rev in (("before", base), ("after", head)):
        paths = _lookup(repo, rev, wanted) if wanted else {}
        candidates = sorted({path for path in paths.values() if path})
        for path in dict.fromkeys([*changed, *candidates[:24]]):
            text = load(rev, path)
            if not text:
                continue

            def add(rank, file, symbol, body, witness=False):
                if len(body) > 7000:
                    return
                key = (file, symbol, body)
                if key not in items:
                    items[key] = dict(file=file, symbol=symbol, code=body, revisions=[], rank=rank, witness=[])
                if witness:
                    items[key]["witness"].append(side)
                if side not in items[key]["revisions"]:
                    items[key]["revisions"].append(side)

            for name in sorted(wanted):
                if not name.isupper() or name not in text or paths.get(name) != path:
                    continue
                for file, symbol, code in _macro_context(repo, rev, path, text, name, load):
                    add(1 if "::~" in code or file == path else 3, file, symbol, code,
                        witness=file == path)
            coordinates = re.findall(r"^@@ -(\d+)(?:,\d+)? \+(\d+)", changed.get(path, ""), re.M)
            points = [int(pair[int(side == "after")]) for pair in coordinates]
            definitions = list(_DEF.finditer(text))
            unique = {name for name in wanted if sum(m[1] == name for m in definitions) == 1}
            for match in definitions:
                symbol = match[1]
                if symbol in unique and paths.get(symbol) == path:
                    add(0, path, symbol, match[0], witness=True)
                elif points:
                    start = 1 + text.count("\n", 0, match.start())
                    if any(start <= line <= start + match[0].count("\n") for line in points):
                        add(1 if side == "after" else 2, path, symbol, match[0])
        resolved[side] = set()
    result = []
    for row in sorted(items.values(), key=lambda r: r["rank"]):
        row.pop("rank")
        if len(row["code"]) > limit:
            continue
        limit -= len(row["code"])
        result.append(row)
        for side in row.pop("witness"):
            resolved[side].add(row["symbol"])
    if names:
        result.append(dict(unresolved={k: sorted(names - v) for k, v in resolved.items()}))
    return result
