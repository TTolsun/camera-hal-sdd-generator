"""Build a deterministic, allowlisted import ZIP from a committed public revision."""
import argparse
import hashlib
import io
import json
import posixpath
import re
import subprocess
import tomllib
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote

ROOT_FILES = {"README.md", "DESIGN.md", "LICENSE", "pyproject.toml", "uv.lock", ".gitignore", ".gitattributes", "mkdocs.yml", "sdd.yaml"}
DIRECTORIES = {"src", "docs", "skills", "style", "templates", "prompts", "examples", "config", "tests", "ci", "tools"}
PREFIX = "camera-hal-sdd-generator/"
PUBLIC_REPO = "https://github.com/TTolsun/camera-hal-sdd-generator"
LINK = re.compile(r"(\]\()([^)\s]+)(\))|^(\s*\[[^\]]+\]:\s*)(\S+)()", re.M)
FENCE = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)


def start_prompt(guide):
    """Extract the shared CLI-selection prompt from the import guide."""
    guide = guide.replace("\r\n", "\n")
    sections = re.findall(r"^## 시작 프롬프트\n(.*?)(?=^## |\Z)", guide, re.M | re.S)
    if len(sections) != 1:
        raise ValueError("Expected one start prompt section in docs/inhouse/package.md")
    blocks = re.findall(r"^```text\n(.*?)^```[ \t]*$", sections[0], re.M | re.S)
    if len(blocks) != 1 or not blocks[0].strip():
        raise ValueError("Expected one nonempty text block in start prompt section")
    prompt = blocks[0].rstrip() + "\n"
    selection = "문서 생성·번역 CLI: <hermes | opencode | claude | codex; 기존 사내 설정을 유지하려면 명시>"
    if prompt.count(selection) != 1:
        raise ValueError("Expected one CLI selection in start prompt")
    return prompt.encode()


START_FILES = {"START.md": "tools/inhouse-start/START.md.in",
               "START_PROMPT.txt": "tools/inhouse-start/START_PROMPT.txt"}
RUNTIME_TOOLS = {"tools/run_sdd.py", "tools/verify_import.py", "tools/evaluate_visuals.py", *START_FILES.values()}
RUNTIME_DIRS = {"src", "config", "prompts", "skills", "style", "templates"}


def runtime_input(name):
    """Only operational code, local guides, a template and the small smoke project."""
    if name in ROOT_FILES - {"README.md", "mkdocs.yml"} or name in RUNTIME_TOOLS:
        return True
    if name.split("/", 1)[0] in RUNTIME_DIRS:
        return True
    if name.startswith(("examples/inhouse-template/", "examples/mini-hal/")):
        return True
    path = PurePosixPath(name)
    return (str(path.parent) in {"docs/inhouse", "docs/concepts", "docs/reference"}
            and path.suffix == ".md" and not path.name.startswith("release-"))


def selected(name):
    parts = PurePosixPath(name).parts
    if name.startswith(("docs/libcamera/records/", "docs/inhouse/records/")):
        # Evidence archives can contain raw CLI transcripts and workstation paths.
        # Keep them in Git and let pin_excluded_links point at the original revision.
        return False
    if name.startswith("examples/") and name.lower().endswith(
            (".log", ".zip", ".tar", ".tgz", ".tar.gz", ".tar.xz", ".tar.bz2", ".7z")):
        return False  # Shallow examples can also bundle raw execution traces.
    if name.startswith("examples/libcamera/validation/") and len(parts) > 5:
        return False  # historical raw model responses/prompts are not onboarding inputs
    return (name in ROOT_FILES or len(parts) > 1 and parts[0] in DIRECTORIES) and not any(
        part in {".git", ".venv", "__pycache__", "build", "site", "sdd.local.yaml", ".env", "CLAUDE.md", "AGENTS.md"}
        or part.endswith((".pyc", ".local.yaml")) for part in parts)


def pin_excluded_links(name, text, packaged, archived, revision, public_repo=PUBLIC_REPO):
    """Point relative links at files left out of the kit to the same public commit.

    The repository keeps relative links so its own link check covers them.
    Inside the kit those targets (raw validation runs) are deliberately absent,
    so the link becomes an immutable public URL for the packaged revision.
    """
    fences = [m.span() for m in FENCE.finditer(text)]
    count = 0

    def replace(match):
        nonlocal count
        if match.group(1):
            lead, target, tail = match.group(1, 2, 3)
        else:
            lead, target, tail = match.group(4, 5, 6)
        if any(a <= match.start() < b for a, b in fences) or re.match(r"^[a-z]+:", target) or target.startswith(("{", "#")):
            return match.group(0)
        file, sep, anchor = target.partition("#")
        path = posixpath.normpath(posixpath.join(posixpath.dirname(name), file))
        if path in packaged:
            return match.group(0)
        if path in archived:
            kind = "blob"
        elif any(a.startswith(path + "/") for a in archived) and not any(p.startswith(path + "/") for p in packaged):
            kind = "tree"
        else:
            return match.group(0)  # broken in the repository too; the repository link check reports it
        count += 1
        return f"{lead}{public_repo}/{kind}/{revision}/{quote(path, safe='/')}{sep}{anchor}{tail}"

    return LINK.sub(replace, text), count


