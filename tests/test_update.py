"""증분 자동 갱신: 순서 보장, 실패 후 재개, 사람 리뷰 관문."""

import subprocess
import shutil
import json
from pathlib import Path

import pytest

from sdd import approvals, update
from sdd.facts.model import KnowledgeModel
from sdd.source_git import resolve_commit


def _git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture(scope="module")
def source_history(tmp_path_factory):
    repo = tmp_path_factory.mktemp("source-history")
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "테스트")
    shas = []
    for i in range(4):
        (repo / "a.txt").write_text(f"내용 {i}\n", encoding="utf-8")
        _git(repo, "add", "a.txt")
        _git(repo, "commit", "-q", "-m", f"c{i}")
        shas.append(resolve_commit(repo, "HEAD"))
    return repo, tuple(shas)


@pytest.fixture
def source_repo(tmp_cfg, source_history):
    repo, shas = source_history
    # Keep a private working tree, index, refs and object store for each update.
    shutil.copytree(repo, tmp_cfg.source_root, dirs_exist_ok=True)
    return list(shas)


def _steps(order: list[str]):
    def fake_extract(cfg):
        sha = resolve_commit(cfg.source_root, "HEAD")
        model = KnowledgeModel(meta={"source_commit": sha})
        model.save(cfg.facts_path)
        order.append(sha)
        return model

    return update.Steps(prepare_compdb=lambda cfg, sha: None, extract=fake_extract,
                        generate=lambda cfg, model, report: None)


def _seed_baseline(cfg, sha):
    KnowledgeModel(meta={"source_commit": sha}).save(cfg.facts_path)


def test_save_state_preserves_order_format_schema_and_none_return(tmp_cfg):
    state = {"schema": 1, "last_done": "완료", "failed": {"z": "실패", "a": "다음"}}
    assert update.save_state(tmp_cfg, state) is None
    expected = json.dumps(state, ensure_ascii=False, indent=1) + "\n"
    assert update.state_path(tmp_cfg).read_bytes() == expected.encode("utf-8")
    assert update.load_state(tmp_cfg) == state


def test_save_state_failure_keeps_previous_checkpoint(tmp_cfg, monkeypatch):
    old = {"schema": 1, "last_done": "previous", "failed": {}}
    update.save_state(tmp_cfg, old)
    path = update.state_path(tmp_cfg)
    original = path.read_bytes()

    def fail(temporary, destination):
        raise OSError("replace failed")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="replace failed"):
        update.save_state(tmp_cfg, {"schema": 1, "last_done": "new", "failed": {}})
    assert path.read_bytes() == original
    assert list(path.parent.glob(".update-state.json.*.tmp")) == []


@pytest.mark.parametrize('mode', ['valid', 'stale', 'missing', 'failure'])
def test_external_extraction_stages_and_checks_commit(tmp_cfg, source_repo, mode):
    import sys
    _seed_baseline(tmp_cfg, source_repo[0])
    original = tmp_cfg.facts_path.read_bytes()
    code = "import os,json,pathlib; p=pathlib.Path(os.environ['SDD_FACTS_OUTPUT']); "
    if mode == 'failure':
        code += "p.write_text('partial'); raise SystemExit(1)"
    elif mode == 'missing':
        code += 'pass'
    else:
        commit = "os.environ['SDD_SOURCE_COMMIT']" if mode == 'valid' else repr(source_repo[0])
        code += f"p.write_text(json.dumps({{'meta':{{'source_commit':{commit}}}}}))"
    tmp_cfg.raw['update'] = {'extract_cmd': [sys.executable, '-c', code]}
    if mode == 'valid':
        assert update.Steps().extract(tmp_cfg).meta['source_commit'] == source_repo[-1]
    else:
        with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
            update.Steps().extract(tmp_cfg)
        assert tmp_cfg.facts_path.read_bytes() == original


def test_document_health_failure_retries_same_commit_without_advancing_baseline(tmp_cfg, source_repo):
    import yaml
    from sdd import document_health
    _seed_baseline(tmp_cfg, source_repo[0])
    tmp_cfg.raw["documentation"] = {"enabled": True, "limits": {"max_growth_ratio": 1.5}}
    tmp_cfg.sections_file.write_text(yaml.safe_dump({"sections": [
        {"id": "overview", "kind": "prose", "output": "overview.md"}]}))
    tmp_cfg.sdd_dir.mkdir()
    page = tmp_cfg.sdd_dir / "overview.md"
    page.write_text(f"---\nsource_commit: {source_repo[0]}\n---\n\n" + "short " * 180)
    ledger = approvals.load(tmp_cfg)
    approvals.record_finding(ledger, "no-extracted-entity:file:a.txt", "accepted", by="reviewer")
    approvals.save(tmp_cfg, ledger)
    order = []
    steps = _steps(order)
    def generate(cfg, model, report):
        page.write_text(f"---\nsource_commit: {model.meta['source_commit']}\n---\n\n" + "growth " * 1000)
    steps.generate = generate
    first = update.run_update(tmp_cfg, to=source_repo[1], steps=steps, log=lambda _: None)
    assert first.exit_code == 1
    before = document_health.baseline(tmp_cfg)
    again = update.run_update(tmp_cfg, to=source_repo[1], steps=steps, log=lambda _: None)
    assert again.exit_code == 1 and again.processed == []
    assert order == [source_repo[1], source_repo[1]]
    assert document_health.baseline(tmp_cfg) == before
    assert update.load_state(tmp_cfg)["last_done"] == ""


