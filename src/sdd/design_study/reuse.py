"""Reuse only verified chapter artifacts whose complete input fingerprint still matches."""
import hashlib
import json
from pathlib import Path

from .author import markdown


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
    files = [args.config, args.review_config, cfg.style_dir / "README.md",
             *sorted(root.rglob("*.py"))]
    return digest("".join(digest(p.read_bytes()) for p in files).encode())


def seal(out, chapters, keys, save):
    rows = {}
    for name, (folder, article, _) in chapters.items():
        files = {key: digest((folder / key).read_bytes()) for key in
                 ("article.md", "knowledge.json", "draft.json", "evaluation.json")}
        en = out / "translation" / name / "article.md"
        rows[name] = dict(key=keys[name], path=folder.relative_to(out).as_posix(),
                          hashes=files, english=digest(en.read_bytes()),
                          published=digest((out / "edited" / (name + ".md")).read_bytes()),
                          korean=digest(article.encode()))
    save(out / "verified.json", rows)


def restore(previous, name, key, child, prepared, limit, save):
    row = json.loads((previous / "verified.json").read_bytes()).get(name)
    if not row or row["key"] != key:
        return None
    folder = (previous / row["path"]).resolve()
    if not folder.is_relative_to(previous.resolve()):
        raise ValueError("검토 폴더 경로가 잘못됐습니다.")
    checked = {}
    for filename in ("article.md", "knowledge.json", "draft.json", "evaluation.json"):
        raw = (folder / filename).read_bytes()
        if digest(raw) != row["hashes"][filename]:
            raise ValueError("이전 검토 파일이 변경되었습니다.")
        checked[filename] = raw
    article = markdown(json.loads(checked["draft.json"]), max_nodes=limit)
    if (digest(article.encode()) != row["korean"] or
            article != checked["article.md"].decode() or
            json.loads(checked["evaluation.json"])["passed"] is not True):
        raise ValueError("검토를 통과한 원고인지 확인하세요.")
    target = child.out / "verified"
    target.mkdir(parents=True)
    for filename, data in checked.items():
        (target / filename).write_bytes(data)
    save(child.out / "reuse.json", dict(previous=str(previous), key=key, source_commit=child.commit))
    return target, article, prepared


def translation(previous, name, article, destination, save):
    row = json.loads((previous / "verified.json").read_bytes())[name]
    if digest(article.encode()) != row.get("published", row["korean"]):
        return None
    data = (previous / "translation" / name / "article.md").read_bytes()
    if digest(data) != row["english"]:
        raise ValueError("이전 번역 파일이 변경되었습니다.")
    destination.mkdir(parents=True)
    (destination / "article.md").write_bytes(data)
    save(destination / "reuse.json", dict(previous=str(previous), key=row["key"]))
    return data.decode()
