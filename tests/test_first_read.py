"""First-read policy tests use only a synthetic HAL, never a product tree."""
from pathlib import Path
import runpy

import pytest
import yaml

from sdd import document_health, first_read, reader_tasks
from sdd.generate import Generator
from sdd.state_io import read_json


def fixture(cfg):
    cfg.sdd_dir.mkdir(exist_ok=True, parents=True)
    cfg.scenarios_file.write_text("scenarios: []\n")
    sections = [
        dict(id="client", title="구성 판단", group="For Vendors", answers=["언제 제출합니까?"]),
        dict(id="device", title="설정 적용", group="For Developers"),
        dict(id="unrelated", title="기능 목록", reader_profile="team"),
    ]
    cfg.sections_file.write_text(yaml.safe_dump(dict(sections=sections)), encoding="utf8")
    cfg.raw["documentation"] = dict(enabled=True, features=[
        dict(id="setup", primary="device.md", sections=["client", "device"])])
    for s in sections:
        (cfg.sdd_dir / (s["id"] + ".md")).write_text(
            "---\nsource_commit: abc123\n---\n# " + s["title"] + "\n\n설정 성공 뒤 제출합니다.", encoding="utf8")
    return sections


def test_dependencies_and_metadata(tmp_cfg):
    fixture(tmp_cfg)
    plans, _ = reader_tasks.inventory(tmp_cfg)
    assert plans["client.md"]["owners"] == ["device.md"]
    assert plans["client.md"]["role"] == "vendor"
    assert "대표 장" in plans["client.md"]["policy"]
    assert plans["unrelated.md"]["role"] == "team"
    keys = reader_tasks.review_keys(plans)
    assert keys["client.md"] != keys["device.md"]
    path = tmp_cfg.sdd_dir / "device.md"
    text = path.read_text("utf8")
    path.write_text(text.replace("abc123", "other"), encoding="utf8")
    assert keys == reader_tasks.review_keys(reader_tasks.inventory(tmp_cfg)[0])
    path.write_text(text + "\n\n실패 시 중지합니다.", encoding="utf8")
    updated = reader_tasks.review_keys(reader_tasks.inventory(tmp_cfg)[0])
    assert {p for p in keys if keys[p] != updated[p]} == {"device.md", "client.md"}


def test_prose_generation_emits_a_local_plan_without_model_or_template(tmp_cfg, sample_model):
    fixture(tmp_cfg)
    tmp_cfg.raw["documentation"] = {}
    section = dict(id="device", title="Camera HAL", reader="고객사 엔지니어", narration="facts",
                   facts={"classes": ["CameraDevice"]}, answers=["구성 결과를 어디서 확인합니까?"])
    tmp_cfg.sections_file.write_text(yaml.safe_dump(dict(sections=[section])), encoding="utf8")
    Generator(tmp_cfg, sample_model, None).run()
    report = read_json(tmp_cfg.build_dir / "first-read-plan.json")
    assert report["chapters"]["device.md"]["role"] == "vendor"
    assert report["semantic_review"] == "not-run"
    assert reader_tasks.RULES not in (tmp_cfg.sdd_dir / "device.md").read_text("utf8")


def test_only_exact_required_repeats_are_exempt(tmp_cfg, sample_model):
    fixture(tmp_cfg)
    text = "다시 제출하기 전에 이전 작업의 완료를 확인합니다. " * 12
    pages = ["client.md", "device.md"]
    def add(rel):
        with (tmp_cfg.sdd_dir / rel).open("a", encoding="utf8") as f:
            f.write("\n\n" + text)
    for rel in pages:
        add(rel)
    def duplicates():
        return [f for f in document_health.audit(tmp_cfg, sample_model)["findings"]
                if f["rule"] == "duplicate-prose"]
    issue, = duplicates()
    rule = dict(sha256=issue["sha256"], pages=pages, reason="버퍼 재사용 안전")
    tmp_cfg.raw["documentation"]["required_repetitions"] = [rule]
    assert not duplicates()
    add("unrelated.md")
    assert duplicates()
    rule["reason"] = ""
    with pytest.raises(ValueError, match="reason"):
        duplicates()


