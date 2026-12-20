"""Reuse only verified chapter artifacts whose complete input fingerprint still matches."""
import hashlib
import json
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(spec, snapshot, sources, policy):
    files = snapshot["files"]
    pending = list(spec["files"])
    deps = {}
    while pending:
        name = pending.pop()
        if name not in deps:
            info = files[name]
            deps[name] = info["oid"]
            pending.extend(info["includes"])
    payload = dict(schema=1, policy=policy, files=deps,
                   spec={k: v for k, v in spec.items() if k != "source_commit"},
                   windows={k: digest(s.encode()) for k, s in sources.items()})
    return digest(json.dumps(payload, sort_keys=True).encode())


def policy(args, cfg):
    root = Path(__file__).resolve().parents[1]
    # Exclude only entry points outside chapter generation. Unknown new
    # modules invalidate by default, including reviewers and renderers.
    excluded = {"cli.py", "automation.py"}
    trials = root / "trials.txt"
    if trials.is_file():
        excluded.update(trials.read_text("utf8").splitlines())
    from ..config import local_override
    from ..editorial import skill_files

    inputs = [digest((cfg.style_dir / "README.md").read_bytes())]
    inputs.extend(digest(p.read_bytes()) for p in skill_files())
    for profile in (args.config, args.review_config):
        local = local_override(profile)
        inputs.extend((digest(profile.read_bytes()), digest(local.read_bytes()) if local.is_file() else None))
    rules = {p.relative_to(root).as_posix(): digest(p.read_bytes())
             for p in sorted(root.rglob("*.py")) if p.relative_to(root).as_posix() not in excluded}
    return digest(json.dumps([inputs, rules], sort_keys=True).encode())


_ARTIFACTS = ("article.md", "knowledge.json", "draft.json", "evaluation.json")


def seal(out, chapters, keys, save):
    rows = {}
    ledger = {}
    for name, (folder, article, _) in chapters.items():
        raw = {key: (folder / key).read_bytes() for key in _ARTIFACTS}
        files = {key: digest(data) for key, data in raw.items()}
        en = out / "translation" / name / "article.md"
        memory = en.with_name("fields.json")
        draft, knowledge = (json.loads(raw[fn]) for fn in ("draft.json", "knowledge.json"))
        ledger[name] = section_index(draft, knowledge)
        rows[name] = dict(key=keys[name], path=folder.relative_to(out).as_posix(),
                          story=story_key(out, name),
                          memory=digest(memory.read_bytes()) if memory.exists() else None,
                          spec=digest((out / (name + ".json")).read_bytes()),
                          hashes=files, english=digest(en.read_bytes()),
                          published=digest((out / "edited" / (name + ".md")).read_bytes()),
                          korean=digest(article.encode()))
    save(out / "section-evidence.json", ledger)
    save(out / "verified.json", rows)


def story_key(out, name):
    path = out / "story-inputs.json"
    return json.loads(path.read_bytes()).get(name) if path.exists() else None


def _row(previous, name):
    return json.loads((previous / "verified.json").read_bytes()).get(name)


def _checked_bytes(path, expected, message):
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise ValueError(message)
    return raw


def reviewed_story(previous, name, key):
    row = _row(previous, name)
    if not row or not row["key"] or row.get("story") != key:
        return None
    raw = _checked_bytes(previous / "edited" / (name + ".md"), row["published"], "교정을 마친 이전 원고가 변경되었습니다.")
    return raw.decode()


def section_index(draft, knowledge):
    """Index reviewed references, never infer dependency absence from a missing link."""
    index = {}
    for number, section in enumerate(draft["sections"], 1):
        for ref in section["findings"]:
            if type(ref) is not int or not 1 <= ref <= len(knowledge["findings"]):
                raise ValueError("Invalid finding reference")
            for path in knowledge["findings"][ref - 1]["files"]:
                index.setdefault(path, {}).setdefault(str(number), []).append(ref)
    return index


def prior_draft(previous, name, spec, changed, limit):
    """Only a writing aid. Changed files always require fresh reader and source checks."""
    row = _row(previous, name)
    if not row or not row["key"] or not row.get("spec"):
        return None
    raw = _checked_bytes(previous / (name + ".json"), row["spec"], "이전 장의 조사 범위가 변경되었습니다.")
    old = json.loads(raw)
    if any(old.get(k) != spec[k] for k in ("files", "tasks", "searches", "prior", "witnesses")):
        return None
    _, draft, knowledge, _ = _verified(previous, row, limit)
    index = section_index(draft, knowledge)
    if not changed or not changed <= index.keys():
        return None
    affected = {p: index[p] for p in sorted(changed)}
    return draft, knowledge, affected


def restore(previous, name, key, child, prepared, limit, save):
    row = _row(previous, name)
    if not row or row["key"] != key:
        return None
    article, _, _, artifacts = _verified(previous, row, limit)
    target = child.out / "verified"
    target.mkdir(parents=True)
    for filename, data in artifacts.items():
        (target / filename).write_bytes(data)
    save(child.out / "reuse.json", dict(previous=str(previous), key=key, source_commit=child.commit))
    return target, article, prepared


def _verified(previous, row, limit):
    folder = (previous / row["path"]).resolve()
    if not folder.is_relative_to(previous.resolve()):
        raise ValueError("검토 폴더 경로가 잘못됐습니다.")
    artifacts = {key: _checked_bytes(folder / key, row["hashes"][key], "이전 검토 파일이 변경되었습니다.")
                 for key in _ARTIFACTS}
    draft, knowledge = json.loads(artifacts["draft.json"]), json.loads(artifacts["knowledge.json"])
    from .author import checked, markdown
    checked(draft, knowledge, limit)
    article = markdown(draft, max_nodes=limit)
    if (digest(article.encode()) != row["korean"] or
            article != artifacts["article.md"].decode() or
            json.loads(artifacts["evaluation.json"])["passed"] is not True):
        raise ValueError("검토를 통과한 원고인지 확인하세요.")
    return article, draft, knowledge, artifacts


def translation_memory(previous, name, *, row=None):
    row = row or _row(previous, name)
    if not row or not row.get("memory"):
        return None
    raw = _checked_bytes(previous / "translation" / name / "fields.json", row["memory"], "검토한 번역 문구가 변경되었습니다.")
    return json.loads(raw)


def translation(previous, name, article, destination, save):
    row = json.loads((previous / "verified.json").read_bytes())[name]
    if digest(article.encode()) != row.get("published", row["korean"]):
        return None
    data = _checked_bytes(previous / "translation" / name / "article.md", row["english"], "이전 번역 파일이 변경되었습니다.")
    destination.mkdir(parents=True)
    (destination / "article.md").write_bytes(data)
    memory = translation_memory(previous, name, row=row)
    if memory:
        save(destination / "fields.json", memory)
    save(destination / "reuse.json", dict(previous=str(previous), key=row["key"]))
    return data.decode()
