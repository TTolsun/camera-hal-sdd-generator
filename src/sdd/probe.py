"""Read-only preview of selected definitions. Never merge partial facts."""
from dataclasses import asdict
import json


from . import compdb, source_git
from .facts import callgraph, comments
from .facts.model import KnowledgeModel


def choose(root, entries, names, incremental=False):
    if not entries:
        raise ValueError("빈 compile DB")
    requested = set(names)
    selected, found = [], set()
    for entry, path in zip(entries, compdb.translation_units(entries), strict=True):
        try:
            name = path.resolve().relative_to(root).as_posix()
        except ValueError:
            continue
        if name in requested and path.suffix.lower() in {".cpp", ".cc", ".c", ".cxx"}:
            found.add(name)
            selected.append(entry)
    if requested != found:
        if incremental:
            return entries, "fallback"
        raise ValueError(f"DB에 없는 구현 파일 또는 헤더 {sorted(requested - found)}")
    return selected, "changed" if incremental else "selected"


def preview(cfg, entries, symbol):
    graph = callgraph.Graph()
    stats = comments.collect(KnowledgeModel(), cfg, entries,
                             on_unit=lambda tu, scope: callgraph.add_unit(graph, tu, scope))
    if stats["errors"]:
        raise RuntimeError(f"Clang 파싱 오류 {stats['errors']}개로 조사 중단")
    return [asdict(fd) for fd in graph.defs.values()
            if fd.qualified.rsplit("::", 1)[-1] == symbol]


def run(cfg, args):
    names = args.unit
    if args.since is not None:
        if not args.since or args.since.startswith("-") or not source_git.is_clean(cfg.source_root):
            raise ValueError("변경 조사에는 정상 기준 ref와 깨끗한 소스가 필요합니다.")
        base = source_git.resolve_commit(cfg.source_root, args.since)
        names = source_git.changed_files(cfg.source_root, base)
    entries = compdb.load_entries(cfg.compile_commands)
    chosen, mode = choose(cfg.source_root, entries, names, bool(args.since))
    result = dict(scope="선택한 TU의 정의와 호출 후보. 전체 영향·실행 순서·제품별 변형 미확인",
                  mode=mode, units=len(chosen), total=len(entries), paths=names,
                  definitions=preview(cfg, chosen, args.find) if chosen else [])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
