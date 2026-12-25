import copy

import pytest

from sdd import reader_primer as primer
from sdd.cli import main
from sdd.process_views import render_view
from sdd.reader_guides import FIELDS, render_routes
from sdd.site_markdown import _render
from sdd.state_io import json_digest, read_json, save

PAGE = """# 큐 처리

결과가 늦게 도착합니다.

## 코드를 바꾸기 전에 {#reader-guide}

표입니다.

## 넣기 {#push}

`Queue::push`는 요청을 넣고 바로 돌아옵니다.

~~~mermaid
flowchart TB
  v1["기존 그림"]
~~~

## 꺼내기 {#pop}

작업 스레드가 `Queue::pop`으로 요청을 꺼냅니다. 실패해도 요청은 남습니다. ISP도 같은 순서를 따릅니다.
"""
GLOSSARY = {"요청": "처리할 일을 담은 단위입니다."}
CARD = dict(
    problem="요청이 성공해도 결과가 바로 나오지 않는 이유를 다룹니다.",
    stages=[dict(who="호출자", name="요청 넣기", does="할 일을 줄에 세웁니다.", code="Queue::push",
                 next="요청이 있으면", anchor="push", quote="요청을 넣고 바로 돌아옵니다"),
            dict(who="작업 스레드", name="요청 처리", does="줄에서 꺼내 처리합니다.", code="Queue::pop",
                 next="", anchor="pop", quote="요청을 꺼냅니다")],
    terms=[dict(term="요청", meaning="처리할 일 하나입니다.", basis="요청", quote="처리할 일을 담은 단위")],
    takeaways=[dict(claim="넣기에 성공해도 처리는 끝나지 않았습니다.", anchor="push", quote="바로 돌아옵니다"),
               dict(claim="처리에 실패해도 요청은 남습니다.", anchor="pop", quote="실패해도 요청은 남습니다")],
    missing=[])
ITEM = primer.make_input(PAGE, GLOSSARY)
ANSWERS = dict(problem="p", order="o", surprise="s", first="f", unclear=[])
PASS = dict(assessment="ok", findings=[])


def edited(path, value):
    card = copy.deepcopy(CARD)
    target = card
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return card


def test_primer_leads_the_page_without_touching_the_body():
    page = primer.insert(PAGE, ITEM, json_digest(ITEM), CARD)
    scene, _, body = PAGE.partition("\n## ")
    assert page.startswith(scene) and page.endswith("## " + body)
    assert page.index("{#reader-primer}") < page.index("{#reader-guide}")
    assert "| 요청 넣기 | `Queue::push` | [넣기](#push) |" in page
    with pytest.raises(ValueError, match="already"):
        primer.make_input(page, GLOSSARY)
    with pytest.raises(ValueError, match="Stale"):
        primer.insert(PAGE + "변경", ITEM, json_digest(ITEM), CARD)


def test_figure_is_drawn_from_the_same_stages():
    svg = render_view(primer.graph(CARD), primer.view(CARD))
    assert all(text in svg for text in ("호출자 · 요청 넣기", "줄에서 꺼내 처리합니다.", "[요청이 있으면]"))
    english = render_view(primer.graph(CARD), primer.view(CARD, title="Order", note="Note", language="en"))
    assert "UML / Activity" in english
    # The site renderer hashes the exact fence content.
    old = PAGE.replace("~~~mermaid", "~~~text")
    item = primer.make_input(old, GLOSSARY)
    page = primer.insert(old, item, json_digest(item), CARD)
    assert "<svg" in _render(page, "a.md", set(), None, "", "", figure_views=[primer.view(CARD)])[0]


@pytest.mark.parametrize("path,value,message", [
    (("problem",), "`push`가 돌아옵니다.", "코드 이름"),
    (("problem",), "MediaPipeline이 처리합니다.", "코드 이름"),
    (("problem",), "ISP가 처리합니다.", "약어"),
    (("takeaways", 0, "claim"), "요청이 残ります。", "한국어"),
    (("problem",), "The request returns.", "한국어"),
    (("stages", 0, "next"), "요청이 있으면 진행합니다.", "면"),
    (("stages", 0, "code"), "Queue::other", "백틱"),
    (("stages", 0, "quote"), "요청을 꺼냅니다", "인용"),
    (("stages", 0, "next"), "", "마지막 단계"),
    (("stages", 1, "next"), "끝나면", "마지막 단계"),
    (("stages", 1, "name"), "요청 넣기", "중복"),
    (("terms", 0, "quote"), "없는 뜻", "인용"),
    (("terms", 0, "term"), "의뢰서", "본문에 나오는 말"),
    (("takeaways", 1, "quote"), "항상 복구합니다", "인용"),
    (("takeaways", 0, "claim"), "a | b", "글자"),
])
def test_mechanical_defects_are_reported(path, value, message):
    card = edited(path, value)
    assert any(message in line for line in primer.problems(ITEM, card))
    with pytest.raises(ValueError):
        primer.render(ITEM, card)


