"""Lexical discovery hints at one Git revision, independent of the working tree."""

from collections import defaultdict
from pathlib import Path, PurePosixPath
import posixpath
import re

from ..matching import match_any
from .analysis import git_reader, read_blobs, _LIMIT, _code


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
    git = git_reader(root, commit)
    files, skipped_paths = {}, defaultdict(list)

    def read_batch(batch):
        for (name, oid, size), blob in zip(batch, read_blobs(git, batch), strict=True):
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