def test_승인되지_않은_범위_항목은_생성_전에_멈춘다(tmp_cfg, source_repo):
    _seed_baseline(tmp_cfg, source_repo[0])
    result = update.run_update(tmp_cfg, steps=_steps([]), log=lambda _: None)
    assert result.exit_code == 2
    assert result.processed == []
    assert update.load_state(tmp_cfg)["last_done"] == ""     # 실패한 커밋을 완료로 적지 않는다
    assert (tmp_cfg.build_dir / "impact-review.md").exists()


def test_장부_승인_후_커밋을_오래된_것부터_차례로_처리한다(tmp_cfg, source_repo):
    _seed_baseline(tmp_cfg, source_repo[0])
    ledger = approvals.load(tmp_cfg)
    approvals.record_finding(ledger, "no-extracted-entity:file:a.txt", "accepted", by="검토자")
    approvals.save(tmp_cfg, ledger)
    order: list[str] = []
    result = update.run_update(tmp_cfg, steps=_steps(order), log=lambda _: None)
    assert result.exit_code == 0
    assert order == source_repo[1:]                          # 오래된 커밋부터, 건너뛰지 않고
    assert update.load_state(tmp_cfg)["last_done"] == source_repo[-1]
    # 소비한 기준 facts 사본은 정리해서 장기 운영에서 쌓이지 않게 한다.
    assert list(tmp_cfg.build_dir.glob("facts-*.json")) == []
    # 재실행은 새 커밋이 없으므로 아무것도 하지 않는다.
    again = update.run_update(tmp_cfg, steps=_steps(order), log=lambda _: None)
    assert again.processed == [] and order == source_repo[1:]


def test_실패한_커밋은_기록되고_다음_실행이_같은_커밋부터_재시도한다(tmp_cfg, source_repo):
    _seed_baseline(tmp_cfg, source_repo[0])
    ledger = approvals.load(tmp_cfg)
    approvals.record_finding(ledger, "no-extracted-entity:file:a.txt", "accepted", by="검토자")
    approvals.save(tmp_cfg, ledger)
    calls = {"n": 0}
    order: list[str] = []
    good = _steps(order)

    def failing_extract(cfg):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("파싱 실패")
        return good.extract(cfg)

    steps = update.Steps(prepare_compdb=lambda cfg, sha: None, extract=failing_extract,
                         generate=lambda cfg, model, report: None)
    result = update.run_update(tmp_cfg, steps=steps, log=lambda _: None)
    assert result.exit_code == 1
    state = update.load_state(tmp_cfg)
    assert state["last_done"] == source_repo[1]              # 성공한 곳까지만
    assert source_repo[2] in state["failed"]
    # 재시도: 같은 커밋부터 이어서 끝까지 처리하고 실패 기록을 지운다.
    result = update.run_update(tmp_cfg, steps=steps, log=lambda _: None)
    assert result.exit_code == 0
    state = update.load_state(tmp_cfg)
    assert state["last_done"] == source_repo[-1]
    assert state["failed"] == {}
    assert order == source_repo[1:]