def requirements(lock, *, developer=True):
    packages = {p["name"]: p for p in tomllib.loads(lock.decode())["package"]}
    root = packages["camera-hal-sdd-generator"]
    extras = root.get("optional-dependencies", {})
    todo = [d["name"] for d in root["dependencies"] + (extras.get("dev", []) if developer else []) + extras.get("browser", [])]
    seen = set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        todo.extend(d["name"] for d in packages[name].get("dependencies", []))
    # Include conditional dependencies on all targets; pip still checks
    # wheel compatibility. Do not bundle host-specific virtual environments.
    label = "Runtime, browser and test" if developer else "Runtime and browser"
    return (f"# {label} dependencies pinned from the included uv.lock.\n" +
            "\n".join(f"{n}=={packages[n]['version']}" for n in sorted(seen)) + "\n").encode()


def build(repo, output, ref="HEAD", public_repo=PUBLIC_REPO, *, profile="developer"):
    if profile not in {"weekly", "runtime", "developer"}:
        raise ValueError(f"Unknown import profile: {profile}")
    runtime = profile != "developer"
    repo, output = Path(repo).resolve(), Path(output).resolve()
    revision = subprocess.check_output(["git", "-C", str(repo), "rev-parse", f"{ref}^{{commit}}"], text=True).strip()
    files, archived = {}, set()
    paths = []
    if runtime:
        # Keep link targets for the manifest without compressing old validation logs.
        listing = subprocess.check_output(["git", "-C", str(repo), "ls-tree", "-rz", "--name-only", revision])
        archived.update(listing.decode().split("\0")[:-1])
        paths = sorted({n.split("/")[0] if n.split("/")[0] in RUNTIME_DIRS else n
                        for n in archived if selected(n) and runtime_input(n)})
    archive = subprocess.check_output(["git", "-C", str(repo), "--literal-pathspecs", "archive",
                                       "--format=zip", revision, "--", *paths])
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        for entry in source.infolist():
            if not entry.is_dir():
                archived.add(entry.filename)
            if not entry.is_dir() and selected(entry.filename) and (not runtime or runtime_input(entry.filename)):
                if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError(f"Symlinks are not import payloads: {entry.filename}")
                files[entry.filename] = source.read(entry)
    required = {"docs/inhouse/package.md", "docs/inhouse/import-agent.md", "skills/camera-hal-sdd/SKILL.md",
                "examples/inhouse-template/sdd.yaml", "examples/inhouse-template/config/visuals.yaml",
                "src/sdd/generated_visuals.py", "tools/evaluate_visuals.py",
                "src/sdd/evaluate_pipeline.py", "src/sdd/provenance.py", "src/sdd/design_replay.py",
                "src/sdd/cli.py", "tools/verify_import.py", "tools/run_sdd.py", "uv.lock"}
    required.update(START_FILES.values())
    required.update({"src/sdd/reader_checks.py", "src/sdd/reader_markup.py",
                     "docs/concepts/reader-quality.md", "examples/mini-hal/config/reader-checks.ko.json"})
    if runtime:
        required.update({"src/sdd/weekly.py", "docs/inhouse/weekly.md", "examples/inhouse-template/weekly.yaml",
                         "examples/mini-hal/config/reader-sections.yaml", "pyproject.toml", "LICENSE",
                         "style/README.md", "src/sdd/design_study/revise.py"})
    # A kit must be able to import every editorial resource the wheel would ship.
    if "pyproject.toml" in files:
        project = tomllib.loads(files["pyproject.toml"].decode("utf8"))
        wheel = project.get("tool", {}).get("hatch", {}).get("build", {}).get("targets", {}).get("wheel", {})
        for path, destination in wheel.get("force-include", {}).items():
            if destination.startswith("sdd/reading_skills/"):
                required.update((path, "src/sdd/editorial.py"))
    if profile == "weekly":
        trials = files["src/sdd/trials.txt"].decode().splitlines()
        for trial in trials:
            files.pop("src/sdd/" + trial)
        required.discard("src/sdd/evaluate_pipeline.py")
    rewritten = {}
    # The kit's root AGENTS.md is the import-agent replacement, so links to it stay local.
    packaged = set(files) | {"AGENTS.md"}
    for name in sorted(n for n in files if n.endswith(".md")):
        text, count = pin_excluded_links(name, files[name].decode("utf-8"), packaged, archived, revision, public_repo)
        if count:
            files[name], rewritten[name] = text.encode("utf-8"), count
    if missing := required - files.keys():
        raise ValueError(f"Missing committed package inputs: {sorted(missing)}")
    startup = {name: files.pop(path) for name, path in START_FILES.items()}
    if any(not data.strip() for data in startup.values()):
        raise ValueError("Empty startup document")
    files["AGENTS.md"] = files.pop("docs/inhouse/import-agent.md")
    files["START_PROMPT.txt"] = start_prompt(files["docs/inhouse/package.md"].decode("utf-8"))
    files["START_HERE.md"] = ("# 사내 에이전트 반입 패키지\n\n"
        "**[시작 안내](docs/inhouse/package.md)를 여세요.** 시작 프롬프트, 실행 순서, 합격 기준, 복구 절차가 한 곳에 있습니다.\n\n"
        "먼저 `python tools/verify_import.py`로 반입 파일을 검증하세요. 의존성과 제품 툴체인은 별도 준비합니다.\n\n"
        "첫 실행은 ZIP 최상위의 `START.md`를 읽고 그 옆의 `START_PROMPT.txt`를 복사해 전달하세요. "
        "이 폴더의 긴 프롬프트는 상세 참고용입니다. 원본 파일은 편집하지 마세요.\n").encode()
    files["requirements-inhouse.txt"] = requirements(files["uv.lock"], developer=not runtime)
    if runtime:
        files["START_HERE.md"] += (
            "\n## 운영용 구성\n\n[소형 HAL 예제](examples/mini-hal/)와 [사내 템플릿](examples/inhouse-template/)을 동봉했습니다. "
            "[주간 갱신 준비](docs/inhouse/weekly.md)에서 저장소와 Wiki를 먼저 확인하세요. "
            "개발 테스트와 공개 프로젝트 검증 기록은 제외했습니다.\n").encode()
    if profile == "weekly":
        files["START_HERE.md"] += (
            "\n**주간 운영 전용** 패키지입니다. 독립 실험과 비용 재생 명령은 "
            "runtime 구성에서 사용할 수 있습니다. 제외한 모듈은 src/sdd/trials.txt에 있습니다.\n").encode()
    manifest = {"schema": 1, "profile": profile, "source_commit": revision, "entry": "START_HERE.md",
                "scope": "Public generator source, guides, skill and templates; no internal inputs or execution outputs.",
                "excluded": ["Git history/remotes", "local configuration", "generated documents/facts/logs", "historical raw model responses/prompts", "docs/libcamera/records", "docs/inhouse/records", "public deployment agent instructions", "Python wheels", "product toolchain", "Mermaid distribution"],
                "generated": {"AGENTS.md": "docs/inhouse/import-agent.md", "START_HERE.md": "tools/build_inhouse_package.py",
                              "START_PROMPT.txt": "docs/inhouse/package.md#시작-프롬프트",
                              "requirements-inhouse.txt": "uv.lock runtime/dev/browser dependency closure"},
                "pinned_public_links": {"base": f"{public_repo}/blob/{revision}/", "files": rewritten},
                "files": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(files.items())}}
    if runtime:
        manifest["excluded"].extend(["tests", "ci", "public project examples", "development tools"])
        manifest["generated"]["requirements-inhouse.txt"] = "uv.lock runtime/browser dependency closure"
    if profile == "weekly":
        manifest["excluded"].extend(trials)
    guide = startup["START.md"].decode("utf-8")
    for token, value in (("{{REVISION}}", revision), ("{{COUNT}}", str(len(files)))):
        if guide.count(token) != 1:
            raise ValueError(f"Expected one {token} in startup guide")
        guide = guide.replace(token, value)
    startup["START.md"] = guide.encode()
    manifest["startup"] = {name: hashlib.sha256(data).hexdigest() for name, data in startup.items()}
    files["IMPORT-MANIFEST.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() or output.with_suffix(output.suffix + ".sha256").exists():
        raise ValueError(f"Output already exists: {output}")
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as target:
        entries = {**startup, **{PREFIX + name: data for name, data in files.items()}}
        for name, data in sorted(entries.items()):
            entry = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            target.writestr(entry, data)
    checksum = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(output.suffix + ".sha256").write_text(f"{checksum}  {output.name}\n", encoding="utf-8", newline="\n")
    return {"zip": str(output), "sha256": checksum, "source_commit": revision, "payload_files": len(manifest["files"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--ref", default="HEAD", help="Committed revision only; working tree changes are not packaged")
    parser.add_argument("--profile", choices=("weekly", "runtime", "developer"), default="runtime",
                        help="weekly without trial commands, runtime for operations and trials, developer with tests")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.repo, args.out, args.ref, profile=args.profile), ensure_ascii=False))


if __name__ == "__main__":
    main()
