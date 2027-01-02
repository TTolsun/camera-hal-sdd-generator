import hashlib
import json
import shutil

import pytest
import yaml

from sdd import evidence, idle_review, update
from sdd.facts.model import KnowledgeModel
from sdd.impact import ImpactReport
from test_automation import git, init, pipeline, seed


@pytest.fixture(scope='module')
def idle_history(tmp_path_factory):
    repo = tmp_path_factory.mktemp('idle-history')
    init(repo)
    text = "// BEGIN existing contract END\n// CANCEL_BEGIN pending requests are cancelled CANCEL_END\n"
    text += "class Camera { public: void cancel() {} void stop() { cancel(); } };\n"
    (repo / "api.cpp").write_text(text)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "contracts")
    return repo, git(repo, "rev-parse", "HEAD")


@pytest.fixture
def idle_case(tmp_cfg, idle_history):
    cfg = tmp_cfg
    repo, target = idle_history
    shutil.copytree(repo, cfg.source_root, dirs_exist_ok=True)
    section = {"id": "api", "kind": "prose", "title": "API 계약", "watch": ["api.cpp"],
        "next": {"title": "API 계약", "link": "api.md"},
        "design_requirements": [{"id": "existing", "question": "기존 계약은 무엇입니까?"}],
        "design_topics": [{"id": "existing", "title": "기존 계약", "question": "기존 계약은 무엇입니까?",
            "sources": [{"id": "src", "file": "api.cpp", "start": "BEGIN existing", "end": "END",
                         "sha256": hashlib.sha256(b"BEGIN existing contract END").hexdigest()}],
            "statements": [{"text": "기존 계약을 유지합니다.", "covers": ["existing"], "evidence": ["src"]}]}]}
    cfg.sections_file.write_text(yaml.safe_dump({"sections": [section]}, allow_unicode=True), encoding="utf-8")
    cfg.scenarios_file.write_text("scenarios: []\n")
    cfg.raw["automation"] = {"idle_review": {"enabled": True}, "hermes": {"enabled": True}}
    model = KnowledgeModel(meta={"source_commit": target})
    evidence.collect(cfg, model)
    model.save(cfg.facts_path)
    update._default_generate(cfg, model, ImpactReport(target, target, sections={"api": ["baseline"]}))
    return cfg, target


def proposal():
    return {"kind": "add_topic", "section": "api", "reason": "취소 계약이 설명되지 않았습니다.",
        "maintenance": {"goal": "frame", "loss": "대기 요청의 최종 상태를 알 수 없습니다.",
                        "alternative": "기존 계약에는 종료 분기나 이를 설명하는 연결 대상이 없습니다."},
        "requirement": {"id": "cancel", "question": "대기 중인 요청은 어떻게 종료됩니까?"},
        "topic": {"id": "cancel", "title": "요청 취소", "question": "대기 중인 요청은 어떻게 종료됩니까?",
            "sources": [{"id": "cancel", "file": "api.cpp", "start": "CANCEL_BEGIN", "end": "CANCEL_END"}],
            "statements": [{"text": "대기 중인 요청은 취소됩니다.", "evidence": ["cancel"], "covers": ["cancel"]}]}}


def test_idle_adds_one_topic_and_does_not_repeat(idle_case, monkeypatch):
    cfg, target = idle_case
    calls = []
    monkeypatch.setattr(idle_review, "_ask", lambda *a: (calls.append(1) or proposal()))
    result = idle_review.run(cfg, target, "job1")
    assert result["status"] == "applied"
    assert result["maintenance"] == proposal()["maintenance"]
    assert len(cfg.sections()) == 1
    assert len(cfg.sections()[0]["design_topics"]) == 2
    assert "대기 중인 요청은 취소됩니다." in (cfg.sdd_dir / "api.md").read_text(encoding="utf-8")
    assert idle_review.run(cfg, target, "job1")["status"] == "applied"
    assert idle_review.run(cfg, target, "job2")["status"] == "exhausted"
    assert calls == [1]
    assert not (cfg.sdd_dir / "approvals.json").exists()


@pytest.mark.parametrize("invalid", [None, {"goal": "coverage"}, {"loss": " "}, {"alternative": []}])
def test_feature_alone_cannot_expand_a_book(idle_case, monkeypatch, invalid):
    cfg, target = idle_case
    before = idle_review._snapshot(cfg)
    data = proposal()
    if invalid is None:
        data.pop("maintenance")
    else:
        data["maintenance"].update(invalid)
    monkeypatch.setattr(idle_review, "_ask", lambda *a: data)
    result = idle_review.run(cfg, target, "feature")
    assert result["status"] == "deferred" and "교체·통합" in result["reason"]
    assert idle_review._snapshot(cfg) == before


