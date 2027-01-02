"""Validate a reviewed chapter replacement against both the old and the new book.

Only the new manuscripts enter navigation, search and downloads. Old web URLs
resolve directly to the approved surviving sections, never via redirect chains.
"""
import json
import re
from pathlib import Path

from .reader_projection import forward_page
from .site_build import MANIFEST, Page, digest, verify_site, write_manifest


def _page(name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+\.html", name):
        raise ValueError(f"Expected a local chapter filename: {name!r}")
    return name


def _anchor(value):
    if not isinstance(value, str) or not re.fullmatch(r"[\w-]+", value):
        raise ValueError(f"Invalid chapter anchor: {value!r}")
    return value


def reconcile(previous, current, decisions):
    """Return one direct route per retired page, plus in-page bookmark aliases.

    previous and current map filenames to ordered heading IDs. A changed section
    needs an explicit destination, even on a page whose filename did not change.
    """
    redirects, aliases = {}, {}
    if not current or set(previous) != set(decisions):
        raise ValueError("Every previous chapter needs exactly one decision")
    for inventory in (previous, current):
        for name, keys in inventory.items():
            _page(name)
            if not isinstance(keys, list) or len(set(keys)) != len(keys):
                raise ValueError(f"Invalid heading inventory: {name}")
            for key in keys:
                _anchor(key)
    for name, old in previous.items():
        row = decisions[name]
        action = row["action"]
        target = _page(row["target"])
        if (action not in {"keep", "merge", "remove"} or target not in current
                or (action == "keep") != (name in current)
                or (action == "keep") != (target == name)):
            raise ValueError(f"Invalid chapter owner or retirement: {name}")
        if action != "keep" and (not isinstance(row.get("reason"), str) or not row["reason"].strip()):
            raise ValueError(f"Explain lost or transferred tasks: {name}")
        moves = row.get("moves", {})
        if set(moves) - set(old):
            raise ValueError(f"Unknown previous bookmark: {name}")
        resolved = {key: _anchor(moves.get(key, key)) for key in old}
        if not set(resolved.values()) <= set(current[target]):
            raise ValueError(f"Unresolved bookmarks in {name}")
        if action == "keep":
            aliases[name] = {k: v for k, v in resolved.items() if k != v}
            if set(aliases[name]) & set(current[name]):
                raise ValueError(f"Cannot redirect a live section: {name}")
        else:
            default = _anchor(row["default"])
            if default not in current[target]:
                raise ValueError(f"Missing section for {name}")
            redirects[name] = dict(page=target, default=default, fragments=resolved)
    return redirects, aliases


def next_review(previous, current, decisions):
    """Carry every historical bookmark forward, including aliases and new chapters."""
    redirects, aliases = reconcile(previous, current, decisions)
    before = {name: list(previous[name]) for name in redirects}
    rows = {name: decisions[name].copy() for name in redirects}
    for name, keys in current.items():
        moves = aliases.get(name, {})
        before[name] = [*keys, *moves]
        rows[name] = dict(action="keep", target=name, moves=moves)
    return dict(previous=before, decisions=rows)


def apply_bookmarks(root, previous, current, decisions, languages=None):
    """Finalize a fresh staged export after validating every language and route."""
    redirects, aliases = reconcile(previous, current, decisions)
    languages = languages if languages is not None else {"ko": ".", "en": "en"}
    if not languages or len({(root / folder).resolve() for folder in languages.values()}) != len(languages):
        raise ValueError("Expected distinct language directories")
    manifest = json.loads((root / MANIFEST).read_bytes())
    verify_site(root)
    names = set(manifest["outputs"])
    prepared = {}
    for lang, folder in languages.items():
        base = root / folder
        if (not base.resolve().is_relative_to(root.resolve()) or base.is_symlink()
                or {p.name for p in base.glob("*.html")} != set(current)):
            raise ValueError(f"Unexpected active chapter inventory: {folder}")
        for name, anchors in current.items():
            path = base / name
            if path.relative_to(root).as_posix() not in names or path.is_symlink():
                raise ValueError(f"Unmanaged chapter: {name}")
            page = Page(path)
            if not set(anchors) <= page.ids or set(anchors) & page.duplicate_ids:
                raise ValueError(f"Missing published destination: {lang}/{name}")
            text = path.read_text("utf8")
            by_target = {}
            for old, target in aliases.get(name, {}).items():
                if old in page.ids:
                    raise ValueError(f"Conflicting bookmark: {old}")
                by_target.setdefault(target, []).append(old)
            for target, keys in by_target.items():
                matches = list(re.finditer(r'<h[2-6] id="' + re.escape(target) + r'">', text))
                if len(matches) != 1:
                    raise ValueError(f"Missing unique heading: {target}")
                pos = matches[0].start()
                text = text[:pos] + ''.join(f'<span id="{key}" aria-hidden="true"></span>'
                                            for key in keys) + text[pos:]
            if by_target:
                prepared[path] = text
        for name, spec in redirects.items():
            path = base / name
            if path.exists() or path.is_symlink():
                raise ValueError(f"Refusing to overwrite {name}")
            prepared[path] = forward_page(lang, spec["page"], spec["fragments"], spec["default"])
    for path, text in prepared.items():
        path.write_bytes(text.encode())
        names.add(path.relative_to(root).as_posix())
    manifest["engine"]["chapter_lifecycle.py"] = digest(Path(__file__))
    manifest["engine"]["reader_projection.py"] = digest(Path(__file__).with_name("reader_projection.py"))
    write_manifest(root, manifest, names)
    verify_site(root)
    return redirects
