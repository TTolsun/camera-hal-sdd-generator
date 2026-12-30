import copy
from hashlib import sha256
import json

import pytest

from sdd import reader_rewrite as rewrite
from sdd.cli import main
from sdd.reader_guides import FIELDS, render_routes
from sdd.state_io import read_json, save

FIG_A = '### 넣는 순서 {#fig-push}\n\n대표 순서입니다.\n\n~~~mermaid\nflowchart TB\n  v1["넣기"]\n~~~'
FIG_B = '~~~mermaid\nflowchart TB\n  v1["꺼내기"]\n~~~'
GUIDE = "## 코드를 바꾸기 전에 {#reader-guide}\n\n| 확인할 것 | 내용 |\n|---|---|\n| 처음 열 코드 | `Queue::push` |\n\n[해당 절부터 읽기](#push)"
PAGE = f"""# 큐 처리

결과가 늦게 도착한다고 가정하겠습니다.

{GUIDE}

## 넣기 {{#push}}

`Queue::push`는 요청을 넣고 바로 돌아옵니다.

{FIG_A}

## 꺼내기 {{#pop}}

작업 스레드가 `Queue::pop`으로 요청을 꺼냅니다. 실패해도 요청은 남습니다.

{FIG_B}
"""
SOURCES = {"queue.cpp:1-3": "// Return early so that callers never wait.\nstatic std::unique_ptr<Request> takeNextRequest(Queue *queue)\nvoid push();"}
ITEM = rewrite.make_input(PAGE, {"요청": "처리할 일을 담은 단위입니다."}, SOURCES)
CARD = dict(
    intro="큐는 처리할 일을 순서대로 보관하는 곳입니다. 이 장은 일을 넣고 꺼내는 과정을 설명합니다.",
    sections=[dict(id="pop", title="꺼내기", body="작업 스레드가 `Queue::pop`으로 요청을 꺼냅니다. 실패해도 요청은 남습니다.\n\n[[figure-2]]"),
              dict(id="overview", title="넣는 쪽", body="### 넣기 {#push}\n\n`Queue::push`는 요청을 넣고 바로 돌아옵니다.\n\n```text\nQueue::push(요청)   // 넣고 바로 돌아온다\n```\n\n[[figure-1]]")],
    additions=[dict(claim="기다리지 않게 하려고 바로 돌아옵니다.", basis="queue.cpp:1-3", quote="callers never wait")],
    missing=[])
ANSWERS = dict(subject="s", order="o", reason="r", failure="f", unclear=[])
PASS = dict(assessment="ok", findings=[])


def edited(path, value):
    card = copy.deepcopy(CARD)
    target = card
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return card


def body(text, index=0):
    return edited(("sections", index, "body"), text)


def test_page_explains_before_the_change_guide_and_keeps_figures_exact():
    page = rewrite.render(ITEM, CARD)
    assert page.startswith("# 큐 처리\n\n큐는 처리할 일을")
    assert page.rstrip().endswith(GUIDE)
    assert page.count(FIG_A) == page.count(FIG_B) == 1
    assert page.index(FIG_B) < page.index(FIG_A)
    assert "[[figure" not in page and "가정하겠습니다" not in page
    # A rewritten page is a valid input for the next rewrite.
    again = rewrite.split(page)
    assert again["figures"] == [FIG_B, FIG_A] and again["guide"] == GUIDE


def test_generator_names_plain_subheadings_and_accepts_particles_after_names():
    card = body("### 하는 일\n\n설명입니다.\n\n### 순서\n\n```text\nQueue에서 꺼내기\n```\n\n[[figure-2]]")
    assert rewrite.problems(ITEM, card) == []
    page = rewrite.render(ITEM, card)
    assert "### 하는 일 {#pop-part-1}" in page and "### 순서 {#pop-part-2}" in page


