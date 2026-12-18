"""Lexical discovery hints at one Git revision, independent of the working tree."""

from collections import defaultdict
from io import BytesIO
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess

from ..matching import match_any
from .analysis import _LIMIT, _code


_INCLUDE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*(?:"([^"\n]+)"|<([^>\n]+)>)', re.M)
_SYMBOL = re.compile(
    r"^[ \t]*(?:class|struct|interface|parcelable|enum(?:[ \t]+class)?)[ \t]+(\w+)"
    r"|^[ \t]*(?:[\w:<>,*&]+[ \t]+)*(\w+::~?\w+)[ \t]*\(", re.M)
_COMMENT = re.compile(r'//[^\n]*|/\*.*?\*/', re.S)


def _includes(files):
    """Prefer the quoted local file. Ignore ambiguous search paths."""
    suffixes = {}
    for name in files:
        parts = name.split("/")
        for start in range(len(parts)):
            key = "/".join(parts[start:])
            suffixes[key] = None if key in suffixes else name
    for name, meta in files.items():
        targets = []
        for quoted, angle in meta["includes"]:
            header = quoted or angle
            if header.startswith("/") or "\\" in header:
                continue
            local = posixpath.normpath(posixpath.join(posixpath.dirname(name), header))
            target = local if quoted and local in files else suffixes.get(header)
            if target and target != name:
                targets.append(target)
        meta["includes"] = sorted(set(targets))


def inventory(root: Path, commit: str, exclude: list[str], *, relations=None) -> dict:
    """Count each tracked entry exactly once, including every skipped input."""
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", commit):
        raise ValueError("분석할 커밋의 전체 해시를 지정하세요.")

    def git(*args, data=None):
        result = subprocess.run(["git", "--no-replace-objects", *args], cwd=root,
                                input=data, capture_output=True)
        if result.returncode:
            raise ValueError(result.stderr.decode("utf-8", errors="replace"))
        return result.stdout

    if git("cat-file", "-t", commit).strip() != b"commit":
        raise ValueError("분석할 객체가 커밋이 아닙니다.")
    files, skipped_paths = {}, defaultdict(list)

    def read_batch(batch):
        if not batch:
            return
        data = b"".join(oid + b"\n" for _, oid, _ in batch)
        with BytesIO(git("cat-file", "--batch", data=data)) as stream:
            for name, oid, size in batch:
                if stream.readline().split() != [oid, b"blob", str(size).encode()]:
                    raise ValueError(f"커밋의 파일과 읽은 객체가 다릅니다. {name}")
                blob = stream.read(size)
                if stream.read(1) != b"\n":
                    raise ValueError(f"객체 읽기가 중단됐습니다. {name}")
                try:
                    text = blob.decode("utf-8")
                except UnicodeDecodeError:
                    skipped_paths["encoding"].append(name)
                    continue
                if "\0" in text:
                    skipped_paths["binary"].append(name)
                elif len(text) > _LIMIT:
                    skipped_paths["large"].append(name)
                elif not text.strip():
                    skipped_paths["empty"].append(name)
                else:
                    code = _COMMENT.sub(" ", text)
                    if relations is not None:
                        relations.add(name, code)
                    symbols = dict.fromkeys(a or b for a, b in _SYMBOL.findall(code))
                    files[name] = dict(size=size, oid=oid.decode("ascii"), symbols=list(symbols)[:24],
                                       includes=_INCLUDE.findall(code))

    batch, pending = [], 0
    entries = git("ls-tree", "-rlz", commit).split(b"\0")[:-1]
    for entry in entries:
        metadata, raw_name = entry.split(b"\t", 1)
        mode, kind, oid, size = metadata.split()
        name = raw_name.decode("utf-8")
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or str(path) != name or re.search(r"[\\:\x00-\x1f]", name):
            raise ValueError(f"유효하지 않은 파일 경로입니다. {name!r}")
        if mode not in (b"100644", b"100755") or kind != b"blob":
            skipped_paths["nonregular"].append(name)
        elif not _code(path):
            skipped_paths["noncode"].append(name)
        elif match_any(name, exclude):
            skipped_paths["excluded"].append(name)
        elif int(size) > _LIMIT * 4:
            skipped_paths["large"].append(name)
        else:
            batch.append((name, oid, int(size)))
            pending += int(size)
            if pending >= 16 * 1024 * 1024 or len(batch) >= 4096:
                read_batch(batch)
                batch, pending = [], 0
    read_batch(batch)
    _includes(files)
    for paths in skipped_paths.values():
        paths.sort()
    return dict(source_commit=commit, tracked=len(entries), files=files, skipped_paths=dict(skipped_paths),
                skipped={reason: len(paths) for reason, paths in skipped_paths.items()})
