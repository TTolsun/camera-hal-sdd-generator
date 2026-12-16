from copy import deepcopy

import pytest

from sdd.design_study.restructure import apply_plan, plan, validate


KO = {"index.md": "# 소개\n\n동기\n\n## 역할\n\n| 담당 |\n|---|\n| 카메라 |\n",
      "chapter-01.md": "# 요청\n\n## 제출\n\n출발\n\n## 반환\n\n~~~text\n## 예시\n~~~\n\n### 조건\n\n완료\n",
      "chapter-02.md": "# 버퍼\n\n## 재사용\n\n사용\n\n## 획득\n\n준비\n"}
NAV = dict(source_commit="a"*40, aliases={"chapter-01.html": ["request"]}, pages=[
    dict(path="index.html", group="start", ko="개요", en="Overview"),
    dict(path="chapter-01.html", group="start", ko="요청", en="Request"),
    dict(path="chapter-02.html", group="dev", ko="버퍼", en="Buffer")])
STORY = "## 충돌\n\n상황\n\n## 제약\n\n결론\n"


def _proposal():
    return dict(owner="chapter-02.html", rationale="획득 시점의 제약을 먼저 다룹니다.", chapters=[
        dict(NAV["pages"][1], title="요청", sections=["1.1"]),
        dict(NAV["pages"][2], title="버퍼의 수명", sections=["2.2", "story", "1.2", "2.1"],
             ko="버퍼 수명", en="Buffer lifetime")])


def test_plan_preserves_sections_and_navigation():
    before = deepcopy((KO, NAV))
    problem = dict(question="언제 반환할까?", importance="경합", terms=["buffer"])

    def ask(system, data, schema):
        assert data["feedback"] == ["설명 순서"] and data["problem"] == problem
        assert list(data["chapters"][0]["sections"]) == ["1.1", "1.2"]
        assert data["new_path"] == "chapter-03.html"
        assert data["introduction"] == ["# 소개", "동기"]
        return _proposal()

    result = plan(KO, NAV, problem, ask, ["설명 순서"])
    pages, nav, owner = apply_plan(KO, NAV, result, STORY)
    assert owner == "chapter-02.html" and pages["index.md"] == KO["index.md"]
    assert pages["chapter-01.md"] == "# 요청\n\n## 제출\n\n출발\n"
    assert pages["chapter-02.md"] == ("# 버퍼의 수명\n\n## 획득\n\n준비\n\n" + STORY + "\n" +
        KO["chapter-01.md"].split("출발\n\n")[1] + "\n## 재사용\n\n사용\n")
    assert nav["aliases"] == NAV["aliases"]
    assert nav["pages"][2] == dict(NAV["pages"][2], ko="버퍼 수명", en="Buffer lifetime")
    assert (KO, NAV) == before


def test_insert_new_chapter_before_existing_address():
    result = _proposal()
    result["owner"] = "chapter-03.html"
    result["chapters"][1]["sections"].remove("story")
    result["chapters"].insert(1, dict(path=result["owner"], title="사례", group="start",
                                      ko="사례", en="Case", sections=["story"]))
    pages, nav, owner = apply_plan(KO, NAV, result, STORY)
    assert list(pages) == ["index.md", "chapter-01.md", "chapter-03.md", "chapter-02.md"]
    assert [row["path"] for row in nav["pages"]] == [p.replace(".md", ".html") for p in pages]
    assert pages["chapter-03.md"] == "# 사례\n\n" + STORY
    assert owner == "chapter-03.html" and nav["aliases"] == NAV["aliases"]


@pytest.mark.parametrize("change", [
    {"sections": ["story", "2.1", "1.2"]},
    {"sections": ["2.1", "2.2", "1.2", "story", "1.2"]},
    {"sections": ["2.1", "2.2", "1.2", "story", "story"]},
    {"sections": ["2.1", "2.2", "1.2"]},
    {"sections": ["2.1", "2.2", "1.2", "story", "9.1"]},
    {"title": "버퍼"}, {"title": "제목\n## 추가"}, {"en": "한국어"}, {"group": "start"},
    {"path": "chapter-01.html"}, {"path": "chapter-03.html"}, {"path": "../etc.html"},
])
def test_reject_lost_duplicate_or_unsafe_changes(change):
    result = _proposal()
    result["chapters"][1].update(change)
    with pytest.raises(ValueError):
        validate(result, KO, NAV)


def test_owner_and_append_only_changes():
    result = _proposal()
    with pytest.raises(ValueError, match="owner"):
        validate(dict(result, owner="chapter-01.html"), KO, NAV)
    result["chapters"][0]["sections"].append("1.2")
    result["chapters"][1]["sections"] = ["2.1", "2.2", "story"]
    with pytest.raises(ValueError, match="기존 절"):
        validate(result, KO, NAV)


@pytest.mark.parametrize("story", ["# 제목\n\n설명", "## 절\n", "설명\n\n## 절\n\n본문", "## 절\n\n~~~text\n내용"])
def test_invalid_story(story):
    with pytest.raises(ValueError):
        apply_plan(KO, NAV, _proposal(), story)
