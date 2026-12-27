from copy import deepcopy

import pytest

from sdd import behavior_draft as author, behavior_model as model
from sdd.editorial import revision_prompt
from sdd.site_markdown import _render


SOURCES = {"stream.cc": "void accept() {\n  post();\n}\nvoid finish() {\n  send();\n}"}
TASK = dict(id="guide", question="What happens?", checks=["Different responsibilities"],
            files=list(SOURCES))


def response():
    return dict(missing="", scope="One stream.", flow="Send after receipt.", exceptions="No retry.",
                events=[dict(id=key, actor="agent", instance="first", when="On request,",
                             outcome=key+" runs.", exception="No retry.", path="stream.cc",
                             quote="  "+key+"();") for key in ("post", "send")],
                relations=[dict(start="post", end="send", relation="before")],
                edges=[dict(start="post", end="send", condition="ready")],
                terminals=[dict(event="send", reason="sent")], traces=[],
                start="Start at the interface.", story=[dict(text="Follow the stream.", events=["post", "send"])],
                tour=[dict(path="stream.cc", symbol=s, declaration=f"  void {s}() {{",
                           focus="Observe "+s) for s in ("accept", "finish")], next="Try another input.")


def test_reader_projection_and_anchors():
    spec = author.section(TASK, response())
    article, row, _ = model.project(spec, SOURCES, 3)
    assert row["checks"][-1] == TASK["checks"][0]
    assert spec["events"][0]["quote"] == "post();"
    assert "Follow the stream." in article and "Observe finish" in article
    html, *_ = _render(article, "guide.md", set(), None, "", "")
    for n in (1, 2):
        assert f'href="#code-guide-{n}"' in html
        assert f'id="code-guide-{n}"' in html


@pytest.mark.parametrize("bad", [
    lambda a: a["tour"][0].update(symbol="missing"),
    lambda a: a["tour"][0].update(path="wrong.cc"),
    lambda a: a["tour"][0].update(declaration="void accept(int x) {"),
    lambda a: a["tour"].pop(),
    lambda a: a["tour"].append(a["tour"][1]),
    lambda a: a["story"][0]["events"].pop(),
    lambda a: a["story"][0]["events"].append("unknown"),
    lambda a: a.update(missing="Need more information"),
    lambda a: a["terminals"].append(a["terminals"][0]),
])
def test_unverified_entry_and_story_block(bad):
    answer = response()
    bad(answer)
    with pytest.raises(ValueError):
        model.project(author.section(TASK, answer), SOURCES, 3)


def test_real_writer_request_uses_four_skills_and_local_sources(tmp_path, monkeypatch):
    config = tmp_path/"writer.yaml"
    config.write_text("test")
    def invoke(config, folder, role):
        def call(prompt, data, schema):
            request = revision_prompt(role, prompt, data)
            for part in (
                "독자가 예상한 결과", "첫 인터페이스", "같은 주어",
                "제품 특징과 Vendor 기능 구현 진입점",
                "신입 개발자가 프로젝트에 빠르게 적응",
                "지원 여부나 함수 이름만 답하면 해당 과제를 통과시키지 마세요",
            ):
                assert part in request
            assert data["sources"] == SOURCES
            return response()
        return call
    monkeypatch.setattr(author, "invoke", invoke)
    result = author.draft(dict(sections=[deepcopy(TASK)]), dict(SOURCES, unrelated="other"),
                          4, config, tmp_path/"trial", model.project, tmp_path, "commit")
    assert result["sections"][0]["guide"]["next"] == response()["next"]


def test_clarification_binds_to_same_event_in_prose_and_figure():
    spec = author.section(TASK, response())
    note = dict(text="The sender still owns the slot.", path="stream.cc", quote="send();", event="send")
    spec["guide"]["clarification"] = note
    text, row, candidate = model.project(spec, SOURCES, 3)
    assert note["text"] in text.split("```")[0]
    assert note["text"] in candidate["captions"]["v2"]["detail"]
    assert note["text"] in row["checks"][1]
    note["event"] = "post"
    with pytest.raises(ValueError, match="clarification"):
        model.project(spec, SOURCES, 3)


def test_call_site_is_not_a_declaration():
    answer = response()
    answer["tour"][0].update(symbol="post", declaration="post();")
    with pytest.raises(ValueError, match="code entry"):
        model.project(author.section(TASK, answer), SOURCES, 3)


def test_repair_is_bounded(tmp_path, monkeypatch):
    config = tmp_path/"writer.yaml"
    config.write_text("test")
    calls = []
    def bad(config, folder, data, contract, prior):
        calls.append(folder)
        item = response()
        item["story"][0]["events"].pop()
        return item
    monkeypatch.setattr(author, "_write", bad)
    with pytest.raises(ValueError, match="cover"):
        author.draft(dict(sections=[TASK]), SOURCES, 4, config, tmp_path/"trial",
                     model.project, tmp_path, "commit")
    assert len(calls) == 2 and all((p/"rejection.json").exists() for p in calls)


def test_chapter_judge_sees_svg_scope_and_note(tmp_path):
    from sdd.design_study.revision_review import final_review
    view = dict(summary="One input", note="No ownership transfer", rows=[])
    def judge(system, data, schema):
        assert data["rendered_views"] == [view]
        assert "summary" in system and "note" in system
        return dict(defects=[dict(kind="figure", quote="First row", reason="Note conflicts")],
                    passed=False, depth="ok", readability="ok", visuals="conflict", blockers="Conflict")
    assert not final_review(None, tmp_path, "First row", ["check"], replay=judge, views=[view])["passed"]


def test_scope_and_markers_must_match():
    spec = author.section(TASK, response())
    data = dict(version=1, sections=[spec], overview="First stop.")
    template = "## A\n\n<!-- behavior:guide -->"
    with pytest.raises(ValueError, match="overview"):
        model.compile_article(template, data, SOURCES, 4)
    article, _ = model.compile_article("<!-- reader-overview -->\n"+template, data, SOURCES, 4)
    assert article.startswith("First stop.")