def test_interrupted_promotion_rechecks_product_assets(idle_case, monkeypatch):
    cfg, target = idle_case
    cfg.raw['products'] = {'file': 'products.yaml'}
    material = cfg.root / 'products.yaml'
    original_bytes = b'schema: 1\nproducts: []\nevidence: []\n'
    material.write_bytes(original_bytes)
    monkeypatch.setattr(idle_review, '_ask', lambda *a: proposal())
    copyfile = idle_review.shutil.copyfile
    def interrupt(src, dst, *args, **kwargs):
        if str(dst).endswith('scenarios.yaml.idle-tmp'):
            raise OSError('interrupted')
        return copyfile(src, dst, *args, **kwargs)
    monkeypatch.setattr(idle_review.shutil, 'copyfile', interrupt)
    with pytest.raises(OSError, match='interrupted'):
        idle_review.run(cfg, target, 'product-guard')
    material.write_bytes(original_bytes + b'# changed conditions input\n')
    monkeypatch.setattr(idle_review.shutil, 'copyfile', copyfile)
    monkeypatch.setattr(idle_review, '_ask', lambda *a: pytest.fail('Must resume without a new model call.'))
    with pytest.raises(RuntimeError, match='제품 입력 파일'):
        idle_review.run(cfg, target, 'product-guard')
    material.write_bytes(original_bytes)
    assert idle_review.run(cfg, target, 'product-guard')['status'] == 'applied'


@pytest.mark.parametrize("failure", ["foreign_section", "bad_evidence", "approval", "invalid_json"])
def test_rejected_proposals_preserve_inputs(idle_case, monkeypatch, failure):
    cfg, target = idle_case
    before = idle_review._snapshot(cfg)
    data = proposal()
    if failure == "foreign_section":
        data["section"] = "new-category"
    elif failure == "bad_evidence":
        data["topic"]["sources"][0]["start"] = "invented"
    elif failure == "approval":
        cfg.raw["site"] = {"require_approval": True}
    else:
        data = "not JSON object"
    monkeypatch.setattr(idle_review, "_ask", lambda *a: data)
    assert idle_review.run(cfg, target, "job1")["status"] == "deferred"
    assert idle_review._snapshot(cfg) == before
    assert idle_review.run(cfg, target, "job2")["status"] == "exhausted"


def test_no_gap_never_rewrites_manuscripts(idle_case, monkeypatch):
    cfg, target = idle_case
    before = idle_review._snapshot(cfg)
    monkeypatch.setattr(idle_review, "_ask", lambda *a: {"kind": "no_gap", "reason": "이미 설명했습니다."})
    assert idle_review.run(cfg, target, "job")["status"] == "checked"
    assert idle_review._snapshot(cfg) == before


def test_concurrent_edit_is_not_overwritten(idle_case, monkeypatch):
    cfg, target = idle_case
    def ask(*args):
        (cfg.sdd_dir / "api.md").write_text("user edit", encoding="utf-8")
        return proposal()
    monkeypatch.setattr(idle_review, "_ask", ask)
    assert idle_review.run(cfg, target, "job")["status"] == "deferred"
    assert (cfg.sdd_dir / "api.md").read_text() == "user edit"
    assert len(cfg.sections()[0]["design_topics"]) == 1


def test_interrupted_promotion_resumes_same_candidate(idle_case, monkeypatch):
    cfg, target = idle_case
    monkeypatch.setattr(idle_review, "_ask", lambda *a: proposal())
    original = idle_review.shutil.copyfile
    def copy(src, dst, *args, **kwargs):
        if str(dst).endswith("scenarios.yaml.idle-tmp"):
            raise OSError("interrupted")
        return original(src, dst, *args, **kwargs)
    monkeypatch.setattr(idle_review.shutil, "copyfile", copy)
    with pytest.raises(OSError, match="interrupted"):
        idle_review.run(cfg, target, "job")
    cfg.raw["site"] = {"require_approval": True}
    with pytest.raises(RuntimeError, match="설정이 바뀌었"):
        idle_review.run(cfg, target, "job")
    cfg.raw.pop("site")
    monkeypatch.setattr(idle_review.shutil, "copyfile", original)
    monkeypatch.setattr(idle_review, "_ask", lambda *a: pytest.fail("must resume without model"))
    assert idle_review.run(cfg, target, "job")["status"] == "applied"
    assert len(cfg.sections()[0]["design_topics"]) == 2


