"""First-read policy tests use only a synthetic HAL, never a product tree."""
from pathlib import Path
import runpy

import pytest
import yaml

from sdd import document_health, first_read, reader_tasks
from sdd.editorial import READER_GOALS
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
    assert report["goals"] == READER_GOALS
    assert set(report["goals"]) == {"value", "structure", "frame", "design", "newcomer"}
    for term in ("제품이 덜어", "전체 구조", "한 프레임", "설계 효과", "한국인 신입"):
        assert term in report["chapters"]["device.md"]["policy"]
    assert reader_tasks.RULES not in (tmp_cfg.sdd_dir / "device.md").read_text("utf8")


def test_full_book_cannot_exclude_the_same_goal_everywhere():
    plans = {role: dict(role=role) for role in ("start", "vendor", "developer")}
    results = {role: dict(goal_status={key: "outside" if key == "frame" else "met"
                                       for key in READER_GOALS}) for role in plans}
    groups = first_read.goal_pages(results)
    assert first_read.uncovered_goals(plans, groups) == ["frame"]
    assert first_read.uncovered_goals({"vendor": plans["vendor"]}, groups) == []
    results["developer"]["goal_status"]["frame"] = "met"
    assert not first_read.uncovered_goals(plans, first_read.goal_pages(results))


@pytest.mark.parametrize(("status", "quote", "expected"), [
    ("met", "촬영 한 건", "met"),
    ("met", "문서에 없는 근거", "unverified"),
    ("blocked", "촬영 한 건", "blocked"),
    ("outside", "", "outside"),
    ("outside", "촬영 한 건", "unverified"),
])
def test_goal_evidence_and_scope_are_independent_of_answer_success(status, quote, expected):
    from jsonschema import validate
    from jsonschema.exceptions import ValidationError

    page = "촬영 한 건을 요청으로 묶습니다."
    item = dict(role="developer", reader="신입", questions=["요청의 단위는?"], completion=[])
    goals = {key: dict(status="met", quote="촬영 한 건", reason="요청의 역할을 이해함")
             for key in READER_GOALS}
    goals["design"] = dict(status=status, quote=quote, reason="책임 분담 검토")
    verdict = dict(assessment="단위 확인", findings=[], goals=goals)

    def read(system, data, schema):
        assert "goals" not in data and "책임 분담 검토" not in system
        return dict(answers=[dict(answer="촬영 한 건", quotes=["촬영 한 건"], obstacle="", reading="clear")])

    def judge(system, data, schema):
        assert all(q in system for q in READER_GOALS.values())
        validate(verdict, schema)
        return verdict

    def check(system, data, schema):
        assert status == "blocked" and data["findings"][0]["impact"] == "blocked_task"
        return dict(decisions=[dict(finding=1, question=1, cause="document_gap",
                                    quotes=[quote], reason="분담 효과 누락")])

    result = first_read.assess(item, page, {}, read, judge, check)
    assert bool(result["attributions"]) == (status == "blocked")
    assert not verdict["findings"]
    assert result["passed"] == (expected in {"met", "outside"})
    assert first_read.goal_pages({"capture.md": result})["design"][expected] == ["capture.md"]
    goals["newcomer"]["status"] = "outside"
    with pytest.raises(ValidationError):
        validate(verdict, first_read.verdict_schema())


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
        return dict(answers=[dict(answer="설정 성공 뒤", quotes=quotes, obstacle="", reading="clear")])
    def judge(system, data, schema):
        assert data["plan"]["completion"] == ["private rubric"]
        return dict(assessment="근거 확인", goals={key: dict(status="met", quote="설정 성공 뒤", reason="과업 해결")
                         for key in READER_GOALS}, findings=findings)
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