def test_layouts_follow_the_figures():
    def view(text):
        graph = text.split("~~~mermaid\n")[1].removesuffix("\n~~~")
        return dict(sha256=sha256(graph.encode()).hexdigest())
    a, b = view(FIG_A), view(FIG_B)
    assert rewrite.place_views(ITEM, CARD, [a, b]) == [b, a]
    with pytest.raises(ValueError, match="Stale"):
        rewrite.place_views(ITEM, CARD, [b, a])
    with pytest.raises(ValueError, match="do not match"):
        rewrite.place_views(ITEM, CARD, [a])


@pytest.mark.parametrize("card, message", [
    (edited(("intro",), "`Queue`는 큐입니다."), "코드 이름 없이"),
    (edited(("sections", 1, "body"), "설명입니다.\n\n[[figure-1]]"), "사라졌습니다: push"),
    (body("설명입니다."), "그림 표시"),
    (body("설명입니다.\n\n[[figure-2]]\n\n[[figure-2]]"), "그림 표시"),
    (body("`Queue::drop`이 버립니다.\n\n[[figure-2]]"), "근거에 없는 코드 이름"),
    (body("```text\ndropAll()\n```\n\n[[figure-2]]"), "근거에 없는 이름"),
    (body("```text\nstatic std::unique_ptr<Request> takeNextRequest(Queue *queue)\n```\n\n[[figure-2]]"), "그대로 옮기지"),
    (body("queue.cpp를 봅니다.\n\n[[figure-2]]"), "소스 경로"),
    (body("자세한 내용은 「넣는 방법은 무엇입니까」 절에 있습니다.\n\n[[figure-2]]"), "링크 없이"),
    (body("나머지는 12장에서 다룹니다.\n\n[[figure-2]]"), "링크 없이"),
    (body("[다음](#none)을 봅니다.\n\n[[figure-2]]"), "링크"),
    (body("## 또 다른 절 {#other}\n\n설명입니다.\n\n[[figure-2]]"), "###만"),
    (body("#### 너무 깊은 소제목\n\n설명입니다.\n\n[[figure-2]]"), "###만"),
    (body("요청이 残ります。\n\n[[figure-2]]"), "외국 문자"),
    (body("요청을 꺼낸다.\n\n[[figure-2]]"), "종결어미"),
    (edited(("additions", 0, "quote"), "always waits"), "인용이"),
    (edited(("sections", 1, "id"), "reader-new"), "쓸 수 없는 ID"),
])
def test_mechanical_defects_are_reported(card, message):
    assert rewrite.problems(ITEM, CARD) == []
    assert any(message in line for line in rewrite.problems(ITEM, card))
    with pytest.raises(ValueError):
        rewrite.render(ITEM, card)


def scripted(cards, verdicts):
    seen = []
    cards, verdicts = iter(cards), iter(verdicts)

    def calls(number):
        def role(name, values):
            def call(prompt, data, schema):
                seen.append((name, data))
                return next(values) if values else ANSWERS
            return call
        return role("writer", cards), role("reader", None), role("technical", verdicts)
    return calls, seen


def test_cold_reader_sees_only_the_new_page_and_blockers_are_repaired():
    bad = dict(assessment="x", findings=[dict(impact="blocked_task", location="pop", reason="풀이가 없습니다.")])
    calls, seen = scripted([CARD, CARD], [bad, PASS])
    result = rewrite.build(ITEM, calls)
    assert result["passed"] and len(result["history"]) == 2
    assert all(set(data) == {"page"} for name, data in seen if name == "reader")
    assert seen[3][1]["issues"] == bad["findings"] and seen[3][1]["previous"] == CARD
    assert "article" in seen[2][1] and seen[2][1]["removed_names"] == []


def test_minor_notes_do_not_block_and_rounds_are_bounded():
    minor = dict(assessment="x", findings=[dict(impact="wording", location="pop", reason="취향입니다.")])
    calls, _ = scripted([CARD], [minor])
    assert rewrite.build(ITEM, calls)["passed"]
    calls, seen = scripted([body("설명입니다.")] * 2, [])
    result = rewrite.build(ITEM, calls, rounds=2)
    assert not result["passed"] and [name for name, _ in seen] == ["writer", "writer"]


