"""libclang 으로 선언/정의 위치와 주석을 뽑는다. Doxygen 대체.

compile DB 에 기록된 빌드 구성의 플래그로 파싱한다.
-fparse-all-comments 를 붙여서 Doxygen 형식이 아닌 일반 `//` 주석도 선언에 붙인 주석으로 읽는다.
pip 의 `libclang` 패키지가 공유 라이브러리를 함께 설치하므로 시스템 LLVM 이 없어도 된다.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any, Callable, Iterator

from clang import cindex

from ..config import Config
from .clang_support import (CLASS_KINDS, FUNCTION_KINDS, METHOD_KINDS, SourceScope,
                            cursor_location, parse_args, qualified_name)
from .model import ClassInfo, FunctionInfo, KnowledgeModel, Location, Method, relpath

_CONTAINER_KINDS = {cindex.CursorKind.NAMESPACE, cindex.CursorKind.TRANSLATION_UNIT, cindex.CursorKind.LINKAGE_SPEC,
                    cindex.CursorKind.UNEXPOSED_DECL} | set(CLASS_KINDS)

_COMMENT_JUNK = re.compile(r"^\s*(/\*+|\*+/|\*|//+|///<|//!|/\*\*|@brief|\\brief)\s?")


def _brief(cursor: cindex.Cursor) -> str:
    text = cursor.brief_comment or ""
    if not text and cursor.raw_comment:
        for line in cursor.raw_comment.splitlines():
            cleaned = _COMMENT_JUNK.sub("", line).strip()
            if cleaned:
                text = cleaned
                break
    return " ".join(text.split())[:200]


def _walk(cursor: cindex.Cursor, scope: SourceScope) -> Iterator[cindex.Cursor]:
    """소스 루트 밖과 제외된 파일은 내려가지 않는다."""
    for child in cursor.get_children():
        if child.kind != cindex.CursorKind.TRANSLATION_UNIT and not scope.contains(child):
            continue
        yield child
        if child.kind in _CONTAINER_KINDS:
            yield from _walk(child, scope)


def root_relative(name: str, roots: tuple[str, ...]) -> str | None:
    """소스 루트 안의 파일이면 루트 기준 posix 경로, 밖이면 None.

    symlink 를 따라가지 않은 경로로 먼저 비교한다. Git 이 보고하는 변경 경로도 링크 자신의 경로이기
    때문이다. 루트 밖 여부는 첫 경로 요소가 `..` 인지로 판단한다(`..generated` 같은 이름은 루트 안이다).
    """
    path = os.path.abspath(name)
    for base in roots:
        if os.path.splitdrive(path)[0].lower() != os.path.splitdrive(base)[0].lower():
            continue
        rel = os.path.relpath(path, base)
        if rel != "." and not os.path.isabs(rel) and Path(rel).parts[0] != "..":
            return Path(rel).as_posix()
    return None


# libclang 은 이름 없는 형식과 람다의 이름에 절대 경로를 넣는다: "(unnamed struct at /abs/a.h:3:5)".
# 그대로 두면 문서에 추출한 기계의 경로가 실리고, 기계마다 이름이 달라져 영향 분석이 이름 변경으로 본다.
_PATH_IN_NAME = re.compile(r"\(((?:unnamed|anonymous) [^()]*?|lambda) at (.+?):(\d+):(\d+)\)")


def portable_names(data: Any, roots: tuple[str, ...]) -> Any:
    """facts 의 모든 키·문자열에서 이름 속 경로를 소스 루트 기준 경로로 바꾼다.

    루트 밖 파일은 경로를 싣지 않되 이름이 겹치지 않도록 파일 이름 뒤에 전체 경로의 짧은 해시를 붙인다.
    evidence 는 원문 발췌와 그 해시를 함께 기록하므로 바꾸지 않는다(바꾸면 무결성 검사가 어긋난다).
    """
    def fix(text: str) -> str:
        def sub(m: re.Match[str]) -> str:
            path = m.group(2)
            rel = root_relative(path, roots)
            if rel is None:
                digest = hashlib.sha256(path.encode("utf-8")).hexdigest()[:8]
                name = re.split(r"[\\/]", path)[-1]   # f-string 안의 역슬래시는 3.11 에서 문법 오류다
                rel = f"{name}#{digest}"
            return f"({m.group(1)} at {rel}:{m.group(3)}:{m.group(4)})"
        return _PATH_IN_NAME.sub(sub, text) if " at " in text else text

    if isinstance(data, str):
        return fix(data)
    if isinstance(data, dict):
        return {fix(k) if isinstance(k, str) else k: v if k == "evidence" else portable_names(v, roots)
                for k, v in data.items()}
    if isinstance(data, list):
        return [portable_names(v, roots) for v in data]
    return data


def collect(model: KnowledgeModel, cfg: Config, entries: list[dict[str, Any]],
            only_files: set[str] | None = None, *,
            on_unit: Callable[[cindex.TranslationUnit, SourceScope], None] | None = None) -> dict[str, int]:
    """entries 의 TU 를 파싱해서 model 에 주석과 위치를 채운다. 통계를 돌려준다."""
    index = cindex.Index.create()
    scope = SourceScope(cfg.source_root, cfg.exclude)
    root = scope.root
    stats = {"tus": 0, "errors": 0, "classes": 0, "methods": 0, "functions": 0}
    seen: set[str] = set()
    # Clang 이 실제로 읽은 소스 루트 안의 파일. 범위 검사가 "분석한 빌드에서 컴파일되지 않은 파일"을
    # 가리는 근거다. include 경로는 같은 문자열이 반복되므로 해석 결과를 캐시한다.
    parsed: set[str] = set()
    resolved: dict[str, str | None] = {}

    roots = (os.path.abspath(cfg.source_root), str(root))

    def inside(name: str) -> str | None:
        if name not in resolved:
            resolved[name] = root_relative(name, roots)
        return resolved[name]

    for entry in entries:
        src, args = parse_args(entry)
        rel = relpath(str(src), root)
        if only_files is not None and rel not in only_files:
            continue
        try:
            tu = index.parse(str(src), args=args)
        except cindex.TranslationUnitLoadError as e:
            print(f"[comments] {rel}: 파싱 실패 {e}")
            stats["errors"] += 1
            continue
        stats["tus"] += 1
        if only_files is None:
            parsed.update(r for r in [inside(str(src))] + [inside(inc.include.name) for inc in tu.get_includes()] if r)
        diagnostics = [d for d in tu.diagnostics if d.severity >= cindex.Diagnostic.Error]
        stats["errors"] += len(diagnostics)
        for diagnostic in diagnostics[:10]:
            print(f"[comments] {diagnostic}")

        for cur in _walk(tu.cursor, scope):
            key = f"{cur.kind.name}:{qualified_name(cur)}:{cur.location.file.name}:{cur.location.line}"
            if key in seen:
                continue
            seen.add(key)

            if cur.kind in CLASS_KINDS:
                if not cur.is_definition() or not cur.spelling:
                    continue
                name = qualified_name(cur)
                ci = model.classes.get(name) or _match_by_loc(model, cursor_location(cur, root)) or ClassInfo(name=name)
                ci.kind = ci.kind or CLASS_KINDS[cur.kind]
                ci.loc = ci.loc or cursor_location(cur, root)
                ci.brief = ci.brief or _brief(cur)
                model.classes.setdefault(ci.name, ci)
                stats["classes"] += 1

            elif cur.kind in METHOD_KINDS and cur.semantic_parent is not None \
                    and cur.semantic_parent.kind in CLASS_KINDS:
                cls_name = qualified_name(cur.semantic_parent)
                ci = model.classes.get(cls_name)
                if ci is None:
                    continue
                m = next((x for x in ci.methods if x.name == cur.spelling), None)
                if m is None:
                    m = Method(name=cur.spelling)
                    ci.methods.append(m)
                if cur.is_definition():
                    m.def_loc = m.def_loc or cursor_location(cur, root)
                else:
                    m.loc = m.loc or cursor_location(cur, root)
                m.brief = m.brief or _brief(cur)
                stats["methods"] += 1

            elif cur.kind in FUNCTION_KINDS:
                name = qualified_name(cur)
                fn = model.functions.get(name) or FunctionInfo(name=name)
                if cur.is_definition():
                    fn.def_loc = fn.def_loc or cursor_location(cur, root)
                else:
                    fn.loc = fn.loc or cursor_location(cur, root)
                fn.brief = fn.brief or _brief(cur)
                model.functions[name] = fn
                stats["functions"] += 1

        if on_unit is not None and not diagnostics:
            on_unit(tu, scope)

    model.meta["comments"] = stats
    if only_files is None:
        model.meta["parsed_files"] = sorted(parsed)
    return stats


def _match_by_loc(model: KnowledgeModel, loc: Location | None) -> ClassInfo | None:
    """clang-uml 은 템플릿 클래스를 Foo<T> 로 적는다. 이름이 안 맞으면 선언 위치로 찾는다."""
    if loc is None:
        return None
    for c in model.classes.values():
        if c.loc and c.loc.file == loc.file and c.loc.line == loc.line:
            return c
    return None
