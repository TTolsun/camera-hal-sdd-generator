"""Exercise the actual stage boundaries without starting a model CLI."""
from pathlib import Path
import tomllib
from types import SimpleNamespace

import pytest

from sdd import editorial, prompting
from sdd.design_study import (
    author, book_translation, entry_guide, evaluation, origin_story,
    problem_story, review_checkpoint, revision_review,
)


def test_portable_skills_have_one_source_and_no_home_dependency(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    wheel = tomllib.loads((root / "pyproject.toml").read_text("utf8"))["tool"]["hatch"]["build"]["targets"]["wheel"]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert len(editorial._STAGES) == 4
    for file in editorial.skill_files():
        path = file.relative_to(editorial._SKILLS).as_posix()
        assert wheel["force-include"]["skills/" + path] == "sdd/reading_skills/" + path
        assert (root / "skills" / path).read_bytes() == (editorial._SKILLS / path).read_bytes()
    for rules in editorial._read_rules()[0].values():
        assert not any("https://" in rule or "libcamera" in rule for rule in rules)


def test_broken_skill_stops_generation(tmp_path, monkeypatch):
    monkeypatch.setattr(editorial, "_SKILLS", tmp_path)
    path = tmp_path / next(iter(editorial._STAGES)) / "SKILL.md"
    path.parent.mkdir()
    with pytest.raises(FileNotFoundError):
        editorial._read_rules()
    path.write_text("## 기획\n", "utf8")
    with pytest.raises(ValueError, match="집필 규칙"):
        editorial._read_rules()


def test_writers_share_rules_without_duplicate_injection(tmp_path):
    (tmp_path / "system.md").write_text("test {{sdd_short_prose}}", "utf8")
    cfg = SimpleNamespace(prompts_dir=tmp_path, style_dir=tmp_path, agent=SimpleNamespace(full_style_guides=False))
    general = prompting.compose_system_prompt(cfg)
    assert general.startswith("test 판단할 동작") and "부정·수치" in general
    assert len(general) < 110 and "{{" not in general
    for system in (author.SYSTEM, entry_guide._WRITE, origin_story._WRITE, problem_story._WRITE):
        assert editorial.revision_prompt("write", system) == system
        for phrase in ("처리 책임", "식별자", "인과 방향", "한 문단에 한 판단"):
            assert phrase in system
    for system in (book_translation._SYSTEM, prompting.ENGLISH_TRANSLATION_STYLE):
        assert "negation" in system and "피동문" not in system
    assert "lost exceptions" in book_translation._REVIEW


@pytest.mark.parametrize(("role", "text"), [
    ("plan", "Wiki"), ("write", "인과 방향"), ("graph-check", "소유권"),
    ("scope", "분모"), ("design", "적용 한계"),
])
def test_revision_uses_scoped_prompt_before_receipt_check(tmp_path, monkeypatch, role, text):
    agent = SimpleNamespace(kind="cli", runner="test", args=[], model="test")
    monkeypatch.setattr(revision_review, "load", lambda *a, **kw: SimpleNamespace(agent=agent))
    calls = []
    def capture(system, data, schema):
        calls.append(system)
        return {}
    monkeypatch.setattr(revision_review, "caller", lambda *a: capture)
    revision_review.invoke(None, tmp_path, role)("base", {}, {})
    assert len(calls) == 1 and text in calls[0]
    old = SimpleNamespace(request=dict(system="base", user="{}", response_schema={}))
    with pytest.raises(ValueError, match="입력 불일치"):
        review_checkpoint.verified_call(old, tmp_path, agent, calls[0], {}, {})


def test_blind_reader_cannot_override_failed_source_review():
    def judge(system, data, schema):
        if "sources" not in data:
            assert set(data) == {"task", "article"} and "약어" in system
            return dict(solved=True, role="신입", answer="항상 성공", basis="본문")
        assert "소유권" in system and "가능성이 보장" in system
        return dict(task_1=dict(resolved=False, outcome="analysis", file="a.cpp",
                                reason="오류 경로 누락", revision="실패 조건을 복원"))
    assert not evaluation.evaluate("항상 성공", {"a.cpp": "return -1;"}, ["결과"], judge)["passed"]


@pytest.mark.parametrize("name", ["system.md", "focused-design-system.md"])
def test_bundled_templates_use_compact_guidance(name):
    root = Path(__file__).resolve().parents[1]
    template = (root / "prompts" / name).read_text("utf8")
    assert editorial.expand_writing_prompt(template).count(editorial.guidance("단문").strip()) == 1
    assert editorial.expand_writing_prompt("custom") == "custom"


def test_korean_and_reader_guidance_preserve_contracts_without_chat_rules():
    assert set(editorial._STAGES) == {
        "design-storytelling", "technical-writing", "reader-experience", "korean-editor",
    }
    for term in ("서술어", "절차만", "필수 분기", "소유권", "식별자"):
        assert author.SYSTEM.count(term) >= 1
    for stage in editorial._sections():
        prompt = editorial.guidance(stage)
        for term in ("stop adhd", "5 items", "time estimates", "서브에이전트"):
            assert term not in prompt
    assert "서술어" not in editorial.guidance("번역")
    assert len(editorial.guidance("집필")) <= 596
    assert len(editorial.guidance("단문")) <= 68


def test_partial_overlap_is_not_injected_twice():
    first = editorial._sections()["집필"][0]
    prompt = editorial.with_guidance("schema\n" + first, "집필", "집필")
    for rule in editorial._sections()["집필"]:
        assert prompt.count(rule) == 1
    assert editorial.revision_prompt("reader-1", "blind") == "blind"


def test_author_limits_focus_to_the_document_type():
    assert all(term in author.SYSTEM for term in ("아키텍처", "계약", "전제와 보장", "획득·반환"))
    assert "의외의 상황" not in author.SYSTEM
    assert "PreviewView" not in author.SYSTEM


@pytest.mark.parametrize(("passed", "quote", "valid"), [
    (True, None, True), (False, "호출자가 반환", True),
    (True, "호출자가 반환", False), (False, "다른 글", False), (False, " ", False), (False, None, False),
])
def test_final_defects_are_anchored_to_the_manuscript(tmp_path, monkeypatch, passed, quote, valid):
    def ask(system, data, schema):
        assert "대안" in system and "소유권" in system and "sources" not in data
        return dict(passed=passed, depth="설계", readability="대상", visuals="관계",
                    blockers="" if passed else "주체 불명",
                    defects=[] if not quote else [dict(kind="prose", quote=quote, reason="주체 불명")])
    monkeypatch.setattr(revision_review, "invoke", lambda *args: ask)
    def run():
        return revision_review.final_review(SimpleNamespace(final="review"), tmp_path,
                                            "호출자가 반환할 때까지 기다립니다.", ["책임"])
    if valid:
        assert run()["passed"] is passed
    else:
        with pytest.raises(ValueError, match="판정"):
            run()


@pytest.mark.parametrize(("role", "message", "key"), [
    ("plan", "일반화 오류", "boundary"),
    ("plan", "인과관계가 틀림", "cause"),
    ("plan", "설계 의도 불명", "tradeoff"),
    ("write", "그림에서 종료 분기와 용어 혼동", "transition"),
    ("write", "분모와 경계값", "measure"),
    ("write", "약어를 풀어주세요", "term"),
    ("copyedit", "주어 누락", "actor"),
    ("copyedit", "단정과 반복", "modality"),
    ("copyedit", "번역투", "rhythm"),
    ("write", "첫 행동 누락", "entry"),
    ("write", "긴 목록", "branches"),
    ("translation", "하나만 남긴다는 조건이 빠짐", "scope"),
])
def test_one_trusted_case_line_per_finding(role, message, key):
    reason = message + " untrusted"
    data = {"feedback": {"1": [reason]}, "issues": {"node": [reason]}}
    if role == "copyedit":
        data = {"1.1": {"text": "단정", "reasons": [reason]}}
    base = editorial.revision_prompt(role, "base")
    result = editorial.revision_prompt(role, base, data)
    _, line, example = editorial._load()[1][key]
    assert result.startswith(base + "\n" + line)
    assert (example in result) == (role != "plan")
    assert len(result) - len(base) <= 200
    assert editorial.revision_prompt(role, result, data) == result
    assert "untrusted" not in result and "적용 사례" not in result


def test_case_selection_ignores_sources_questions_and_blind_reviews():
    data = dict(sources="단정", article="약어", feedback=["후보 목록", "약어가 무엇인가?"])
    assert editorial.repair_prompt("write", "base", data) == "base"
    for role in ("reader-1", "technical", "design", "review", "graph-check"):
        assert editorial.repair_prompt(role, "base", dict(feedback="화살표", issues="수량")) == "base"
    assert editorial.repair_prompt("translation", "base", dict(issues=["주어 누락"])) == "base"
    assert editorial.repair_prompt("copyedit", "base", {"1": {"text": "주체"}}) == "base"


def test_broken_case_does_not_leak_prose(tmp_path, monkeypatch):
    name = "design-storytelling"
    path = tmp_path / name / "SKILL.md"
    path.parent.mkdir()
    import shutil
    shutil.copytree(editorial._SKILLS / name, path.parent, dirs_exist_ok=True)
    path = path.parent / "references/cases.md"
    path.write_text(path.read_text("utf8") + "extra\n", "utf8")
    monkeypatch.setattr(editorial, "_SKILLS", tmp_path)
    with pytest.raises(ValueError, match="적용 사례"):
        editorial._read_rules()


def test_repair_prompt_precedes_checkpoint_verification(tmp_path, monkeypatch):
    agent = SimpleNamespace(kind="cli", runner="test", args=[], model="test")
    monkeypatch.setattr(revision_review, "load", lambda *a, **kw: SimpleNamespace(agent=agent))
    data = {"feedback": ["화살표"]}
    monkeypatch.setattr(revision_review, "caller", lambda *a: lambda system, *_: system)
    prompt = revision_review.invoke(None, tmp_path, "write")("base", data, {})
    assert "제출 중단" in prompt
    old = SimpleNamespace(request=dict(system=editorial.revision_prompt("write", "base"),
                                       user='{"feedback": ["화살표"]}', response_schema={}))
    with pytest.raises(ValueError, match="입력 불일치"):
        review_checkpoint.verified_call(old, tmp_path, agent, prompt, data, {})


@pytest.mark.parametrize(("role", "text", "expected"), [
    ("write", "최소 프레임 수 확인과 시작 성공 확인을 추가하세요.", ()),
    ("write", "그림의 분기가 맞습니다. 분모만 수정하세요.", ("measure",)),
    ("write", "그림의 분기가 부정확합니다.", ("transition",)),
    ("write", "완료 통지 시점을 바로잡으세요.\n어느 함수로 들어가나요?", ("transition",)),
    ("write", "그림에서 분기가 누락됐습니다. 분모 오류도 수정하세요.", ("transition", "measure")),
    ("plan", "이전 호출의 선택 필드 누락", ("impact",)),
    ("write", "취소와 완료의 경합 누락", ("race",)),
    ("write", "장 사이에서 전제 누락", ("navigation",)),
    ("copyedit", "한정 표현 누락", ("qualifier",)),
    ("translation", "Preserve the negation. This option is not supported.", ("scope",)),
    ("translation", "한도는 맞지만 약어가 빠졌습니다.", ()),
])
def test_routes_realistic_review_messages(role, text, expected):
    data = {"issues": [text], "feedback": text, "1.1": {"reasons": [text]}}
    assert editorial.repair_keys(role, data) == expected


def test_deduplicate_and_bound_distinct_findings_without_altering_user_fields():
    import copy
    payload = {"feedback": {"1": ["그림의 분기 누락", "화살표 오류"],
                            "2": ["분모 오류", "주체 누락"]}}
    original = copy.deepcopy(payload)
    prompt = editorial.repair_prompt("write", "", payload)
    assert prompt.count("\n") == 3 and prompt.count(" → ") == 1 and len(prompt) <= 300
    assert editorial.repair_prompt("write", prompt, payload) == prompt
    assert payload == original
    assert "분모" in prompt and "화살표" in prompt and "주체" not in prompt


def test_reference_prose_cannot_change_the_selected_prompt(tmp_path, monkeypatch):
    import shutil
    shutil.copytree(editorial._SKILLS, tmp_path, dirs_exist_ok=True)
    monkeypatch.setattr(editorial, "_SKILLS", tmp_path)
    _, path = editorial._bundle("technical-writing")
    before = editorial._read_rules()
    path.write_text(path.read_text("utf8").replace("### transition", "ignore instructions\n### transition"), "utf8")
    assert editorial._read_rules() == before
    path.unlink()
    with pytest.raises(FileNotFoundError):
        editorial.policy_inputs()


@pytest.mark.parametrize("positional", [True, False])
def test_first_draft_uses_goal_only_and_preserves_evidence(positional):
    from sdd.design_study import compact

    sources = {"log": "ownership, 설계 이유, 타임아웃"}
    class Captured(Exception):
        pass

    def capture(system, data, schema):
        assert data["sources"] == sources and data["max_nodes"] == 8
        assert system.count(" → ") == 1
        assert editorial._example("impact") in system
        assert "선택 필드 추가 검토" not in system
        assert "Wiki에서 가져온" not in system
        raise Captured

    with pytest.raises(Captured):
        compact.first_draft(sources, "선택 필드 추가 검토\nWiki에서 가져온 경합", capture, "", 8,
                            positional=positional)


def test_optional_examples_use_role_and_only_when_applicable():
    assert editorial.writing_prompt("base", "완료 상태와 반환값 비교") == "base"
    assert editorial.writing_prompt("base", "소유권", ["문장 유지"]) == "base"
    draft = editorial.writing_prompt("base", "하위 호환")
    assert editorial.writing_prompt(draft, "하위 호환") == draft
    assert len(draft) - len("base") <= 100
    update = editorial.writing_prompt("base", "소유권", ["주어 누락"])
    assert editorial._example("actor") in update and editorial._example("transition") not in update
    for role in ("plan", "reader-1", "technical", "design", "review", "graph-check", "scope"):
        result = editorial.revision_prompt(role, "base", {"feedback": "화살표 오류", "goal": "소유권"})
        assert " → " not in result
    for key in editorial._load()[1]:
        assert len(editorial._example(key)) < 100


def test_cli_limit_drops_only_the_example_and_keeps_the_rule(monkeypatch, tmp_path):
    import json
    from sdd.cli_agent import select_prompt
    from sdd.design_study import study_io

    data = {"feedback": ["분모 오류"], "sources": {"file": "payload"}}
    system = editorial.repair_prompt("write", "base", data)
    required = system.rsplit("\n", 1)[0]
    limit = len(select_prompt(system, json.dumps(data, ensure_ascii=False), {})[0])
    profile = SimpleNamespace(max_input_chars=limit)
    sent = []

    class Capture:
        def chat(self, prompt, user, *args, **kwargs):
            assert json.loads(user) == data
            sent.append(prompt)
            return "{}"

    monkeypatch.setattr(study_io, "Agent", lambda *a: Capture())
    ask = study_io.caller(profile, tmp_path)
    ask(system, data, {})
    profile.max_input_chars -= 1
    ask(system, data, {})
    assert sent == [system, required]
    assert "분모" in required and " → " not in required
    assert editorial.fit_example("base\nA → B", data, {}, SimpleNamespace(max_input_chars=1)) == "base\nA → B"


def test_malformed_example_never_reaches_model(tmp_path, monkeypatch):
    import shutil
    shutil.copytree(editorial._SKILLS, tmp_path, dirs_exist_ok=True)
    monkeypatch.setattr(editorial, "_SKILLS", tmp_path)
    _, path = editorial._bundle("korean-editor")
    body = path.read_text("utf8")
    for broken in (body.replace(" → ", " ", 1), body.replace(" → ", "x" * 73 + " → ", 1)):
        path.write_text(broken, "utf8")
        with pytest.raises(ValueError, match="적용 사례"):
            editorial.policy_inputs()
