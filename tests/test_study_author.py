import pytest

from sdd.design_study.author import markdown, write


@pytest.fixture
def draft():
    return dict(title="어떤 결과를 쓸 수 있을까?", plan="검토 전용 메모", opening="요청자는 결과를 사용하기 전에 처리 상태를 살핍니다.", sections=[
        dict(heading="완료와 성공", lead="알림이 와도 상태를 확인하세요.", findings=[1],
             nodes=["완료 알림", "결과 확인"], edges=[dict(start=1, end=2, label='상태가 "성공"')],
             visual_reason="경계 표시", explanation="취소된 요청은 제외하세요.")])


def test_reader_view_and_revision(draft):
    def ask(system, payload, schema):
        assert "집필 정책" in system and payload["feedback"] == "조건 추가"
        assert payload["goal"] == "연동" and payload["max_nodes"] == 2
        return draft
    article = markdown(write({"findings": [{}]}, "연동", ask, feedback="조건 추가",
                             style="집필 정책", max_nodes=2))
    assert "검토 전용" not in article and "경계 표시" not in article
    assert article.index("알림이 와도") < article.index("```mermaid") < article.index("취소된")
    assert 'v1 -->|"상태가 #34;성공#34;"| v2' in article


@pytest.mark.parametrize("update", [
    {"lead": "main.cpp:120"}, {"title": "unknown field"}, {"lead": "<script>"},
    {"explanation": "문장\n## 새 제목"}, {"visual_reason": " "}, {"findings": [0]},
    {"findings": [2]}, {"nodes": ["A", "B", "C"]}, {"nodes": ["A", "A"]},
    {"nodes": [], "edges": []}, {"edges": []}, {"edges": [dict(start=1, end=3, label="실패")]},
])
def test_invalid_author_output_fails_closed(draft, update):
    draft["sections"][0].update(update)
    with pytest.raises(ValueError):
        write({"findings": [{}]}, "연동", lambda *_: draft, max_nodes=2)


def test_render_preserves_lower_configured_limit(draft):
    section = draft["sections"][0]
    section["nodes"].append("반환")
    section["edges"].append(dict(start=2, end=3, label="처리 완료"))
    assert "반환" in markdown(draft)
    with pytest.raises(ValueError, match="2개 이하"):
        markdown(draft, max_nodes=2)


def test_cpp_member_access_is_literal_in_body_and_escaped_in_diagram(draft):
    draft["sections"][0].update(lead="camera3Device()->common 주소를 전달합니다.",
                                nodes=["입력", "request->status"])
    result = markdown(draft)
    assert "camera3Device()->common" in result
    assert "request-#62;status" in result


@pytest.mark.parametrize("bad", ["<b>n->id</b>", "n->id > x", "> quote", "x-><script>", "n->id\n# next"])
def test_repair_identifies_exact_section_without_allowing_markup(draft, bad):
    draft["sections"].append(dict(draft["sections"][0], explanation=bad))
    with pytest.raises(ValueError, match="2절"):
        markdown(draft)



def test_literal_hash_is_not_a_retry(draft):
    section = draft["sections"][0]
    section.update(heading="# placeholder", nodes=["# present", "output"])
    section["edges"][0]["label"] = "# found"
    text = markdown(draft)
    assert "## ‘#’ placeholder" in text
    assert all("‘#35;’ " + s in text for s in ("present", "found"))
    for value in ("## injected", "# <script>", "# data\n## injected"):
        section["heading"] = value
        with pytest.raises(ValueError):
            markdown(draft)


def test_targeted_revision_keeps_unaffected_sections_and_evidence(draft):
    from sdd.design_study.revise import apply_patch

    old = draft["sections"][0]
    draft["sections"].append(dict(old, heading="다음 행동"))
    knowledge = {"findings": [{}, {}]}
    updated = dict(old, lead="상태와 알림을 구분하세요.")
    new = apply_patch(draft, knowledge, {"1": updated})
    assert new["sections"] == [updated, draft["sections"][1]]
    assert draft["sections"][0] != updated
    for patch in ({"0": updated}, {"1": old}, {"1": dict(updated, findings=[2])},
                  {"1": dict(updated, heading="다음 행동")}, {"1": dict(updated, edges=[])}):
        with pytest.raises(ValueError):
            apply_patch(draft, knowledge, patch)


