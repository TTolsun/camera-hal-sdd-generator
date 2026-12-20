"""Read-only HAL orientation. Keep this entry point standard-library only."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import stat
import sys

if __package__:
    from .change_kind import CXX_SUFFIXES, is_build_file
else:  # Direct invocation with python -S before dependencies are installed.
    from change_kind import CXX_SUFFIXES, is_build_file

CODE = CXX_SUFFIXES | {".aidl"}
SKIP = {".git", ".repo", "out", "build", ".venv", "node_modules"}


def raise_error(error):
    raise error


def inventory(root):
    if not root.is_dir():
        raise ValueError(f"소스 디렉터리를 확인하세요. {root}")
    paths, builds, skipped = [], [], []
    for folder, dirs, files in os.walk(root, onerror=raise_error):
        for name in dirs[:] + files:
            path = Path(folder) / name
            rel = path.relative_to(root).as_posix()
            info = path.lstat()
            if (name in SKIP or stat.S_ISLNK(info.st_mode)
                    or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                skipped.append(rel)
                if name in dirs:
                    dirs.remove(name)
            elif stat.S_ISREG(info.st_mode):
                if name == "compile_commands.json" or is_build_file(name):
                    builds.append(rel)
                elif path.suffix.lower() in CODE:
                    paths.append(rel)
    if not paths:
        raise ValueError("분석 범위에 C/C++ 파일이 없습니다. 소스 경로와 제외 폴더를 확인하세요.")
    return sorted(paths), sorted(builds), sorted(skipped)


def locate(root, paths, names, limit):
    if limit < 1 or any(not re.fullmatch(r"[A-Za-z_]\w*", n) for n in names):
        raise ValueError("식별자와 양수 표시 한도를 사용하세요.")
    wanted = set(names)
    counts = dict.fromkeys(names, 0)
    hits, unreadable = [], []
    for path in paths:
        try:
            text = (root / path).read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            unreadable.append(path)
            continue
        for line, content in enumerate(text.splitlines(), 1):
            for name in sorted(wanted.intersection(re.findall(r"\w+", content))):
                counts[name] += 1
                if counts[name] <= limit:
                    hits.append(dict(name=name, file=path, line=line))
    return dict(method="문자열·주석·비활성 분기도 포함한 식별자 검색",
                matching_lines=counts, hits=hits, non_utf8=unreadable,
                omitted=sum(counts.values()) - len(hits))


def report(args):
    paths, builds, skipped = inventory(args.root)
    groups = Counter(p.partition("/")[0] if "/" in p else "." for p in paths)
    search = locate(args.root, paths, args.find, args.limit) if args.find else {}
    return dict(scope="소스 탐색용 후보. 제품 빌드 포함 여부와 실행 순서는 미확인",
                files=len(paths), directories=dict(groups), build_hints=builds,
                excluded=skipped, model_calls=0, **search)


def run(args):
    try:
        print(json.dumps(report(args), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


def configure(parser):
    parser.add_argument("root", type=Path, help="C/C++ 소스 디렉터리")
    parser.add_argument("--find", action="append", help="찾을 식별자. 반복 지정 가능")
    parser.add_argument("--limit", type=int, default=20, help="식별자별 표시할 위치 수")
    parser.set_defaults(fn=run)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    configure(parser)
    sys.exit(run(parser.parse_args()))