def test_acronym_is_allowed_only_with_its_definition():
    card = edited(("problem",), "ISP가 처리합니다.")
    card["terms"].append(dict(term="ISP", meaning="영상 처리 장치입니다.", basis="article", quote="작업 스레드"))
    assert primer.problems(ITEM, card) == []


def test_class_name_is_allowed_only_when_explained():
    page = PAGE + "\n`JobRunner`가 작업 스레드를 만듭니다.\n"
    item = primer.make_input(page, GLOSSARY)
    card = edited(("stages", 0, "who"), "JobRunner")
    assert any("코드 이름" in line for line in primer.problems(item, card))
    card["terms"].append(dict(term="JobRunner", meaning="작업 스레드를 만드는 쪽입니다.", basis="article",
                              quote="JobRunner가 작업 스레드를 만듭니다"))
    assert primer.problems(item, card) == []


def test_cold_reader_never_sees_the_page_and_misreading_is_repaired():
    seen, written = [], []

    def calls(number):
        def write(prompt, data, schema):
            written.append(data)
            return CARD if number > 1 else edited(("problem",), "`push`가 돌아옵니다.")

        def read(prompt, data, schema):
            seen.append(data)
            return ANSWERS

        def judge(prompt, data, schema):
            assert data["answers"] == ANSWERS and "article" in data
            finding = dict(impact="blocked_task", location="problem", reason="순서를 반대로 이해함")
            return dict(PASS, findings=[finding] if number == 2 else [])
        return write, read, judge

    result = primer.build(ITEM, "큐", calls, rounds=3)
    assert result["passed"] and len(result["history"]) == 3
    assert [set(data) for data in seen] == [{"title", "primer"}] * 2
    assert "issues" not in written[0] and "코드 이름" in written[1]["issues"][0]
    assert written[2]["issues"][0]["reason"] == "순서를 반대로 이해함"
    assert not primer.build(ITEM, "큐", calls, rounds=2)["passed"]


def test_unknown_vocabulary_stops_before_readers():
    def calls(number):
        def fail(*_):
            raise AssertionError("reader called")
        return (lambda *_: dict(CARD, missing=["패드"])), fail, fail
    result = primer.build(ITEM, "큐", calls)
    assert not result["passed"] and result["missing"] == ["패드"]
    with pytest.raises(ValueError, match="glossary"):
        primer.render(ITEM, result["card"])


def test_cli_keeps_failed_pages_out_and_merges_views(tmp_path, monkeypatch, capsys):
    docs = tmp_path / "docs"
    docs.mkdir()
    for name in ("good", "bad"):
        (docs / f"{name}.md").write_text(PAGE, encoding="utf8")
    save(tmp_path / "sections.yaml", dict(sections=[
        dict(id=k, title=k, output=k + ".md", group="For Developers") for k in ("good", "bad")]
        + [dict(id="buy", title="buy", output="buy.md", group="For Vendors")]))
    save(tmp_path / "terms.yaml", dict(terms=[dict(term=k, definition=v) for k, v in GLOSSARY.items()]))
    save(tmp_path / "sdd.yaml", dict(
        source=dict(root=str(tmp_path)), output=dict(sdd_dir=str(docs)),
        agent=dict(kind="cli", runner="codex", command=["codex"], model="test"),
        paths=dict(sections_file=str(tmp_path/"sections.yaml"), glossary_file=str(tmp_path/"terms.yaml"))))
    save(tmp_path / "views.json", {"good.md": [{"old": 1}]})

    def invoke(config, folder, role):
        bad = "bad" in folder.parts
        return lambda *_: {"writer": dict(CARD, missing=["패드"] if bad else []),
                           "reader": ANSWERS, "technical": PASS}[role]
    monkeypatch.setattr("sdd.design_study.revision_review.invoke", invoke)
    config, out = str(tmp_path / "sdd.yaml"), tmp_path / "out"
    command = ["--config", config, "reader-primer", "--reader", config, "--reviewer", config,
               "--views", str(tmp_path / "views.json"), "--jobs", "2", "--out", str(out)]
    assert main(command) == 1
    assert [p.name for p in (out / "pages").iterdir()] == ["good.md"]
    views = read_json(out / "views.json")["good.md"]
    assert views[0] == primer.view(CARD) and views[1] == {"old": 1}
    assert (docs / "good.md").read_text("utf8") == PAGE
    assert main([*command[:-2], "--page", "good", "--out", str(tmp_path / "one")]) == 0
    assert main([*command, "--page", "buy"]) != 0
    assert "Unknown developer pages: buy" in capsys.readouterr().err


def test_routes_open_the_primer_when_present():
    inputs = {role: dict(output=role + ".md", role=role) for role in FIELDS}
    inputs["developer"]["summary"] = "## 먼저 이해하기 {#reader-primer}"
    answers = {role: dict(title=role, lead="Start", questions={role: "What now?"}) for role in FIELDS}
    text = render_routes(inputs, answers)
    assert "(developer.md#reader-primer)" in text and "(vendor.md#reader-guide)" in text