def test_undefined_term_is_judged_with_the_page_and_reported():
    stuck = dict(assessment="x", findings=[dict(impact="blocked_task", location="pop", reason="포매터를 모릅니다.")])
    card = edited(("missing",), ["포매터"])
    calls, seen = scripted([card, card], [stuck, PASS])
    result = rewrite.build(ITEM, calls)
    assert result["passed"] and result["missing"] == ["포매터"] and len(result["history"]) == 2
    assert seen[2][1]["missing"] == ["포매터"]


VENDOR_PAGE = PAGE.replace("바로 돌아옵니다.\n\n###", "바로 돌아옵니다.\n\n```bash\nqueue -l\n```\n\n###")


def test_vendor_pages_keep_commands_exact_and_never_invent_code():
    item = rewrite.make_input(VENDOR_PAGE, {}, SOURCES, "vendor")
    def card(block):
        value = copy.deepcopy(CARD)
        value["sections"][1]["body"] = f"### 넣기 {{#push}}\n\n`Queue::push`는 요청을 넣습니다.\n\n{block}\n\n[[figure-1]]"
        return value
    exact = "```bash\nqueue -l\n```"
    assert rewrite.problems(item, card(exact)) == []
    assert any("글자 그대로" in p for p in rewrite.problems(item, card("```bash\nqueue -a\n```")))
    assert any("만들지 마세요" in p for p in rewrite.problems(item, card(exact + "\n\n```text\nQueue::push\n```")))
    # Developer pages may add pseudo-code next to an exact command.
    item = rewrite.make_input(VENDOR_PAGE, {}, SOURCES)
    assert rewrite.problems(item, card(exact + "\n\n```text\nQueue::push\n```")) == []


def test_files_named_by_the_article_are_not_source_paths():
    page = PAGE.replace("실패해도 요청은", "`build/config.h`에서 값을 확인합니다. 실패해도 요청은")
    card = body("`build/config.h`에서 값을 확인합니다.\n\n[[figure-2]]")
    assert rewrite.problems(rewrite.make_input(page, {}, SOURCES), card) == []
    assert any("소스 경로" in p for p in rewrite.problems(ITEM, card))


def test_commands_inside_a_list_are_kept_exact_at_any_indentation():
    block = "```bash\ngrep -E \"A|B\" build/config.h\n  next\n```"
    listed = "\n".join("    " + line for line in block.splitlines())
    page = PAGE.replace("실패해도 요청은 남습니다.", f"1. 조회합니다.\n\n{listed}")
    item = rewrite.make_input(page, {}, SOURCES, "vendor")
    plain = edited(("sections", 1, "body"), "### 넣기 {#push}\n\n[[figure-1]]")
    for text in (block, listed):
        plain["sections"][0]["body"] = f"조회합니다.\n\n{text}\n\n[[figure-2]]"
        assert rewrite.problems(item, plain) == []
    plain["sections"][0]["body"] = f"조회합니다.\n\n{block.replace('A|B', 'A')}\n\n[[figure-2]]"
    assert "글자 그대로" in rewrite.problems(item, plain)[0]


def test_installed_paths_from_the_article_stay_absolute():
    page = PAGE.replace("실패해도 요청은", "`/etc/queue/queue.yaml`을 확인합니다. 실패해도 요청은")
    item = rewrite.make_input(page, {}, SOURCES)
    assert rewrite.problems(item, body("`/etc/queue/queue.yaml`을 확인합니다.\n\n[[figure-2]]")) == []
    # A path that the article never named, or a developer's home, is still a leak.
    assert rewrite.problems(ITEM, body("`/etc/queue/queue.yaml`을 확인합니다.\n\n[[figure-2]]"))
    home = rewrite.make_input(page.replace("/etc/queue/", "/home/me/"), {}, SOURCES)
    assert rewrite.problems(home, body("`/home/me/queue.yaml`을 확인합니다.\n\n[[figure-2]]"))


