"""Read an existing LLM Wiki and named Git histories without changing their work trees."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
import uuid

import yaml

from .locking import locked
from .state_io import json_digest, save


def git(root, *args, data=None):
    result = subprocess.run(["git", "--no-replace-objects", *args], cwd=root,
                            input=data, stdout=subprocess.PIPE, check=True)
    return result.stdout.decode("utf8").rstrip("\n")


def wiki_files(directory):
    directory = directory.resolve(strict=True)
    pages = {}
    for path in sorted(directory.rglob("*.md")):
        if path.is_symlink() or not path.resolve().is_relative_to(directory):
            raise ValueError("Wiki 경로 밖의 문서는 읽을 수 없습니다.")
        pages[path.relative_to(directory).as_posix()] = path.read_text(encoding="utf-8-sig")
    if not pages:
        raise ValueError("기존 LLM Wiki의 Markdown 디렉터리를 지정하세요.")
    return pages


def changes(base, config, previous):
    pages = {} if config["wiki"] is None else wiki_files(base / config["wiki"])
    hashes = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()}
    before = previous.get("wiki", {})
    touched = sorted(k for k in hashes.keys() | before.keys() if hashes.get(k) != before.get(k))
    pins, sources, logs = {}, {}, {}
    repos = config["repositories"]
    if not repos or previous and set(previous["pins"]) != set(repos):
        raise ValueError("저장소 구성 변경 시 새 작업 경로를 지정하세요.")
    for name, settings in sorted(repos.items()):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
            raise ValueError("저장소 이름이 올바르지 않습니다.")
        path = (base / settings["path"]).resolve(strict=True)
        ref = settings.get("ref", "refs/heads/develop")
        if not ref.startswith(("refs/heads/", "refs/remotes/")):
            raise ValueError("명시적인 브랜치 ref가 필요합니다.")
        git(path, "check-ref-format", ref)
        tip = git(path, "rev-parse", "--verify", ref + "^{commit}")
        prior = previous.get("pins", {}).get(name)
        pins[name], sources[name] = tip, path
        if prior == tip:
            logs[name] = dict(role=settings["role"], before=tip, after=tip, commits=[], paths=[])
            continue
        if prior:
            if not re.fullmatch("[0-9a-f]{40,64}", prior):
                raise ValueError("기준 커밋이 유효하지 않습니다.")
            git(path, "merge-base", "--is-ancestor", prior, tip)
        interval = [prior + ".." + tip] if prior else ["--since-as-filter=7 days ago", tip]
        logs[name] = dict(role=settings["role"], before=prior, after=tip,
                          commits=git(path, "log", "--format=%H %s", *interval).splitlines(),
                          paths=git(path, "log", "--format=", "--name-only", "-z", *interval).strip("\0").split("\0"))
        logs[name]["paths"] = sorted(set(filter(None, logs[name]["paths"])))
        if prior:
            # Include both sides of renames and merge-resolution-only edits.
            diff = git(path, "diff", "--no-renames", "--name-only", "-z", prior, tip)
            logs[name]["paths"] = sorted(set(logs[name]["paths"]).union(filter(None, diff.split("\0"))))
    return dict(pins=pins, wiki=hashes), pages, touched, sources, logs


def _file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _pack(source, directory, tree, prior, cached):
    # Link immutable pack pairs only. The new snapshot never depends on an
    # alternate object directory or the retention of an older weekly job.
    if prior and cached:
        old = prior / "sources.git/objects/pack"
        names = cached.keys()
        if (len(names) == 2 and all(re.fullmatch(r"pack-[a-f0-9]{40}\.(idx|pack)", n)
                                    and (old / n).resolve().is_relative_to(prior)
                                    and (old / n).is_file() and _file_hash(old / n) == cached[n]
                                    for n in names)):
            for name in names:
                try:
                    (directory / name).hardlink_to(old / name)
                except OSError:
                    shutil.copyfile(old / name, directory / name)
            return cached
    oid = git(source, "pack-objects", "--revs", str((directory / "pack").resolve()),
              data=(tree + "\n").encode())
    return {p.name: _file_hash(p) for p in
            (directory / f"pack-{oid}.pack", directory / f"pack-{oid}.idx")}


def snapshot(root, pins, sources, *, prior=None, previous=None, packs=None):
    """Compose a standalone local bare tree from immutable revisions."""
    root.mkdir()
    git(root, "init", "--bare", "-q")
    git(root, "config", "core.longpaths", "true")
    entries = []
    if packs is None:
        packs = {}
    for name, tip in pins.items():
        tree = git(sources[name], "rev-parse", tip + "^{tree}")
        if tree not in packs:
            packs[tree] = _pack(sources[name], root / "objects/pack", tree, prior,
                                (previous or {}).get(tree))
        entries.append(f"040000 tree {tree}\t{name}\n")
    tree = git(root, "mktree", data="".join(entries).encode())
    return git(root, "-c", "user.name=Local SDD", "-c", "user.email=sdd@localhost",
               "commit-tree", tree, "-m", json.dumps(pins, sort_keys=True))


def context(pages, touched, logs, budget):
    """Prefer recent changes and follow local wiki links. Record omissions."""
    names = set(pages)
    candidates = list(dict.fromkeys(["log.md", "index.md", *touched]))
    subjects = []
    for name, info in logs.items():
        for commit in info["commits"]:
            subjects.append(f"{name} {commit}")
    for k, value in pages.items():
        if any(c.split()[1][:10] in value for c in subjects):
            candidates.append(k)
    for k in list(candidates):
        for link in re.findall(r"\[\[([^]|#]+)", pages.get(k, "")):
            candidates.extend(p for p in sorted(names) if p == link + ".md" or Path(p).stem == link)
    candidates.extend(sorted(names))
    excerpts = {}
    partial = []
    available = budget // 2
    for k in dict.fromkeys(candidates):
        if k not in pages or available < 256:
            continue
        width = min(available, max(512, budget // 8))
        text = pages[k]
        excerpts[k] = text[-width:] if k.endswith("log.md") else text[:width]
        if len(text) > width:
            partial.append(k)
        available -= len(excerpts[k]) + len(k)
    payload = dict(wiki=excerpts, repositories={}, commits="\n".join(subjects)[:budget // 4])
    for name, entry in logs.items():
        payload["repositories"][name] = dict(role=entry["role"], paths=entry["paths"][:12])
    return payload, dict(skipped=sorted(names - excerpts.keys()), partial=partial,
                         deleted=sorted(set(touched) - names), commits=len(subjects),
                         partial_history=len("\n".join(subjects)) > budget // 4)


def verify_references(pages, repos, pins, cached=None, old_pins=None):
    """Only explicit repo@sha citations are authoritative, never bare prose."""
    references = {}
    for path, text in pages.items():
        for name, sha in re.findall(r"(?<![\w.-])([\w.-]+)@([0-9a-f]{7,64})\b", text):
            if name not in repos:
                continue
            key = name + "@" + sha
            if key not in references:
                repo = repos[name]
                old = (cached or {}).get(key)
                # Abbreviations can become ambiguous even on an unchanged branch.
                same_tip = old and (old_pins or {}).get(name) == pins[name]
                full = sha if same_tip and sha == old["commit"] else git(
                    repo, "rev-parse", "--verify", sha + "^{commit}")
                if same_tip and full == old["commit"]:
                    references[key] = dict(old, pages=[path])
                    continue
                git(repo, "merge-base", "--is-ancestor", full, pins[name])
                paths = sorted(set(filter(None, git(repo, "show", "--format=", "--no-renames",
                    "--name-only", "-z", full).split("\0"))))
                references[key] = dict(commit=full, subject=git(repo, "show", "-s", "--format=%s", full),
                                       paths=paths, pages=[])
            references[key]["pages"].append(path)
    # Compare only cited paths, including changes older than the current week.
    for key, ref in references.items():
        name = key.split("@")[0]
        if "changed_since" in ref:
            continue
        changed = []
        paths = ref["paths"] if ref["commit"] != pins[name] else []
        for i in range(0, len(paths), 32):
            diff = git(repos[name], "--literal-pathspecs", "diff", "--no-renames",
                       "--name-only", "-z", ref["commit"], pins[name], "--", *paths[i:i + 32])
            changed.extend(filter(None, diff.split("\0")))
        ref["changed_since"] = sorted(set(changed))
    return references


def wiki_impact(touched, refs, previous_refs, coverage):
    """A changed page may refer to multiple repositories, even without new commits."""
    paths = set()
    for page in touched:
        if (page in ("index.md", "log.md") or page in coverage["partial"]
                or page in coverage["skipped"] or page in coverage["deleted"]):
            return None
        current = {key for key, item in refs.items() if page in item["pages"]}
        before = {key for key, item in previous_refs.items() if page in item["pages"]}
        if not current or not before <= current:
            return None
        for key in current:
            item = refs[key]
            if not item["paths"] or (key in before and previous_refs[key]["commit"] != item["commit"]):
                return None
            paths.update(key.split("@")[0] + "/" + p for p in item["paths"])
    return paths


def _settings(path):
    from . import weekly_build
    raw = path.read_bytes()
    config = yaml.safe_load(raw)
    weekly_build.validate(config)
    base = path.parent
    root = base / config["output"]
    directories = [item["path"] for item in config["repositories"].values()]
    if config["wiki"] is not None:
        if not isinstance(config["wiki"], str) or not config["wiki"].strip():
            raise ValueError("Wiki 경로 또는 명시적인 null을 지정하세요.")
        directories.append(config["wiki"])
    if any(root.resolve().is_relative_to((base / d).resolve()) for d in directories):
        raise ValueError("출력은 소스와 Wiki 밖에 두세요.")
    if type(config.get("incremental", False)) is not bool:
        raise ValueError("incremental에는 true 또는 false가 필요합니다.")
    jobs = config.get("jobs", 2)
    if type(jobs) is not int or not 1 <= jobs <= 4:
        raise ValueError("jobs must be 1..4")
    # Scheduling and worker count do not change the publication inputs.
    inputs = {k: v for k, v in config.items() if k not in ("schedule", "jobs")}
    return config, root, hashlib.sha256(yaml.safe_dump(inputs, sort_keys=True).encode()).hexdigest()


def update(path, *, check=False):
    from contextlib import nullcontext
    from .config import load, validate_profiles

    config, root, settings = _settings(path)
    base = path.parent
    writer, reviewer = base / config["writer"], base / config["reviewer"]
    incremental = config.get("incremental", False)
    with nullcontext() if check else locked(root / "weekly.lock"):
        state = root / "current.json"
        previous = json.loads(state.read_bytes()) if state.exists() else {}
        current, pages, touched, repos, logs = changes(base, config, previous)
        current["settings"] = settings
        profile = load(writer, require_explicit_cli=True)
        if incremental:
            from .design_study.reuse import policy
            profiles = SimpleNamespace(config=writer, review_config=reviewer)
            current["policy"] = policy(profiles, profile)
        unchanged = bool(previous) and all(previous.get(k) == v for k, v in current.items())
        if check:
            validate_profiles(writer, reviewer, profile, load(reviewer, require_explicit_cli=True))
            refs = verify_references(pages, repos, current["pins"])
            print(json.dumps(dict(unchanged=unchanged, wiki_pages=len(pages),
                                  changed_pages=len(touched), references=len(refs),
                                  repositories={k: dict(role=v["role"], revision=v["after"],
                                                        changed_paths=len(v["paths"]))
                                                for k, v in logs.items()}), ensure_ascii=False))
            return 0
        evidence = None
        if "build" in config:
            from .weekly_build import resolve
            validate_profiles(writer, reviewer, profile, load(reviewer, require_explicit_cli=True))
            verify_references(pages, repos, current["pins"])
            evidence = resolve(base, config["build"], current["pins"],
                               {name: info["paths"] for name, info in logs.items()})
            current["build"] = {k: v for k, v in evidence.items() if k != "dependencies"} if evidence else None
            unchanged = unchanged and previous.get("build") == current["build"]
        if unchanged:
            print("No Wiki or repository changes")
            return 0
        job = root / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8])
        job.mkdir()
        print(job, flush=True)
        save(job / "history.json", logs)
        save(job / "inputs.json", current)
        guide, coverage = context(pages, touched, logs, profile.agent.max_input_chars // 4)
        prior_job = prior_refs = None
        if previous:
            prior_job = (root / previous["job"]).resolve()
            if not prior_job.is_relative_to(root.resolve()):
                raise ValueError("지난 작업 경로가 올바르지 않습니다.")
            old = prior_job / "wiki-references.json"
            if old.is_file() and old.resolve().is_relative_to(prior_job):
                stored = json.loads(old.read_bytes())
                if json_digest(stored) == previous.get("references"):
                    prior_refs = stored
        refs = verify_references(pages, repos, current["pins"], prior_refs, previous.get("pins"))
        save(job / "wiki-references.json", refs)
        guide["verified"] = {k: dict(subject=v["subject"][:160], paths=v["paths"][:4],
                                     changed_since=v["changed_since"][:4], historical=bool(v["changed_since"]))
                             for k, v in sorted(refs.items(), key=lambda item:
                                 not bool(set(item[1]["pages"]) & set(touched)))[:12]}
        save(job / "wiki-coverage.json", coverage)
        repo = job / "sources.git"
        packs = {}
        commit = snapshot(repo, current["pins"], repos, prior=prior_job,
                          previous=previous.get("packs"), packs=packs)
        jobs = config.get("jobs", 2)
        args = SimpleNamespace(config=writer, review_config=reviewer, repo=repo, commit=commit,
                               mode="source", full=True, compact=True, discover=True, architecture=False,
                               jobs=jobs, writers=jobs, out=job / "book", rounds=4, bilingual=True,
                               wiki_guide=guide)
        if evidence:
            args.dependencies = job / "dependencies.json"
            save(args.dependencies, dict(source_commit=commit, **evidence))
        if incremental:
            args.decisions = True
            args.changed_paths = {name + "/" + p for name, info in logs.items() for p in info["paths"]}
            scope = None
            if (previous and (previous.get("build") or {}).get("sha256") == (current.get("build") or {}).get("sha256")
                    and previous.get("policy") == current["policy"]
                    and previous.get("settings") == current["settings"] and not coverage["partial_history"]):
                if prior_refs is not None:
                    scope = wiki_impact(touched, refs, prior_refs, coverage)
                if scope is not None:
                    args.changed_paths.update(scope)
                    args.previous_book = prior_job / "book"
                    args.wiki_links = refs
            save(job / "impact-plan.json", dict(pages=touched, wiki_paths=sorted(scope or []),
                 candidates=sorted(args.changed_paths), allow_incremental=scope is not None))
        from .design_study.__main__ import run
        status = run(args)
        if status:
            return status
        if not (args.out / "site-check.json").is_file():
            raise ValueError("사이트 검증 기록이 없습니다.")
        save(state, dict(current, job=job.name, snapshot=commit, packs=packs, references=json_digest(refs)))
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--print-cron", action="store_true")
    modes.add_argument("--check", action="store_true", help="Inspect pinned inputs without writing or calling a model")
    args = parser.parse_args()
    path = args.config.resolve()
    if args.print_cron:
        from .config import cron
        settings = yaml.safe_load(path.read_text(encoding="utf8"))["schedule"]
        weekday = settings["weekday"]
        if type(weekday) is not int or weekday not in range(7):
            raise ValueError("weekday must be 0..6")
        schedule = dict(settings, command=[sys.executable, "-m", "sdd.weekly", "{config}"])
        cfg = SimpleNamespace(automation=SimpleNamespace(schedule=schedule))
        print(cron(cfg, path).replace(" * * * ", f" * * {weekday} ", 1), end="")
        return 0
    return update(path, check=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
