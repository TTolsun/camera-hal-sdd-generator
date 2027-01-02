"""Resumable scheduled publication. Scheduling and deployment are explicit adapters."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import uuid
from pathlib import Path

from . import approvals, source_git, update
from .export_site import export_site
from .facts.model import KnowledgeModel
from .locking import locked
from .state_io import save
from .site_build import MANIFEST, verify_site
from .config import cron
from .publish_site import check_destination, deployment, validate


def _settings(cfg):
    opts, pub = cfg.automation.publication_options()
    if not isinstance(pub.get("browser", False), bool):
        raise ValueError("publish.browser는 true 또는 false로 지정하세요.")
    dest = cfg.root / pub["destination"]
    out = dest.resolve()
    check_destination(out)
    if dest.is_symlink():
        raise ValueError("게시 경로는 Git 작업본 밖의 전용 폴더여야 합니다.")
    for protected in (cfg.source_root, cfg.root, cfg.sdd_dir, cfg.facts_dir, cfg.build_dir):
        protected = protected.resolve()
        if out.is_relative_to(protected) or protected.is_relative_to(out):
            raise ValueError("게시 디렉터리와 소스·설정·원고·facts 경로를 분리하세요.")
    if not opts.get("to") or not isinstance(opts["to"], str) or opts["to"].startswith("-"):
        raise ValueError("automation.to에 추적할 ref를 명시하세요.")
    return opts, pub, out


def _hook(command, job, out, timeout, root):
    env = dict(os.environ, SDD_SOURCE_COMMIT=job["target"], SDD_SITE_DIR=str(out),
               SDD_BUILD_ID=job["build_id"])
    try:
        subprocess.run(command, cwd=root, env=env, check=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("배포/확인 명령의 실행 시간이 초과됐습니다.") from exc


def run(cfg):
    with locked(cfg.build_dir / "automation.lock"):
        opts, pub, out = _settings(cfg)
        path = cfg.build_dir / "automation-state.json"
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": 1}
        if state.get("schema") != 1:
            raise ValueError("지원하지 않는 automation state schema입니다.")
        # A pending publication cannot silently switch destination or source.
        identity = hashlib.sha256(json.dumps({"options": {k: v for k, v in opts.items() if k != "schedule"}, "source": str(cfg.source_root),
                                             "documentation": cfg.raw.get("documentation", {}),
                                             "site": cfg.raw.get("site", {}),
                                             "destination": str(out)}, sort_keys=True).encode()).hexdigest()
        job = state.get("pending")
        if job and job.get("phase") not in {"update", "idle", "build", "copy", "deploy", "verify"}:
            raise ValueError("지원하지 않는 게시 단계입니다.")
        if job and job["identity"] != identity:
            raise RuntimeError("미완료 작업의 설정이 바뀌었습니다. 기존 설정으로 먼저 재개하세요.")
        if not job:
            if opts.get("fetch", True):
                source_git.fetch(cfg.source_root)
            target = source_git.resolve_commit(cfg.source_root, opts["to"])
            job = {"identity": identity, "target": target, "phase": "update"}
            if opts.get("idle_review", {}).get("enabled"):
                job["idle_allowed"] = update._baseline(cfg, update.load_state(cfg)) == target
                job["idle_job"] = uuid.uuid4().hex
            state["pending"] = job
            save(path, state)
        try:
            return _resume(cfg, opts, pub, out, path, state, job)
        except Exception as exc:
            state["error"] = str(exc)
            save(path, state)
            raise


def _resume(cfg, opts, pub, out, path, state, job):
    def phase(name):
        job["phase"] = name
        state.pop("error", None)
        save(path, state)

    if job["phase"] == "update":
        from .document_health import prepare
        prepare(cfg)
        def generate(config, model, report):
            if opts.get("hermes", {}).get("enabled", False):
                from .hermes_review import revise
                revise(config, model, report, opts["hermes"])
            update._default_generate(config, model, report)
        result = update.run_update(cfg, to=job["target"], steps=update.Steps(generate=generate))
        if result.exit_code:
            state["error"] = result.stopped_reason
            save(path, state)
            return result.exit_code
        if update._needs_review_pages(cfg, approvals.load(cfg)):
            raise RuntimeError("needs-review 문서가 남아 있어 게시하지 않습니다.")
        if KnowledgeModel.load(cfg.facts_path).meta.get("source_commit") != job["target"]:
            raise RuntimeError("facts가 이번 게시 대상 커밋과 다릅니다.")
        phase("idle" if job.get("idle_allowed") else "build")
    if job["phase"] == "idle":
        from .idle_review import run as review_omissions
        job["idle_result"] = review_omissions(cfg, job["target"], job["idle_job"])
        print("누락 점검: " + json.dumps(job["idle_result"], ensure_ascii=False))
        phase("build")
    if job["phase"] == "build":
        from .document_health import enforce
        job["document_health"] = enforce(cfg)
        # Build outside Git first. On failure the existing published tree is preserved.
        staged = export_site(cfg, out=cfg.build_dir / "automation-site")
        verify_site(staged)
        manifest = json.loads((staged / MANIFEST).read_text(encoding="utf-8"))
        job["build_id"] = manifest["build_id"]
        phase("copy")
    staged = cfg.build_dir / "automation-site"
    from .reader_checks import verify_configured
    verify_configured(cfg, staged)
    with deployment(staged, out) as replace:
        if job["phase"] == "copy":
            replace(bilingual=False, expected=job["build_id"], browser=pub.get("browser", False))
            phase("deploy")
        if validate(out, bilingual=False) != job["build_id"]:
            raise RuntimeError("게시 대기 중인 산출물이 변경됐습니다.")
        timeout = int(pub.get("timeout_sec", 900))
        if job["phase"] == "deploy":
            if pub.get("deploy_command"):
                _hook(pub["deploy_command"], job, out, timeout, cfg.root)
            phase("verify")
        if job["phase"] == "verify":
            _hook(pub["verify_command"], job, out, timeout, cfg.root)
            if validate(out, bilingual=False) != job["build_id"]:
                raise RuntimeError("게시 확인 중 산출물이 변경됐습니다.")
            from .document_health import checkpoint
            checkpoint(cfg, job.get("document_health"))
            state["last_published"] = {k: job[k] for k in ("target", "build_id", "identity")}
            state.pop("pending")
            state.pop("error", None)
            save(path, state)
            print(f"게시 확인 완료: {job['target']} ({job['build_id']})")
        return 0
