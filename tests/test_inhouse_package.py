"""The transferable kit must be reproducible, isolated, verifiable and executable."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


builder = module("build_inhouse_package")
verifier = module("verify_import")


@pytest.fixture
def kit_repo(tmp_path):
    repo = tmp_path / "source repo"
    repo.mkdir()
    files = {
        "docs/inhouse/package.md": '# Start here\n\n## 시작 프롬프트\n\n```text\n반입한 생성기: <경로>\n문서 생성·번역 CLI: <hermes | opencode | claude | codex; 기존 사내 설정을 유지하려면 명시>\n소스는 사내에 보관합니다.\n```\n',
        "docs/inhouse/import-agent.md": "Internal destinations only.",
        "skills/camera-hal-sdd/SKILL.md": "Skill.",
        "examples/inhouse-template/sdd.yaml": "agent: {kind: dry-run}",
        "examples/inhouse-template/config/visuals.yaml": "schema: 1\nsections: {}\n",
        "examples/mini-hal/config/reader-checks.ko.json": "{}",
        "src/sdd/reader_checks.py": "",
        "src/sdd/reader_markup.py": "",
        "docs/concepts/reader-quality.md": "# Reader quality",
        "src/sdd/generated_visuals.py": "# graph draft runtime\n",
        "src/sdd/evaluate_pipeline.py": "# full model trial\n",
        "src/sdd/provenance.py": "# HTTP authorship verification\n",
        "src/sdd/design_replay.py": "# revalidated HTTP recovery\n",
        "tools/evaluate_visuals.py": "# public model replay entrypoint\n",
        "src/sdd/__init__.py": "",
        "src/sdd/cli.py": "import sys\ndef main(): return 7 if '--fail' in sys.argv else 0\n",
        "AGENTS.md": "PUBLIC DEPLOYMENT INSTRUCTION MUST NOT TRAVEL",
        "CLAUDE.md": "PUBLIC DEPLOYMENT INSTRUCTION MUST NOT TRAVEL",
        "build/facts.json": "PRIVATE OUTPUT",
        "examples/inhouse-template/sdd.local.yaml": "SECRET",
        "examples/inhouse-template/.env": "SECRET",
        "sdd/generated.md": "GENERATED OUTPUT",
        "examples/libcamera/validation/run/model/repeat/response.md": "HISTORICAL RAW",
        "examples/libcamera/validation/run/result.json": "{}",
        "docs/libcamera/records/old/run.zip": "HISTORICAL ARCHIVE",
        "examples/libcamera/runtime/host.log": "RUNTIME LOG",
        "examples/libcamera/validation/run/evidence.tar.gz": "MODEL TRANSCRIPT",
        "examples/libcamera/validation/run/reader.ZIP": "READER ARCHIVE",
        "docs/inhouse/records/old/log.txt": "HISTORICAL LOG",
        "docs/inhouse/history.md": "[log](records/old/log.txt) [archive](../libcamera/records/old/run.zip)",
    }
    for path in builder.START_FILES.values():
        files[path] = (ROOT / path).read_text(encoding="utf-8")
    for tool in ("verify_import.py", "run_sdd.py"):
        files[f"tools/{tool}"] = (ROOT / "tools" / tool).read_text(encoding="utf-8")
    files["uv.lock"] = (ROOT / "uv.lock").read_text(encoding="utf-8")
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "fixture"], check=True)
    # An uncommitted file under an allowed directory must not enter the kit.
    (repo / "docs/private-notes.md").write_text("PRIVATE UNTRACKED", encoding="utf-8")
    return repo


def test_package_is_committed_allowlisted_deterministic_and_relocatable(kit_repo, tmp_path):
    first, second = tmp_path / "one.zip", tmp_path / "two.zip"
    info = builder.build(kit_repo, first)
    assert builder.build(kit_repo, second)["sha256"] == info["sha256"]
    assert first.read_bytes() == second.read_bytes()
    moved = tmp_path / "moved import with spaces"
    with zipfile.ZipFile(first) as archive:
        names = archive.namelist()
        assert sorted(n for n in names if not n.startswith(builder.PREFIX)) == ["START.md", "START_PROMPT.txt"]
        assert not any("/records/old/" in name for name in names)
        assert not any(name.lower().endswith((".tar.gz", ".zip", ".log")) for name in names)
        history = archive.read(builder.PREFIX + "docs/inhouse/history.md").decode()
        for record in ("inhouse/records/old/log.txt", "libcamera/records/old/run.zip"):
            assert f"{builder.PUBLIC_REPO}/blob/{info['source_commit']}/docs/{record}" in history
        assert not any("private-notes" in n or "sdd.local" in n or "/.env" in n or "/build/" in n or "CLAUDE.md" in n or "response.md" in n for n in names)
        archive.extractall(moved)
    root = moved / "camera-hal-sdd-generator"
    assert (root / "AGENTS.md").read_text() == "Internal destinations only."
    assert not (root / ".git").exists()
    assert verifier.verify(root)["source_commit"] == info["source_commit"]
    assert [p.name for p in root.glob("START_PROMPT*.txt")] == ["START_PROMPT.txt"]
    assert (root / "START_PROMPT.txt").read_bytes() == builder.start_prompt(
        (root / "docs/inhouse/package.md").read_text(encoding="utf-8"))
    result = subprocess.run([sys.executable, str(root / "tools/verify_import.py")], cwd=tmp_path, capture_output=True)
    assert result.returncode == 0, result.stdout
    # Run outside the package, without installing it, and retain a failed CLI exit.
    result = subprocess.run([sys.executable, str(root / "tools/run_sdd.py"), "--fail"], cwd=tmp_path, capture_output=True)
    assert result.returncode == 7, result.stderr
    with pytest.raises(ValueError, match="already exists"):
        builder.build(kit_repo, first)


@pytest.mark.parametrize("name", ["START.md", "START_PROMPT.txt"])
def test_startup_files_are_committed_and_verified(kit_repo, tmp_path, name):
    (kit_repo / builder.START_FILES[name]).write_text("PRIVATE EDIT", encoding="utf-8")
    archive = tmp_path / "kit.zip"
    builder.build(kit_repo, archive)
    with zipfile.ZipFile(archive) as source:
        source.extractall(tmp_path)
    root = tmp_path / builder.PREFIX
    path = tmp_path / name
    assert b"PRIVATE EDIT" not in path.read_bytes()
    verifier.verify(root)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match=name):
        verifier.verify(root)
    path.unlink()
    with pytest.raises(ValueError, match=name):
        verifier.verify(root)


def test_import_rejects_modified_missing_and_added_files_then_recovers(kit_repo, tmp_path):
    archive = tmp_path / "kit.zip"
    builder.build(kit_repo, archive)
    with zipfile.ZipFile(archive) as source:
        source.extractall(tmp_path / "unpacked")
    root = tmp_path / "unpacked/camera-hal-sdd-generator"
    target = root / "examples/inhouse-template/sdd.yaml"
    original = target.read_bytes()
    target.write_bytes(b"changed")
    with pytest.raises(ValueError, match="missing/changed"):
        verifier.verify(root)
    target.unlink()
    with pytest.raises(ValueError, match="missing/changed"):
        verifier.verify(root)
    target.write_bytes(original)
    added = root / "unexpected.txt"
    added.write_text("unexpected")
    with pytest.raises(ValueError, match="unexpected"):
        verifier.verify(root)
    added.unlink()
    assert verifier.verify(root)["verified_files"] > 0
    manifest = json.loads((root / "IMPORT-MANIFEST.json").read_text(encoding="utf-8"))
    manifest["files"]["../outside"] = "0" * 64
    (root / "IMPORT-MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="Unsafe"):
        verifier.verify(root)


def test_links_to_excluded_records_point_to_the_packaged_public_commit():
    archived = {"docs/a/guide.md", "docs/a/kept.json", "examples/v/runs/r/result.json", "examples/v/runs/r/x.json",
                "examples/v/mixed/kept.md", "examples/v/mixed/raw/one.json"}
    packaged = {"docs/a/guide.md", "docs/a/kept.json", "examples/v/mixed/kept.md"}
    text = ("[raw](../../examples/v/runs/r/result.json#L2) [kept](kept.json) [dir](../../examples/v/runs/r)\n"
            "[mixed](../../examples/v/mixed) [web](https://example.invalid/x) [self](#top) [gone](missing.md)\n"
            "[ref]: ../../examples/v/runs/r/x.json\n"
            "```text\n[fenced](../../examples/v/runs/r/result.json)\n```\n")
    pinned, count = builder.pin_excluded_links("docs/a/guide.md", text, packaged, archived, "abc123",
                                                "https://host.invalid/o/r")
    base = "https://host.invalid/o/r"
    assert count == 3
    assert f"[raw]({base}/blob/abc123/examples/v/runs/r/result.json#L2)" in pinned
    assert f"[dir]({base}/tree/abc123/examples/v/runs/r)" in pinned
    assert f"[ref]: {base}/blob/abc123/examples/v/runs/r/x.json" in pinned
    # Packaged targets, partly packaged directories, URLs, anchors, broken links and code stay as written.
    for kept in ("[kept](kept.json)", "[mixed](../../examples/v/mixed)", "[web](https://example.invalid/x)",
                 "[self](#top)", "[gone](missing.md)", "[fenced](../../examples/v/runs/r/result.json)"):
        assert kept in pinned


def test_real_package_has_no_relative_links_to_excluded_records(tmp_path):
    archive = tmp_path / "kit.zip"
    info = builder.build(ROOT, archive)
    with zipfile.ZipFile(archive) as kit:
        manifest = json.loads(kit.read(builder.PREFIX + "IMPORT-MANIFEST.json"))
        docs = {n[len(builder.PREFIX):]: kit.read(n).decode("utf-8") for n in kit.namelist()
                if n.startswith(builder.PREFIX) and n.endswith(".md")}
    archived = set(subprocess.check_output(["git", "-C", str(ROOT), "ls-tree", "-r", "--name-only",
                                            info["source_commit"]], text=True).splitlines())
    for name, text in docs.items():
        assert builder.pin_excluded_links(name, text, docs.keys() | manifest["files"].keys(), archived,
                                          info["source_commit"])[1] == 0, name
    pinned = manifest["pinned_public_links"]
    assert pinned["base"].endswith(f"/blob/{info['source_commit']}/")
    # Root documents keep pointing at the packaged import-agent AGENTS.md.
    assert "README.md" not in pinned["files"] and "](AGENTS.md)" in docs["README.md"]


def test_dependency_list_contains_locked_runtime_browser_and_test_closure():
    lines = builder.requirements((ROOT / "uv.lock").read_bytes()).decode().splitlines()
    pins = {line.split("==")[0] for line in lines if not line.startswith("#")}
    assert {"libclang", "markdown", "pymdown-extensions", "pyyaml", "tzdata", "pytest", "pluggy", "packaging"} <= pins
    assert {"playwright", "greenlet"} <= pins
    assert not {"pikepdf", "pypdfium2"} & pins
    assert "mkdocs-material" not in pins
    assert not any("http" in line or line.startswith("-e") for line in lines)


def test_shared_prompt_includes_all_cli_choices():
    guide = (ROOT / "docs/inhouse/package.md").read_text(encoding="utf-8")
    prompt = builder.start_prompt(guide)
    assert builder.start_prompt(guide.replace("\n", "\r\n")) == prompt
    assert "문서 생성·번역 CLI: <hermes | opencode | claude | codex;" in prompt.decode()
    # A missing/ambiguous authoring block must fail packaging, not publish stale text.
    for broken in ("", guide + "\n## 시작 프롬프트\n", guide.replace("```text", "```bash")):
        with pytest.raises(ValueError, match="Expected"):
            builder.start_prompt(broken)


@pytest.mark.parametrize("profile", ["weekly", "runtime", "developer"])
def test_real_import_runs_task_navigation(tmp_path, profile):
    """Run only the committed ZIP's code/configuration, without its Git history."""
    import yaml
    archive = tmp_path / 'kit.zip'
    info = builder.build(ROOT, archive, profile=profile)
    with zipfile.ZipFile(archive) as source:
        source.extractall(tmp_path / 'import')
    kit = tmp_path / 'import/camera-hal-sdd-generator'
    guide = (kit.parent / "START.md").read_text(encoding="utf-8")
    assert info["source_commit"] in guide and f"verified_files = {info['payload_files']}" in guide
    assert "START.md" in (kit.parent / "START_PROMPT.txt").read_text(encoding="utf-8")
    for link in builder.LINK.finditer(guide):
        assert (kit.parent / link.group(2)).is_file(), link.group(2)
    assert not (kit / '.git').exists()
    for rel in ('src/sdd/generated_visuals.py', 'tools/evaluate_visuals.py', 'examples/inhouse-template/config/visuals.yaml'):
        assert (kit / rel).is_file()
    assert verifier.verify(kit)['source_commit'] == info['source_commit']
    assert 'nav_section' in (kit / 'AGENTS.md').read_text(encoding='utf-8')
    # A real source checkout is separate from the imported generator. No
    # private source, libcamera structure or invented evidence is used.
    source = tmp_path / 'hal'
    shutil.copytree(kit / 'examples/mini-hal', source)
    subprocess.run(['git', 'init', '-q', str(source)], check=True)
    subprocess.run(['git', '-C', str(source), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(source), '-c', 'user.name=Test',
                    '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'source'], check=True)
    commit = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    project = tmp_path / 'project'
    project.mkdir()
    sections = yaml.safe_load((source / 'config/reader-sections.yaml').read_text(encoding='utf-8'))
    template = yaml.safe_load((kit / 'examples/inhouse-template/config/sections.yaml').read_text(encoding='utf-8'))
    roles = {s['reader_profile']: s for s in template['sections'] if s.get('reader_profile')}
    for section in sections['sections']:
        section.update({k: roles[section['reader_profile']][k] for k in ('group', 'nav_section')})
    (project / 'sections.yaml').write_text(yaml.safe_dump(sections, allow_unicode=True), encoding='utf-8')
    cfg = {
        'source': {'root': str(source), 'compile_commands': str(source / 'compile_commands.json')},
        'output': {'facts_dir': 'facts', 'sdd_dir': 'sdd'},
        'paths': {'sections_file': 'sections.yaml', 'prompts': str(kit / 'prompts'),
                  'templates': str(kit / 'templates'), 'style': str(kit / 'style')},
        'agent': {'kind': 'dry-run'}, 'documentation': {'enabled': True},
        'site': {'nav_groups': ['For Vendors', 'For Developers'],
                 'mermaid': 'https://assets.internal.invalid/mermaid.mjs'},
    }
    config = project / 'sdd.yaml'
    checks = project / 'checks.json'
    shutil.copyfile(source / 'config/reader-checks.ko.json', checks)
    cfg['site']['reader_checks'] = checks.name
    config.write_text(yaml.safe_dump(cfg), encoding='utf-8')
    bootstrap = (
        'import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); '
        'from sdd.config import load; from sdd.evidence import collect; '
        'from sdd.facts.model import KnowledgeModel; '
        'cfg=load(Path(sys.argv[2])); model=KnowledgeModel(meta={"source_commit":sys.argv[3]}); '
        'collect(cfg,model); '
        'assert all(r["status"]=="available" for r in model.evidence.values()); model.save(cfg.facts_path)'
    )
    subprocess.run([sys.executable, '-c', bootstrap, str(kit / 'src'), str(config), commit],
                   cwd=project, check=True, capture_output=True)
    for command in ('generate', 'audit-docs', 'export-site', 'verify-site'):
        result = subprocess.run([sys.executable, str(kit / 'tools/run_sdd.py'), '--config', str(config), command],
                                cwd=project, capture_output=True)
        assert result.returncode == 0, (command, result.stdout, result.stderr)
    site = project / 'build/site'
    page = (site / 'vendor-contract.html').read_text(encoding='utf-8')
    assert all(f'<summary>{task}</summary>' in page for task in ('도입 판단', '연동 구현', '구조 이해'))
    assert page.count('<details class="nav-section" data-nav-id=') == 3
    manifest = (site / 'site-manifest.json').read_bytes()
    result = subprocess.run([sys.executable, str(kit / 'tools/run_sdd.py'), '--config', str(config), 'export-site'],
                            cwd=project, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert (site / 'site-manifest.json').read_bytes() == manifest
    import hashlib
    assert json.loads(manifest)['inputs']['reader_checks'] == hashlib.sha256(checks.read_bytes()).hexdigest()
    assert not (site / checks.name).exists()
    checks.write_text(checks.read_text('utf8').replace('sendResult()', 'missingResult()'), 'utf8')
    for command in ('verify-site', 'export-site'):
        failed = subprocess.run([sys.executable, str(kit / 'tools/run_sdd.py'), '--config', str(config), command],
                                cwd=project, capture_output=True)
        assert failed.returncode != 0 and (b'changed' if command == 'verify-site' else b'missingResult') in (
            failed.stdout + failed.stderr)
        assert (site / 'site-manifest.json').read_bytes() == manifest


def test_runtime_is_self_contained_and_omits_public_project(tmp_path):
    out = tmp_path / "runtime.zip"
    result = subprocess.run([sys.executable, str(ROOT / "tools/build_inhouse_package.py"),
                             "--out", str(out)], check=True, capture_output=True)
    with zipfile.ZipFile(out) as z:
        manifest = json.loads(z.read(builder.PREFIX + "IMPORT-MANIFEST.json"))
        assert manifest["profile"] == "runtime"
        assert json.loads(result.stdout)["source_commit"] == manifest["source_commit"]
        files = set(manifest["files"])
        assert {"src/sdd/weekly.py", "examples/inhouse-template/weekly.yaml",
                "docs/inhouse/weekly.md", "tools/run_sdd.py"} <= files
        assert not any(f.startswith(("tests/", "ci/", "examples/libcamera/", "docs/records/",
                                     "docs/libcamera/", "docs/inhouse/records/")) for f in files)
        pins = z.read(builder.PREFIX + "requirements-inhouse.txt").decode()
        assert "playwright==" in pins and "pytest==" not in pins
    repeat = tmp_path / "repeat.zip"
    builder.build(ROOT, repeat, profile="runtime")
    assert out.read_bytes() == repeat.read_bytes()


def test_weekly_kit_retains_cli_and_revision_without_trial_entry_points(tmp_path):
    out = tmp_path / "weekly.zip"
    builder.build(ROOT, out, profile="weekly")
    with zipfile.ZipFile(out) as z:
        files = json.loads(z.read(builder.PREFIX + "IMPORT-MANIFEST.json"))["files"]
        assert "src/sdd/evaluate_pipeline.py" not in files
        assert "src/sdd/design_study/replay_cost.py" not in files
        assert "src/sdd/design_study/revise.py" in files
        z.extractall(tmp_path)
    kit = tmp_path / builder.PREFIX
    for module in ("sdd.weekly", "sdd.design_study.revise", "sdd.design_study"):
        result = subprocess.run([sys.executable, "-B", "-m", module, "--help"],
                                cwd=kit / "src", capture_output=True)
        assert result.returncode == 0, result.stderr


def test_kit_rejects_a_missing_wheel_editorial_resource(kit_repo, tmp_path):
    (kit_repo / "pyproject.toml").write_text(
        '[tool.hatch.build.targets.wheel.force-include]\n'
        '"skills/example/SKILL.md" = "sdd/reading_skills/example/SKILL.md"\n', encoding="utf8")
    subprocess.run(["git", "-C", str(kit_repo), "add", "pyproject.toml"], check=True)
    subprocess.run(["git", "-C", str(kit_repo), "-c", "user.name=Test", "-c",
                    "user.email=test@example.invalid", "commit", "-qm", "incomplete"], check=True)
    with pytest.raises(ValueError, match="skills/example/SKILL.md"):
        builder.build(kit_repo, tmp_path / "bad.zip")
