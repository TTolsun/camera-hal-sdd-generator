"""Select generation targets for planning, coverage and actual rendering."""
from ..matching import matches_symbol, package_of, package_selected


def validate_selection(cfg, model, section_ids, impact):
    """Reject an invalid request before collecting evidence or writing state."""
    if impact is not None and (not impact.head or impact.head != model.meta.get('source_commit')):
        raise ValueError("영향 보고서와 facts의 소스 커밋이 다릅니다. sdd impact를 다시 실행하세요.")
    if section_ids and (unknown := set(section_ids) - {s['id'] for s in cfg.sections()}):
        raise ValueError('Unknown section IDs: ' + ', '.join(sorted(unknown)))


def section_selected(sid, section_ids, impact):
    return ((not section_ids or sid in section_ids)
            and (impact is None or sid in impact.sections))


def class_selected(name, section):
    return matches_symbol(name, section.get("facts", {}).get("classes") or [])


def package_in_scope(name, section):
    patterns = section.get("facts", {}).get("packages") or []
    return not patterns or package_selected(name, patterns)


def indexed_package(function, section, depth):
    """The declaration owns a free function, falling back to its definition."""
    if section.get("narration") != "facts":
        return None
    if not matches_symbol(function.name, section.get("facts", {}).get("functions") or []):
        return None
    location = function.loc or function.def_loc
    if location is None:
        return None
    package = package_of(location.file, depth)
    return package if package_in_scope(package, section) else None