def test_render_uses_only_active_paired_manuscripts(tmp_path):
    import zipfile
    from sdd.chapter_lifecycle import reconcile
    script = Path(__file__).parents[1] / "examples/libcamera/reader-edition/render.py"
    module = runpy.run_path(str(script))
    base = script.parent
    book = module["read"](base / "book.json")["chapters"]
    plan = module["read"](base / "chapter-changes.json")
    with zipfile.ZipFile(base / "inputs.zip") as archive:
        archive.extractall(tmp_path / "inputs")
    current, strings, views, figures = module["manuscripts"](book, tmp_path / "inputs", tmp_path)
    redirects, aliases = reconcile(plan["previous"], current, plan["decisions"])
    assert set(current) == {slug + ".html" for slug in book} | {"glossary.html"}
    assert {"For Vendors", "For Developers"} <= {m["group"] for m in book.values()}
    assert set(current) == {p.stem + ".html" for p in (tmp_path / "pages").glob("*.md")} | {"glossary.html"}
    assert set(current).isdisjoint(redirects)
    assert aliases["index.html"]["key-features"] == "product-overview"
    # An introductory cross-reference must leave the diagram route and
    # the link in the restart section intact in both languages.
    slug = "stream-candidates-pipeline-limits-vendors"
    target = "request-cancel-reuse-developers"
    text = (tmp_path / "pages" / (slug + ".md")).read_text(encoding="utf8")
    intro, body = text.split("\n## ", 1)
    dest = target + ".md#configure-failures"
    sections = module["read"](base / "chapters" / (target + ".json"))["sections"]
    ko, en = next(part["title"] for part in sections if part["id"] == "configure-failures")
    link = f"[{ko}]({dest})"
    assert intro.index("{: .chapter-route}") < intro.index(link)
    assert intro.count(link) == body.count(link) == 1
    assert strings[ko] == en
    layout = text.split("{#vendor-plane-layout}", 1)[1].split("\n## ", 1)[0]
    ownership = "fence-ownership-developers.md#dev-add-buffer"
    assert layout.index("Request::addBuffer()") < layout.index(ownership) < layout.index("{#fig-vendor-plane-layout}")
    reuse = (tmp_path / "pages" / "fence-ownership-developers.md").read_text(encoding="utf8")
    after = reuse.split("{#fig-dev-release-reuse}", 1)[1].split("\n~~~\n", 1)[1]
    assert after.index("FrameBuffer::releaseFence()") < after.index("| --- | --- |")
    assert after.index("vendor-plane-layout") < after.index("#reuse-fence")
    assert strings["공급사에 메모리 반환"] == "Return the memory to the supplier"
    guide = (tmp_path / "pages/index.md").read_text(encoding="utf8")
    assert guide.index("#request)") < guide.index("#app-handoff)")
    settings = (tmp_path / "pages/stream-candidates-pipeline-limits-developers.md").read_text(encoding="utf8")
    assert settings.index("#configure-failures)") < settings.index("#dev-allocation)")
    compat = (tmp_path / "pages/v4l2-buffer-request-pool-vendors.md").read_text(encoding="utf8")
    assert compat.count("mmap()") == 3
    assert compat.index("MMAP") < compat.index("mmap()") < compat.index("G_PRIORITY")
    for name, phrase in [("pipeline-factory-handler-lifetime-vendors", "Failed to create sensor"),
                         ("pipeline-factory-handler-lifetime-vendors", "Failed to get default stream configuration"),
                         ("ipa-loading-isolation-developers", "Call timeout!")]:
        assert f"`{phrase}`" in (tmp_path / "pages" / (name + ".md")).read_text(encoding="utf8")
    for key, meta in book.items():
        assert strings[meta["title"][0]] == meta["title"][1]
        assert len(views[key + ".md"]) == len(figures[key + ".html"])


def test_archived_figure_note_preserves_drawing_and_escapes_text():
    from xml.etree import ElementTree as ET

    script = Path(__file__).parents[1] / "examples/libcamera/reader-edition/render.py"
    annotate = runpy.run_path(str(script))["annotated_figure"]
    svg = '<svg viewBox="0 0 792 340"><text>A</text></svg>'
    note = "A & B < C " + "with some extra text " * 5
    result = annotate(svg, note.strip())
    root = ET.fromstring(result)
    assert int(root.get("viewBox").split()[-1]) > 340
    assert root[0].text == "A"
    assert " ".join(t.text for t in root.findall("text")[1:]) == note.strip()
    with pytest.raises(ValueError, match="unannotated"):
        annotate(result, note)
    with pytest.raises(ValueError, match="792px"):
        annotate(svg.replace("792", "500"), note)


def test_reader_table_checks_shape_and_destination():
    script = Path(__file__).parents[1] / "examples/libcamera/reader-edition/render.py"
    render = runpy.run_path(str(script))["render_table"]
    link = dict(target="other#rules", label=["반환", "Return"])
    table = dict(columns=[["행동", "Action"]], rows=[[link]])
    headings = {"other#rules": ["규칙", "Rules"]}
    for index, label in enumerate(link["label"]):
        result = render(table, headings, lambda pair: pair[index])
        assert f"[{label}](other.md#rules)" in result
    with pytest.raises(ValueError, match="Unknown reference target"):
        render(table, {}, lambda pair: pair[0])
    with pytest.raises(ValueError, match="delimiter"):
        render(dict(table, rows=[[["반환", "Return | buffer"]]]), headings, lambda pair: pair[0])
    with pytest.raises(ValueError, match="dimensions"):
        render(dict(table, rows=[[link, link]]), headings, lambda pair: pair[0])