def test_each_audience_gets_its_own_reader_and_questions():
    asked, plain = {}, copy.deepcopy(CARD)
    plain["sections"][1]["body"] = "### 넣기 {#push}\n\n`Queue::push`는 요청을 넣습니다.\n\n[[figure-1]]"
    pages = {"q.md": rewrite.summarize(dict(title="큐"), PAGE, "For Developers")}
    assert "choice" in rewrite.ANSWERS["start"]["properties"] and "{links}" not in rewrite.write_prompt("start")
    assert rewrite.make_input(PAGE, {}, SOURCES, "start", pages)["pages"] == pages
    for role in ("developer", "vendor"):
        def calls(number):
            def call(name, value):
                return lambda prompt, data, schema: asked.setdefault((role, name), (prompt, schema)) and value
            return call("writer", plain), call("reader", ANSWERS), call("technical", PASS)
        assert rewrite.build(rewrite.make_input(PAGE, {}, SOURCES, role), calls)["passed"]
    assert "신입 개발자" in asked["developer", "writer"][0] and "고객사" in asked["vendor", "writer"][0]
    assert "의사 코드는" not in asked["vendor", "writer"][0]
    assert "decision" in asked["vendor", "reader"][1]["properties"]
    assert "중단 조건" in asked["vendor", "technical"][0] and "중단 조건" not in asked["developer", "technical"][0]


START_PAGE = """# 문서 안내

큐를 설명합니다.

## 소개 {#overview}

`queue build`로 빌드한 뒤 `queue run`을 실행합니다. 넣기는 1장에서 다룹니다.

- [넣은 일이 남으면 어디를 볼까요?](queue.md)
"""


def test_start_reader_distinguishes_product_role_from_app_capabilities():
    schema = rewrite.ANSWERS["start"]
    assert {"subject", "capabilities"} <= set(schema["required"])
    for role in ("vendor", "developer"):
        assert "capabilities" not in rewrite.ANSWERS[role]["properties"]
    prompt = rewrite.write_prompt("start")
    assert "product-overview" in prompt and "key-features" in prompt


def test_start_page_links_every_published_page_instead_of_numbers():
    pages = {"queue.md": rewrite.summarize(dict(title="큐 처리", nav_label="큐"), PAGE, "For Developers")}
    assert pages["queue.md"]["headings"] == ["넣기", "꺼내기"] and pages["queue.md"]["menu"] == "큐"
    item = rewrite.make_input(START_PAGE, {}, {}, "start", pages)
    card = dict(intro="큐는 처리할 일을 순서대로 보관하는 곳입니다.", additions=[], missing=[],
                sections=[dict(id="overview", title="소개", body="")])

    def check(text, **changes):
        card["sections"][0]["body"] = text
        return "\n".join(rewrite.problems(item, dict(card, **changes)))
    link = "[넣는 순서](queue.md)를 읽습니다."
    assert check(link) == ""
    assert check(f"차례로 실행합니다.\n\n```bash\nqueue build\nqueue run\n```\n\n{link}") == ""
    assert "코드 블록" in check(f"실행합니다.\n\n```bash\nqueue drop\n```\n\n{link}")
    assert "queue.md" in check("넣는 순서를 읽습니다.")
    assert "1장" in check(f"1장은 넣기를 설명합니다. {link}")
    assert "연결할 수 없는" in check(f"{link} [다음](missing.md)")
    quote = dict(claim="꺼내기도 다룹니다.", basis="queue.md", quote="꺼내기")
    assert check(link, additions=[quote]) == ""
    assert "인용" in check(link, additions=[dict(quote, quote="없는 절")])
    for role, given in (("start", None), ("developer", pages)):
        with pytest.raises(ValueError):
            rewrite.make_input(START_PAGE, {}, {}, role, given)