def test_automation_only_reviews_when_initial_queue_is_empty(pipeline, monkeypatch):
    from sdd import automation
    cfg, repo, remote, calls = pipeline
    cfg.raw["automation"].update(idle_review={"enabled": True}, hermes={"enabled": True})
    target = git(cfg.source_root, "rev-parse", "HEAD")
    KnowledgeModel(meta={"source_commit": target}).save(cfg.facts_path)
    reviewed = []
    monkeypatch.setattr(idle_review, "run", lambda cfg, sha, job: (reviewed.append(sha) or {"status": "checked"}))
    assert automation.run(cfg) == 0
    assert reviewed == [target]
    (cfg.source_root / "new.cpp").write_text("new")
    git(cfg.source_root, "add", ".")
    git(cfg.source_root, "commit", "-qm", "new")
    assert automation.run(cfg) == 0
    assert reviewed == [target]


@pytest.mark.parametrize("entry, expected", [("Camera::stop()", "applied"), ("Camera::missing()", "deferred")])
def test_idle_scenario_uses_real_extraction(idle_case, monkeypatch, entry, expected):
    cfg, target = idle_case
    sections = cfg.sections()
    sections.append({"id": "flows", "kind": "per-scenario", "title": "호출 순서", "watch": ["api.cpp"],
                     "next": {"title": "API 계약", "link": "api.md"}})
    cfg.sections_file.write_text(yaml.safe_dump({"sections": sections}, allow_unicode=True), encoding="utf-8")
    cfg.raw["automation"]["idle_review"]["sections"] = ["flows"]
    cfg.compile_commands = cfg.root / "compile_commands.json"
    cfg.compile_commands.write_text(json.dumps([{"directory": str(cfg.source_root), "file": "api.cpp",
        "arguments": ["clang++", "-std=c++17", "-c", "api.cpp"]}]), encoding="utf-8")
    cfg.clang_uml_bin = "none"
    data = {"kind": "add_scenario", "section": "flows", "reason": "종료 호출을 추적합니다.",
            "maintenance": {"goal": "frame", "loss": "캡처 중단 후 취소 경로를 알 수 없습니다.",
                            "alternative": "종료를 출발점으로 하는 호출 흐름이 없습니다."},
            "scenario": {"id": "stop", "title": "캡처 종료", "from": entry}}
    monkeypatch.setattr(idle_review, "_ask", lambda *a: data)
    before = idle_review._snapshot(cfg)
    result = idle_review.run(cfg, target, "scenario")
    assert result["status"] == expected, result
    assert git(cfg.source_root, "rev-parse", "HEAD") == target
    if expected == "applied":
        assert "stop" in KnowledgeModel.load(cfg.facts_path).scenarios
        assert (cfg.sdd_dir / "scenarios" / "stop.md").is_file()
    else:
        assert idle_review._snapshot(cfg) == before


def test_smallest_window(idle_case, monkeypatch):
    cfg, target = idle_case
    cfg.raw["automation"]["idle_review"]["source_chars"] = 500
    data = proposal()
    data["topic"]["sources"][0]["start"] = "invented"
    monkeypatch.setattr(idle_review, "_ask", lambda *a: data)
    assert idle_review.run(cfg, target, "invalid")["status"] == "deferred"


def test_revision_retries_a_previously_deferred_proposal(idle_case, monkeypatch):
    cfg, target = idle_case
    monkeypatch.setattr(idle_review, "_ask", lambda *a: proposal())
    cfg.raw["site"] = {"require_approval": True}
    assert idle_review.run(cfg, target, "first")["status"] == "deferred"
    cfg.raw.pop("site")
    cfg.raw["automation"]["idle_review"]["revision"] = 2
    assert idle_review.run(cfg, target, "retry")["status"] == "applied"


def test_json_review_does_not_inherit_markdown_writer_contract(idle_case):
    cfg, target = idle_case
    (cfg.prompts_dir / "system.md").write_text("Return only Markdown paragraphs, never JSON.", encoding="utf-8")
    _, section, excerpt = idle_review._scope(cfg, target, {}, {})
    prompt = idle_review._prompt(cfg, section, excerpt)
    assert "Return only Markdown paragraphs" not in prompt
    assert "Return ONLY one JSON object" in prompt
    assert prompt.count('"maintenance":{') == 2
    payload = json.loads(prompt[prompt.index('{"catalogue":'):])
    assert set(payload["reader_goals"]) == {"value", "structure", "frame", "design", "newcomer"}
    assert "기존 계약을 유지합니다." in prompt


@pytest.mark.parametrize("prefix", ["", "Here is my answer:\n"])
def test_hermes_accepts_only_a_whole_fenced_json_response(idle_case, monkeypatch, tmp_path, prefix):
    import subprocess
    cfg, _ = idle_case
    output = prefix + '```json\n{"kind":"no_gap","reason":"covered"}\n```'
    monkeypatch.setattr(idle_review.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 0, output, ""))
    if prefix:
        with pytest.raises(ValueError):
            idle_review._ask(cfg, "review", {}, tmp_path)
    else:
        assert idle_review._ask(cfg, "review", {}, tmp_path)["kind"] == "no_gap"
