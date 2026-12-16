from copy import deepcopy

import pytest

from sdd.design_study.concept_titles import arrange


KO = {"index.md": "# 설계서\n\n안내\n\n## 구성\n\n표\n",
      "chapter-01.md": "# 왜 기다릴까요?\n\n## 확인\n\n~~~text\n## 예시\n~~~\n\n### 예외\n\n조건\n\n"
                       "## 문제\n\n버퍼 2개가 와도 Request가 대기합니다.\n\n원인을 조사합니다.\n",
      "chapter-02.md": "# 언제 제출할까요?\n\n## 준비\n\n제출 조건입니다.\n"}
NAV = dict(aliases={"chapter-01.html": ["request"]}, source_commit="a"*40, pages=[
    dict(path="index.html", group="start", ko="개요", en="Overview"),
    dict(path="chapter-01.html", group="dev", ko="요청", en="Request", extra="keep"),
    dict(path="chapter-02.html", group="dev", ko="버퍼", en="Buffer")])


def _plan():
    return dict(chapters=[
        dict(path="chapter-02.html", title="버퍼 제출 조건", ko="버퍼 제출", en="Buffer submission",
             sections=[dict(id="2.1", heading="버퍼 준비")]),
        dict(path="chapter-01.html", title="요청 완료 조건", ko="요청 완료", en="Request completion",
             sections=[dict(id="1.2", heading="버퍼 반환 후 대기"), dict(id="1.1", heading="완료 예외")])],
        edits=[dict(id="1.2", text="버퍼 2개가 돌아와도 Request는 대기합니다.")])


def test_one_call_for_full_volume_preserves_untouched_blocks_and_addresses():
    original = deepcopy((KO, NAV))
    calls = []

    def ask(system, data, schema):
        calls.append(data)
        assert data["feedback"] == ["도입 중복"]
        assert data["editable"] == ["1.2", "2.1"]
        assert data["introduction"] == KO["index.md"]
        assert "### 예외\n\n조건" in data["chapters"][0]["sections"]["1.1"]
        assert data["chapters"][1]["en"] == "Buffer"
        return _plan()

    pages, nav, plan = arrange(KO, NAV, ask, ["도입 중복"])
    assert len(calls) == 1 and plan == _plan() and (KO, NAV) == original
    assert list(pages) == ["index.md", "chapter-02.md", "chapter-01.md"]
    assert pages["index.md"] == KO["index.md"]
    assert pages["chapter-01.md"] == (
        "# 요청 완료 조건\n\n## 버퍼 반환 후 대기\n\n버퍼 2개가 돌아와도 Request는 대기합니다.\n\n"
        "원인을 조사합니다.\n\n## 완료 예외\n\n~~~text\n## 예시\n~~~\n\n### 예외\n\n조건\n")
    assert nav == dict(NAV, pages=[NAV["pages"][0],
        dict(NAV["pages"][2], ko="버퍼 제출", en="Buffer submission"),
        dict(NAV["pages"][1], ko="요청 완료", en="Request completion")])


def test_optional_edits_and_group_order():
    plan = dict(_plan(), edits=[])
    pages, _, _ = arrange(KO, NAV, lambda *_: plan)
    assert "버퍼 2개가 와도 Request가 대기합니다." in pages["chapter-01.md"]
    nav = deepcopy(NAV)
    nav["pages"][1]["group"] = "start"
    with pytest.raises(ValueError, match="그룹"):
        arrange(KO, nav, lambda *_: plan)


@pytest.mark.parametrize("change", [
    dict(path="chapter-02.html"), dict(path="chapter-03.html"), dict(group="other"),
    dict(ko="버퍼제출"), dict(en="BUFFER submission"), dict(en="요청"),
    dict(title="왜 기다릴까요"), dict(title="대기?"), dict(title="개요"), dict(title="**완료**"),
    dict(sections=[dict(id="1.1", heading="대기")]),
    dict(sections=[dict(id="1.1", heading="대기"), dict(id="2.1", heading="반환")]),
    dict(sections=[dict(id="1.1", heading="대기"), dict(id="1.1", heading="반환")]),
    dict(sections=[dict(id="1.1", heading="대기"), dict(id="1.2", heading="대기")]),
    dict(sections=[dict(id="1.1", heading="다음 확인"), dict(id="1.2", heading="반환")]),
])
def test_reject_invalid_chapters_and_sections(change):
    plan = _plan()
    plan["chapters"][1].update(change)
    with pytest.raises(ValueError):
        arrange(KO, NAV, lambda *_: plan)


@pytest.mark.parametrize("edits", [
    _plan()["edits"] * 2, [dict(id="1.1", text="그림 삭제")],
    [dict(id="1.2", text="버퍼 3개가 와도 Request가 대기합니다.")],
    [dict(id="1.2", text="버퍼 2개가 와도 대기합니다.")],
    [dict(id="2.1", text="## 추가")], [dict(id="2.1", text="준비\n\n추가")],
])
def test_protect_structure_and_facts(edits):
    with pytest.raises(ValueError):
        arrange(KO, NAV, lambda *_: dict(_plan(), edits=edits))
