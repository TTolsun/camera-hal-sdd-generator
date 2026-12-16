import pytest

from sdd.design_study.bridges import revise


LEAD = "Sensor가 2개이면 경로를 모두 확인합니다."
CHANGE = "밝기 차이를 좁히려면 Sensor가 2개일 때 양쪽 경로를 확인합니다."
STORY = "## 노출 차이\n\n두 센서가 합류합니다.\n\n## 대기\n\n한 번 더 기다립니다.\n"
FIRST = "# 센서\n\n## 장치 구분\n\n" + LEAD + "\n\n~~~text\n" + LEAD + "\n~~~\n\n두 센서는 별개입니다.\n"
LAST = "## 결과\n\n결과를 확인합니다.\n"
OLD = {"index.md": "# 개요\n", "chapter-01.md": FIRST + "\n" + LAST,
       "chapter-02.md": "# 버퍼\n\n## 반환\n\n반환을 기다립니다.\n"}
PAGES = {**OLD, "chapter-01.md": FIRST.replace("# 센서", "# 왜 밝기가 다를까요?") + "\n" + STORY + "\n" + LAST}


def test_selected_offsets_preserve_duplicates_and_case():
    def ask(system, data, schema):
        assert data["feedback"] == ["도입을 다듬으세요."]
        assert data["story"] == STORY
        leads = data["candidates"]
        assert [p["original"] for p in leads] == [LEAD, "두 센서는 별개입니다.", "결과를 확인합니다."]
        assert leads[0]["required"] and leads[0]["title"] == "왜 밝기가 다를까요?"
        assert "노출 차이" in leads[1]["after"]
        return dict(edits=[dict(id=2, text="두 센서가 별개라면 밝기는 어떻게 맞출까요?"),
                           dict(id=1, text=CHANGE)])

    before = dict(PAGES)
    result = revise(OLD, PAGES, "chapter-01.html", STORY, ask, ["도입을 다듬으세요."])
    assert before == PAGES and list(result) == list(PAGES)
    assert result["chapter-01.md"] == PAGES["chapter-01.md"].replace(LEAD, CHANGE, 1).replace(
        "두 센서는 별개입니다.", "두 센서가 별개라면 밝기는 어떻게 맞출까요?")
    assert result["chapter-02.md"] == OLD["chapter-02.md"]


def test_new_chapter_edits_neighbors_only():
    pages = {"index.md": OLD["index.md"], "chapter-01.md": OLD["chapter-01.md"],
             "chapter-03.md": "# 새 사례\n\n" + STORY, "chapter-02.md": OLD["chapter-02.md"]}

    def ask(system, data, schema):
        assert [p["original"] for p in data["candidates"]] == ["결과를 확인합니다.", "반환을 기다립니다."]
        return dict(edits=[dict(id=1, text="두 센서의 결과를 확인합니다.")])

    result = revise(OLD, pages, "chapter-03.html", STORY, ask)
    assert result == {**pages, "chapter-01.md": OLD["chapter-01.md"].replace("결과를", "두 센서의 결과를")}


@pytest.mark.parametrize("text", [
    LEAD, LEAD + "\n\n## 다른 절", "# " + LEAD, "* " + LEAD, LEAD + "<b>중요</b>",
    "**" + LEAD + "**", LEAD + " [링크](주소)", LEAD + " {#id}", LEAD + " | 표",
    LEAD.replace("2", "3"), LEAD.replace("Sensor", "Driver"), LEAD + "\u2028추가",
])
def test_reject_markup_or_changed_facts(text):
    with pytest.raises(ValueError):
        revise(OLD, PAGES, "chapter-01.html", STORY, lambda *_: dict(edits=[dict(id=1, text=text)]))


@pytest.mark.parametrize("ids", [[], [2], [1, 1], [1, 7]])
def test_bad_edit_ids(ids):
    with pytest.raises(ValueError):
        revise(OLD, PAGES, "chapter-01.html", STORY,
               lambda *_: dict(edits=[dict(id=i, text=CHANGE) for i in ids]))


def test_fail_before_cli_on_altered_input():
    for pages, story in [(dict(PAGES, **{"index.md": "# 교체"}), STORY), (PAGES, STORY + "임의 변경")]:
        with pytest.raises(ValueError):
            revise(OLD, pages, "chapter-01.html", story, lambda *_: pytest.fail("unexpected call"))