def test_readers_do_not_receive_other_chapters_or_solution(tmp_cfg):
    fixture(tmp_cfg)
    plans, texts = reader_tasks.inventory(tmp_cfg)
    item = dict(plans["client.md"], completion=["private rubric"])
    def read(system, data, schema):
        assert set(data) == {"role", "reader", "questions", "page"}
        assert "private rubric" not in str(data) and "other chapter" not in str(data)
        return dict(answers=[dict(answer="설정 성공 뒤", quotes=quotes, obstacle="")])
    def judge(system, data, schema):
        assert data["plan"]["completion"] == ["private rubric"]
        return dict(assessment="근거 확인", findings=findings)
    def check(system, data, schema):
        assert findings and "other chapter" not in str(data)
        return dict(decisions=[dict(finding=1, question=1, cause="answer_error",
                                    quotes=["설정 성공 뒤"], reason="원문과 반대로 답함")])
    def run():
        return first_read.assess(item, texts["client.md"], {"device.md": "other chapter"}, read, judge, check)
    quotes, findings = ["설정 성공 뒤"], []
    assert run()["passed"]
    quotes = ["구성 판단", "설정 성공 뒤"]
    assert run()["passed"]
    findings = [dict(impact="blocked_task", location="도입", reason="실패를 성공으로 오해함")]
    assert not run()["passed"]
    findings = []
    for quotes in ([], [" "], ["구성 판단", ""], ["설정 성공 뒤", "other chapter"],
                   ["구성 판단 / 설정 성공 뒤"], ["설정 성공 뒤…"]):
        result = run()
        assert not result["passed"]
        assert result["unsupported_answers"] == [1]


def test_render_applies_each_reviewed_layer_in_order(tmp_path, monkeypatch):
    script = Path(__file__).parents[1] / "examples/libcamera/reader-edition/render.py"
    module = runpy.run_path(str(script))
    calls = []
    def call(cmd, check):
        assert check
        calls.append((cmd[2], cmd[3], cmd[5]))
    monkeypatch.setattr(module["subprocess"], "run", call)
    module["apply_layers"](tmp_path / "reading", tmp_path)
    assert [c[2] for c in calls] == ["topic-edits.json", "reader-seven.json", "first-read.json", "whole-book.json"]
    assert calls[0][0] == tmp_path / "reading"
    assert calls[1][0] == calls[0][1] and calls[2][0] == calls[1][1]
    assert calls[-1][1] == tmp_path / "site"

def test_first_read_gate_stops_before_export(tmp_cfg, sample_model, monkeypatch):
    from argparse import Namespace
    from sdd import cli, export_site
    fixture(tmp_cfg)
    tmp_cfg.raw["documentation"] = {}
    tmp_cfg.raw["site"] = {"enabled": True}
    section = dict(id="client", title="연결", narration="facts", facts={"classes": ["CameraDevice"]})
    tmp_cfg.sections_file.write_text(yaml.safe_dump(dict(sections=[section])), encoding="utf8")
    sample_model.save(tmp_cfg.facts_path)
    monkeypatch.setattr(cli, "_cfg", lambda args: tmp_cfg)
    monkeypatch.setattr(export_site, "export_site", lambda cfg: pytest.fail("Review failure must stop export"))
    seen = []
    def reject(args):
        seen.append(args.reader)
        return 1
    monkeypatch.setattr(first_read, "run", reject)
    args = Namespace(from_impact=False, sections=None, first_read=[Path("reader"), Path("judge")])
    assert cli.cmd_generate(args) == 1
    assert seen == [Path("reader")]
    assert read_json(tmp_cfg.build_dir / "first-read-tasks.json")["client.md"]["questions"]


def test_inhouse_template_resolves_shared_policy_and_distinct_reader_tasks():
    from sdd.config import load
    from sdd.editorial import expand_writing_prompt

    repo = Path(__file__).resolve().parents[1]
    cfg = load(repo / "examples/inhouse-template/sdd.yaml")
    assert cfg.prompts_dir.name == "prompts"
    sections = yaml.safe_load(cfg.sections_file.read_text("utf8"))["sections"]
    for name in ("system.md", "focused-design-system.md"):
        source = (repo / cfg.prompts_dir.name / name).read_text("utf8")
        system = expand_writing_prompt(source)
        assert system.count(reader_tasks.RULES) == 1
        for profile in ("vendor", "developer", "team"):
            section = next(s for s in sections if s.get("reader_profile") == profile)
            prompt = reader_tasks.for_section(system, section, cfg)
            assert reader_tasks.ROLES[profile] in prompt
            assert reader_tasks.for_section("archived", section, cfg) == "archived"