def test_revise_unchanged_final_gate_and_blockers(draft, tmp_path, monkeypatch):
    from sdd.design_study import revise

    inputs = {"study": {"tasks": ["판단"]}}
    result = {"passed": True, "evaluations": {}, "feedback": ""}
    revise.save(tmp_path / "seed.json", dict(inputs=inputs, draft_sha=revise.digest(markdown(draft))))
    revise.save(tmp_path / "evaluation.json", result)
    monkeypatch.setattr(revise, "final_review", lambda *args: {"passed": False})
    assert not revise.resume(None, tmp_path, inputs, {}, draft, {}, result)
    assert revise.read(tmp_path / "candidate/status.json")["unchanged"]
    revise.save(tmp_path / "evaluation.json", dict(result, passed=False, feedback="추가 조사",
                evaluations={"task_1": {"outcome": "analysis"}}))
    with pytest.raises(ValueError, match="소스 범위"):
        revise.resume(None, tmp_path, inputs, {}, draft, {}, result)


def test_retry_exposes_verified_role_result(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from sdd.design_study import revision_review as revise

    agent = SimpleNamespace(kind="cli", runner="example", args=[], model="example")
    monkeypatch.setattr(revise, "load", lambda *a, **kw: SimpleNamespace(agent=agent))
    folder = tmp_path / "technical"
    folder.mkdir()
    revise.save(folder / "time.json", {"returned": False})
    result = {"repairs": [{"section": 2}]}
    monkeypatch.setattr(revise, "caller", lambda *a: lambda *a: result)
    assert revise.invoke("config", tmp_path, "technical")("system", {}, {}) == result
    assert revise.read(folder / "response.json") == result
    assert revise.read(folder / "retry/response.json") == result
    assert not revise.read(folder / "time.json")["returned"]


def test_unchanged_paragraphs_keep_reviewed_article(draft, tmp_path, monkeypatch):
    from sdd.design_study import revise, incremental

    draft["sections"][0]["explanation"] = "첫 문단. 다음 문단."
    paragraphs = {"1": ["첫 문단.", "다음 문단."]}
    text = incremental.render(draft, paragraphs)
    inputs = {"study": {"tasks": ["판단"]}}
    result = {"passed": True, "evaluations": {}, "feedback": ""}
    revise.save(tmp_path / "seed.json", dict(inputs=inputs, draft_sha=revise.digest(text)))
    revise.save(tmp_path / "evaluation.json", result)
    monkeypatch.setattr(revise, "final_review", lambda a, d, article, t: {"passed": article == text})
    assert revise.resume(None, tmp_path, inputs, {}, draft, {}, result, paragraphs)
    assert revise.read(tmp_path / "candidate/paragraphs.json") == paragraphs
    assert (tmp_path / "candidate/article.md").read_text("utf8") == text


@pytest.mark.parametrize("flag", ["translator", "narrow"])
def test_incompatible_mode_rejected_before_review(flag):
    from types import SimpleNamespace
    from sdd.design_study import revise

    args = SimpleNamespace(incremental=False, lock_figures=False, narrow=False, translator=None)
    setattr(args, flag, True)
    with pytest.raises(ValueError, match=flag):
        revise.run(args)


@pytest.mark.parametrize("reviewer", [None, "english"])
def test_review_profile_and_resume_inputs(draft, tmp_path, monkeypatch, reviewer):
    from types import SimpleNamespace
    from sdd.design_study import revise, incremental

    args = SimpleNamespace(prior=tmp_path, out=tmp_path / "new", repo=None, commit="c",
                           windows=None, narrow=False, incremental=True, lock_figures=False,
                           translator="translation", technical="tech", translation_reviewer=reviewer)
    knowledge = {"findings": [{"condition": "initial"}]}
    inputs = {"study": {"tasks": ["판단"]}}
    result = {"passed": True}
    revise.save(tmp_path / "evaluation.json", result)
    (tmp_path / "article.md").write_text(markdown(draft), encoding="utf8")
    monkeypatch.setattr(revise, "seed", lambda *a: (inputs, {}, draft, knowledge))
    monkeypatch.setattr(incremental, "assess",
                        lambda *a, **kw: revise.save(args.out / "evaluation.json", result))
    monkeypatch.setattr(revise, "final_review", lambda *a: result)
    monkeypatch.setattr(incremental, "translate_delta",
                        lambda text, out, writer, judge: judge == (reviewer or "tech"))
    assert revise.run(args)
    knowledge["findings"][0]["condition"] = "changed"
    with pytest.raises(ValueError, match="다른 입력"):
        revise.run(args)