def test_pages_state_facts_without_the_record_of_how_they_were_checked():
    for text in ("실측에서는 큐가 비어 있었습니다.", "이번 실행에서는 요청이 남았습니다.", "시험 결과는 SKIP입니다.",
                 "실행으로 시험하지 않았습니다.", "순서는 확인하지 못했습니다.", "방법은 이 장에서 다루지 않습니다."):
        assert "확인된 사실만" in "\n".join(rewrite.problems(ITEM, body(f"{text}\n\n[[figure-2]]")))
    for text in ("요청을 확인하지 않으면 남습니다.", "보드에서 시간을 측정합니다.", "실행하지 않은 요청은 남습니다.",
                 "명령을 실행하지 않았다면 먼저 실행하십시오."):
        assert rewrite.problems(ITEM, body(f"{text}\n\n[[figure-2]]")) == []
    table = "아래 표는 결과입니다.\n\n| 값 | 뜻 |\n|---|---|\n| 0 | 성공입니다. |\n| 1 | 실패입니다. |\n"
    assert "표는 문장으로" in "\n".join(rewrite.problems(ITEM, body(f"{table}\n[[figure-2]]")))
    assert rewrite.problems(ITEM, body(f"{table}| 2 | 보류입니다. |\n\n[[figure-2]]")) == []


def test_figures_and_guide_lose_only_the_checking_record():
    clean = rewrite.without_work_log
    assert clean("정상 사례이며 실측한 결과가 아닙니다. 잠금은 유지됩니다.") == "정상 사례입니다. 잠금은 유지됩니다."
    assert clean("true의 반복은 소스를 읽은 결과이며 실행으로 관찰하지 않았습니다.") == ""
    assert clean("| 기준 | `a|b`에 적용하며, 근거는 코드 대조입니다. |") == "| 기준 | `a|b`에 적용합니다. |"
    with pytest.raises(ValueError, match="Review"):
        clean("| 기준 | `a|b`를 봅니다. 위험은 코드 대조에 따른 추론입니다. |")
    assert clean("큐에 적용하며, 근거는 코드 대조입니다.") == "큐에 적용합니다."
    with pytest.raises(ValueError, match="without established facts"):
        rewrite.make_input(PAGE.replace("| `Queue::push` |", "| 실행하지 않았습니다. |"), {}, SOURCES)
    graph = 'flowchart TB\n  v1["실측"]'
    noted = PAGE.replace("대표 순서입니다.", "대표 순서입니다. 실행으로 시험하지 않았습니다.").replace(
        'flowchart TB\n  v1["넣기"]', graph)
    figure = rewrite.split(noted)["figures"][0]
    assert "시험하지" not in figure and graph in figure
    item = rewrite.make_input(noted, {}, SOURCES)
    views = [dict(sha256=sha256(g.encode()).hexdigest(), note="대표 순서입니다. 실행으로 시험하지 않았습니다.")
             for g in (graph, 'flowchart TB\n  v1["꺼내기"]')]
    assert {v["note"] for v in rewrite.place_views(item, CARD, views)} == {"대표 순서입니다."}


def test_dropped_names_are_shown_to_the_reviewer():
    assert rewrite.removed_names(ITEM, "`Queue::push`") == ["Queue::pop"]


def test_sources_stay_inside_the_tree(tmp_path):
    root = tmp_path / "src"
    root.mkdir()
    (root / "a.cpp").write_text("one\ntwo\nthree\n", "utf8")
    (tmp_path / "secret").write_text("x", "utf8")
    assert rewrite.read_sources(root, ["a.cpp:2-3", "a.cpp"]) == {"a.cpp:2-3": "two\nthree", "a.cpp": "one\ntwo\nthree"}
    for place in ("../secret", "a.cpp:3-9"):
        with pytest.raises(ValueError):
            rewrite.read_sources(root, [place])


