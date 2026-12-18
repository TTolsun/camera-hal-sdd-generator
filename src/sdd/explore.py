"""Read-only HAL orientation. Keep this entry point standard-library only."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import stat
import sys

BUILD = {"Android.mk", "Android.bp", "CMakeLists.txt", "meson.build",
         "Makefile", "compile_commands.json"}
CODE = {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".hxx"}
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
                if name in BUILD:
                    builds.append(rel)
                elif path.suffix.lower() in CODE:
                    paths.append(rel)
    if not paths:
        raise ValueError("분석 범위에 C/C++ 파일이 없습니다. 소스 경로와 제외 폴더를 확인하세요.")
    return sorted(paths), sorted(builds), sorted(skipped)


def report(args):
    paths, builds, skipped = inventory(args.root)
    groups = Counter(p.partition("/")[0] if "/" in p else "." for p in paths)
    return dict(scope="소스 탐색용 후보. 제품 빌드 포함 여부와 실행 순서는 미확인",
                files=len(paths), directories=dict(groups), build_hints=builds,
                excluded=skipped, model_calls=0)


def run(args):
    try:
        print(json.dumps(report(args), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


def configure(parser):
    parser.add_argument("root", type=Path, help="C/C++ 소스 디렉터리")
    parser.set_defaults(fn=run)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    configure(parser)
    sys.exit(run(parser.parse_args()))