@pytest.mark.parametrize(("after", "position"), [(1, 2), ("figure", 5)])
def test_reader_reference_preserves_surrounding_blocks(after, position):
    script = Path(__file__).parents[1] / "examples/libcamera/reader-edition/render.py"
    insert = runpy.run_path(str(script))["add_reference"]
    part = dict(body=["before", "after"], figure={"anchor": "fig"},
                reference=dict(after=after, label=["대조", "Compare"], target="other#check"))
    blocks = ["section", "before", "after", "caption", "diagram"]
    original = blocks.copy()
    insert(blocks, part, {"other#check": ["제목", "Title"]}, lambda pair: pair[0], 1)
    assert blocks.pop(position) == "[대조](other.md#check)"
    assert blocks == original
    with pytest.raises(ValueError, match="Unknown reference target"):
        insert(blocks, part, {}, lambda pair: pair[0], 1)
    part.pop("figure")
    for bad in [0, 3, True, "figure"]:
        part["reference"]["after"] = bad
        with pytest.raises(ValueError, match="Invalid reference position"):
            insert(blocks, part, {"other#check": []}, lambda pair: pair[0], 1)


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
    from sdd.editorial import READING_FLOW, expand_writing_prompt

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
            assert prompt.count(READING_FLOW) == 1
            assert reader_tasks.ROLES[profile] in prompt
            assert reader_tasks.for_section("archived", section, cfg) == "archived"

@pytest.mark.parametrize("flow, impact", [
    ("check_order", "wording"), ("late_definition", "wording"),
    ("adjacent_repeat", "repetition"), ("excess", "repetition"), ("check_order", "blocked_task"),
])
def test_flow_review_keeps_reader_experience_and_severity_separate(flow, impact):
    from sdd.editorial import FLOW_REVIEW
    from sdd.cli_schema import validate_original
    import json

    item = dict(role="developer", reader="신입", questions=["처음 확인할 것은?"], completion=[])
    page = "먼저 전원을 확인합니다. 먼저 전원을 확인합니다."
    blocked = impact == "blocked_task"

    def read(prompt, data, schema):
        assert FLOW_REVIEW not in prompt and "flow" not in data
        row = dict(answer="전원", quotes=["전원"], obstacle="첫 단계 확인",
                   reading="unresolved" if blocked else "recovered")
        response = dict(answers=[row])
        validate_original(json.dumps(response), schema)
        return response

    def judge(prompt, data, schema):
        assert FLOW_REVIEW in prompt
        finding = dict(flow=flow, impact=impact, location="도입", reason="점검 설명")
        response = dict(assessment="검토", goals={key: dict(status="met", quote="전원", reason="과업 해결")
                         for key in READER_GOALS}, findings=[finding, dict(finding, flow="other", impact="wording")])
        validate_original(json.dumps(response), schema)
        return response

    def check(prompt, data, schema):
        assert blocked and len(data["findings"]) == 1
        return dict(decisions=[dict(finding=1, question=1, cause="uncertain", quotes=[], reason="보류")])

    result = first_read.assess(item, page, {}, read, judge, check)
    assert result["passed"] is not blocked
    assert result["answers"][0]["reading"] == ("unresolved" if blocked else "recovered")
    assert first_read.flow_pages({"a.md": result}) == {
        k: ["a.md"] if k == flow else [] for k in first_read.FLOW_TYPES}


@pytest.mark.parametrize("reading, obstacle", [("clear", "첫 단계 혼란"), ("recovered", " "), ("unresolved", "")])
def test_reader_cannot_silently_drop_obstacles(reading, obstacle):
    item = dict(role="vendor", reader="개발자", questions=["시작 조건은?"])
    row = dict(answer="준비", quotes=["준비"], reading=reading, obstacle=obstacle)
    with pytest.raises(ValueError, match="obstacle"):
        first_read.assess(item, "준비", {}, lambda *_: dict(answers=[row]), None, None)


def test_shared_policy_reaches_both_project_layouts(tmp_path):
    from shutil import copytree
    from sdd.config import load
    from sdd.editorial import READING_FLOW
    from sdd.prompting import compose_system_prompt

    repo = Path(__file__).resolve().parents[1]
    template = tmp_path / "hal-sdd-project"
    copytree(repo / "examples/inhouse-template", template)
    copytree(repo / "prompts", tmp_path / "camera-hal-sdd-generator/prompts")
    for path in (template / "sdd.yaml", repo / "examples/libcamera/sdd.yaml"):
        cfg = load(path)
        system = compose_system_prompt(cfg)
        assert system.count(READING_FLOW) == 1
        assert "독립된 점검에 근거 없는 순서" in system
        assert "역할을 짚고" in system
        assert "그림 앞" in system
        assert "중단·복구 조건은 반복해도 남깁니다" in system