def test_소스에_커밋되지_않은_변경이_있으면_시작하지_않는다(tmp_cfg, source_repo):
    (tmp_cfg.source_root / "a.txt").write_text("작업 중\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="커밋되지 않은 변경"):
        update.run_update(tmp_cfg, steps=_steps([]), log=lambda _: None)


def test_생성_결과가_needs_review_이면_다음_커밋으로_가지_않는다(tmp_cfg, source_repo):
    _seed_baseline(tmp_cfg, source_repo[0])
    ledger = approvals.load(tmp_cfg)
    approvals.record_finding(ledger, "no-extracted-entity:file:a.txt", "accepted", by="검토자")
    approvals.save(tmp_cfg, ledger)
    order: list[str] = []
    base = _steps(order)

    def generate_needs_review(cfg, model, report):
        tmp_cfg.sdd_dir.mkdir(parents=True, exist_ok=True)
        (tmp_cfg.sdd_dir / "overview.md").write_text(
            "---\nstatus: needs-review\n---\n\n# 개요\n", encoding="utf-8")

    steps = update.Steps(prepare_compdb=lambda cfg, sha: None, extract=base.extract,
                         generate=generate_needs_review)
    result = update.run_update(tmp_cfg, steps=steps, log=lambda _: None)
    assert result.exit_code == 3
    assert result.processed == [source_repo[1]]              # 생성까지 마친 커밋은 완료로 남긴다
    assert update.load_state(tmp_cfg)["last_done"] == source_repo[1]
    assert "needs-review" in result.stopped_reason
    # 검토 없이 재실행하면 시작 관문이 막는다. 커밋을 더 처리하지 않는다.
    again = update.run_update(tmp_cfg, steps=steps, log=lambda _: None)
    assert again.exit_code == 3 and again.processed == []
    assert update.load_state(tmp_cfg)["last_done"] == source_repo[1]
    # 사람이 검토하고 승인을 기록하면 관문이 열린다.
    page = tmp_cfg.sdd_dir / "overview.md"
    approvals.approve_page(ledger, "overview.md", page.read_text(encoding="utf-8"), by="검토자")
    approvals.save(tmp_cfg, ledger)
    # 재생성된 본문이 승인 시점과 같으므로 승인이 유지되어 남은 커밋을 끝까지 처리한다.
    resumed = update.run_update(tmp_cfg, steps=steps, log=lambda _: None)
    assert resumed.processed == source_repo[2:]
    assert update.load_state(tmp_cfg)["last_done"] == source_repo[-1]


def test_기준이_이력에서_사라지면_전체_재처리_대신_중단한다(tmp_cfg, source_repo):
    _seed_baseline(tmp_cfg, source_repo[0])
    update.save_state(tmp_cfg, {"schema": 1, "last_done": "f" * 40, "failed": {}})
    with pytest.raises(RuntimeError, match="조상이 아닙니다"):
        update.run_update(tmp_cfg, steps=_steps([]), log=lambda _: None)


def test_기준선을_다시_추출하면_보관한_옛_사본_대신_새_facts_를_기준으로_쓴다(tmp_cfg, source_repo):
    old = KnowledgeModel(meta={"source_commit": source_repo[0], "translation_units": 1})
    old.save(tmp_cfg.build_dir / f"facts-{source_repo[0][:12]}.json")        # 빌드 범위를 넓히기 전 사본
    KnowledgeModel(meta={"source_commit": source_repo[0], "translation_units": 2}).save(tmp_cfg.facts_path)
    ledger = approvals.load(tmp_cfg)
    approvals.record_finding(ledger, "no-extracted-entity:file:a.txt", "accepted", by="검토자")
    approvals.save(tmp_cfg, ledger)
    seen = []
    steps = _steps([])
    def generate(cfg, model, report):
        seen.append(report.coverage["baseline_available"])
    steps.generate = generate
    original = update.impact_mod.compute
    def compute(cfg, model, files, base, head, base_model=None, **kw):
        seen.append(base_model.meta.get("translation_units"))
        return original(cfg, model, files, base, head, base_model, **kw)
    update.impact_mod.compute, saved = compute, update.impact_mod.compute
    try:
        update.run_update(tmp_cfg, to=source_repo[1], steps=steps, log=lambda _: None)
    finally:
        update.impact_mod.compute = saved
    assert seen[0] == 2


def test_빌드가_만든_추적되지_않은_compile_db_는_작업_트리_검사에서_뺀다(tmp_cfg, source_repo):
    (tmp_cfg.source_root / "compile_commands.json").write_text("[]", encoding="utf-8")
    _seed_baseline(tmp_cfg, source_repo[-1])
    update.run_update(tmp_cfg, steps=_steps([]), log=lambda _: None)
    (tmp_cfg.source_root / "other.txt").write_text("x", encoding="utf-8")
    with pytest.raises(RuntimeError, match="커밋되지 않은 변경"):
        update.run_update(tmp_cfg, steps=_steps([]), log=lambda _: None)


def test_compdb_cmd_가_없으면_ndk_설정으로_db_를_다시_만든다(tmp_cfg, monkeypatch):
    from sdd import compdb
    calls = []
    monkeypatch.setattr(compdb, "generate_with_ndk", lambda cfg: calls.append(cfg))
    tmp_cfg.ndk_build["enabled"] = True
    update._run_compdb_cmd(tmp_cfg)
    assert calls == [tmp_cfg]


def test_같은_설정의_update_가_실행_중이면_두_번째_실행을_거부한다(tmp_cfg, source_repo):
    from sdd.locking import locked
    with locked(tmp_cfg.build_dir / "update.lock"):
        with pytest.raises(RuntimeError, match="이미 실행 중"):
            update.run_update(tmp_cfg, steps=_steps([]), log=lambda _: None)