def test_routes_open_the_top_when_the_guide_is_last():
    inputs = {"v": dict(role="vendor", output="v.md", summary="# 제목\n\n## 적용 전 {#reader-guide}\n"),
              "d": dict(role="developer", output="d.md", summary=rewrite.render(ITEM, CARD))}
    routes = {role: dict(title=role, lead="시작합니다.", questions={key: f"{role} 질문입니까?"})
              for role, key in zip(FIELDS, ("v", "d"))}
    text = render_routes(inputs, routes)
    assert "(v.md#reader-guide)" in text and "(d.md)" in text


@pytest.fixture
def project(tmp_path, monkeypatch):
    pages = tmp_path / "pages"
    pages.mkdir()
    (pages / "queue.md").write_text(PAGE, "utf8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src/queue.cpp").write_text(SOURCES["queue.cpp:1-3"], "utf8")
    save(tmp_path / "sections.yaml", dict(sections=[dict(id="queue", title="큐 처리", output="queue.md", group="For Developers")]))
    save(tmp_path / "terms.yaml", dict(terms=[dict(term="요청", definition="처리할 일을 담은 단위입니다.")]))
    save(tmp_path / "sdd.yaml", dict(
        source=dict(root=str(tmp_path / "src")), output=dict(sdd_dir=str(pages)),
        paths=dict(sections_file=str(tmp_path / "sections.yaml"), glossary_file=str(tmp_path / "terms.yaml")),
        agent=dict(kind="cli", runner="codex", command=["codex"], model="m")))
    save(tmp_path / "sources.json", dict(queue=["queue.cpp:1-3"]))
    answers = dict(writer=CARD, reader=ANSWERS, technical=PASS)
    monkeypatch.setattr("sdd.design_study.revision_review.invoke",
                        lambda config, folder, role: lambda *a: answers[role])

    def command(*extra):
        config = str(tmp_path / "sdd.yaml")
        return main(["--config", config, "reader-rewrite", "--reader", config, "--reviewer", config,
                     "--sources", str(tmp_path / "sources.json"), "--out", str(tmp_path / "out"), *extra])
    return tmp_path, answers, command


def test_start_page_is_rewritten_only_on_request(project):
    root, answers, command = project
    rows = read_json(root / "sections.yaml")["sections"]
    save(root / "sections.yaml", dict(sections=[dict(id="index", title="문서 안내", output="index.md", group="시작하기"), *rows]))
    (root / "pages/index.md").write_text(START_PAGE, "utf8")
    assert command() == 0
    assert [p.name for p in (root / "out/pages").iterdir()] == ["queue.md"]
    answers["writer"] = dict(intro="큐는 처리할 일을 보관하는 곳입니다.", additions=[], missing=[],
                             sections=[dict(id="overview", title="소개", body="[넣는 순서](queue.md)를 읽습니다.")])
    assert command("--page", "index") == 0
    assert "(queue.md)" in (root / "out/pages/index.md").read_text("utf8")


def test_command_writes_only_passing_pages(project, capsys):
    root, answers, command = project
    assert command() == 0
    assert (root / "out/pages/queue.md").read_text("utf8") == rewrite.render(ITEM, CARD)
    assert (root / "pages/queue.md").read_text("utf8") == PAGE
    assert read_json(root / "out/rewrites.json")["queue"]["passed"]


def test_command_reports_failure_and_unknown_pages(project, capsys):
    root, answers, command = project
    answers["writer"] = edited(("missing",), ["포매터"])
    answers["technical"] = dict(assessment="x", findings=[dict(impact="blocked_task", location="pop", reason="막혔습니다.")])
    assert command() == 1
    assert "포매터" in capsys.readouterr().out and not (root / "out/pages/queue.md").exists()
    assert command("--page", "nope") != 0
    assert "Unknown reader pages" in capsys.readouterr().err


def test_menu_group_decides_the_audience(project):
    root, answers, command = project
    menu = read_json(root / "sections.yaml")
    menu["sections"][0]["group"] = "For Vendors"
    save(root / "sections.yaml", menu)
    # The fixture's card adds pseudo-code, which only developer pages may contain.
    assert command("--rounds", "1") == 1
    history = read_json(root / "out/rewrites.json")["queue"]["history"]
    assert "만들지 마세요" in history[0]["mechanical"][0]


@pytest.mark.parametrize("text", [
    "구성이 검증되지 않았으면 시작하지 마세요. 요청이 남습니다.",
    "장치를 확인하지 못하면 중단합니다.",
    "오류를 처리하는 코드 경로입니다.",
    "SKIP은 시험을 건너뛰었다는 뜻이며 합격이 아닙니다.",
    "WSL에서는 장치 연결을 확인합니다.",
    "오류 코드를 확인한 뒤 다시 시도하세요.",
    "실측한 지연이 33ms를 넘으면 해상도를 낮추세요.",
    "실측한 지연이 33.3ms를 넘으면 해상도를 낮추세요.",
    "초기화를 실행하지 않았다면 시작하지 마세요.",
    "장치를 아직 실행하지 않았더라도 이 장을 읽으세요.",
    "구성이 검증되지 않았다면 중단합니다.",
])
def test_product_conditions_are_not_checking_records(text):
    assert rewrite.without_work_log(text) == text
    assert not rewrite.WORK_LOG.search(text)


@pytest.mark.parametrize("text", [
    "지원 여부는 코드 대조에 따른 추론이며 실측 결과가 아니므로, 담당자에게 확인하세요.",
    "HDR을 지원합니다. 실측한 장치에서는 HDR이 동작하지 않았습니다.",
    "지연은 33ms입니다. 실측은 1080p에서만 수행했습니다.",
    "재시작하면 복구됩니다. 이 결론은 코드 대조에 따른 추론입니다.",
    "재시작하면 복구됩니다. 이 동작은 소스를 읽은 결과이며, 실행으로 관찰하지 않았습니다.",
    "실측은 1080p에서만 수행했습니다. 지연은 33ms입니다.",
    "재시작하면 복구됩니다. 실측한 기록이 아닙니다.",
    "재시작하면 복구됩니다. 정적 추론으로 얻은 결론입니다.",
    "재시작하면 복구됩니다. 소스만 확인한 결과입니다.",
    "재시작하면 요청이 복구됩니다. 실제 장치에서는 확인하지 못했습니다.",
    "재시작하면 요청이 복구됩니다. 실제 장치에서는 시험하지 않았습니다.",
    "재시작하면 복구됩니다. 이는 정적 추론입니다.",
    "재시작하면 복구되며, 실제 장치에서는 검증되지 않았습니다.",
    "장치를 획득하며, 실행으로 시험하지 않았습니다.",
    "재시작하면 복구됩니다. 측정한 기록이 아닙니다.",
    "재시작하면 복구됩니다. 실제로 수행한 결과가 아닙니다.",
])
def test_ambiguous_evidence_requires_review(text):
    with pytest.raises(ValueError, match="Review"):
        rewrite.without_work_log(text)
    with pytest.raises(ValueError, match="Review"):
        rewrite._plain_view({"notes": [text]})


def test_qualification_in_a_separate_note_is_not_dropped():
    with pytest.raises(ValueError, match="Review"):
        rewrite._plain_view({"notes": ["지원합니다.", "이 동작은 소스를 읽은 결과이며 실행으로 관찰하지 않았습니다."]})


def test_measurement_condition_stays_within_its_sentence():
    text = "정상 사례이며 실측한 결과가 아닙니다. 큐가 비면 스레드는 대기합니다."
    assert rewrite.without_work_log(text) == "정상 사례입니다. 큐가 비면 스레드는 대기합니다."
    assert rewrite.WORK_LOG.search("실측한 화면 지연은 33ms입니다.")


def test_rewrite_preserves_local_explanations_for_every_audience():
    from sdd.editorial import READING_FLOW

    for role in rewrite.WRITE:
        prompt = rewrite.write_prompt(role)
        assert prompt.count(READING_FLOW) == 1
        assert "각 장을 따로 읽거나 그림을 해석할 때 필요한" in prompt
