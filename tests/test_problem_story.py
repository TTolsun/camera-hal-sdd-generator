import pytest

from sdd.design_study import problem_story
from sdd.design_study.book_translation import _slots
from sdd.design_study.book_view import _section


PROBLEM = dict(question="왜 다음 프레임도 밝을까?", importance="적용 시점", terms=["delay"])
RECORDS = {"design.md": "Writing at frame 3 is too late.\nLocking costs one frame.",
           "api.h": "Results report applied values.",
           "driver.cpp": "schedule(frame + 2);\n…\nnotify();"}
CONTEXT = {"before": "센서 설정", "after": "결과 확인"}


@pytest.fixture
def draft():
    return dict(sections=[
        dict(heading="3번에서 바꾸면 늦는 이유", paragraphs=["3번에서 쓰면 이미 늦습니다."],
             nodes=[], edges=[], visual_reason="시점 하나만 설명합니다.",
             evidence=[dict(file="design.md", quote="Writing at frame 3 is too late.")]),
        dict(heading="두 프레임 전에 예약하면", paragraphs=["잠그면 한 프레임을 잃습니다.",
                                                   "이 구현에서는 1번에서 예약하고 3번 결과를 확인합니다."],
             nodes=["1번", "3번"], edges=[dict(start=1, end=2, label="반영")],
             visual_reason="예약과 반영 사이의 지연을 보여 줍니다.",
             evidence=[dict(file="design.md", quote="Locking costs one frame."),
                       dict(file="driver.cpp", quote="schedule(frame + 2);"),
                       dict(file="api.h", quote="Results report applied values.")]),
    ])


def test_review_sees_story_and_support_but_reader_only_sees_story(draft):
    def writer(system, payload, schema):
        assert payload == dict(problem=PROBLEM, records=RECORDS, context=CONTEXT,
                               max_nodes=2, feedback=["시점을 확인하세요."])
        assert "기준 시점" in system and "공개 API" in system
        return draft

    made = problem_story.write(PROBLEM, RECORDS, CONTEXT, 2, writer, ["시점을 확인하세요."])
    story, paths = problem_story.render(made, RECORDS, 2)
    assert paths == ["design.md", "driver.cpp", "api.h"]
    assert story.startswith("## ") and story.count("## ") == 2
    assert story.count("~~~") == 0 and "flowchart TB" in story
    assert story.index("flowchart TB") < story.index("이 구현에서는")
    assert not any(path in story for path in paths)
    assert "Locking" not in story and "시점 하나만" not in story
    _section("# 촬영\n\n" + story, 2)
    fields, _ = _slots(story, 2)
    assert list(fields.values())[-2:] == ["반영", "이 구현에서는 1번에서 예약하고 3번 결과를 확인합니다."]

    def reviewer(system, payload, schema):
        assert "검산" in system and "기각 이력" in system
        assert payload == dict(problem=PROBLEM, context=CONTEXT, records=RECORDS, draft=draft, story=story)
        return dict(issues=["첫 문단에서 어떤 설정인지 설명하세요."], rationale="변경 대상 누락")

    verdict = problem_story.review(PROBLEM, RECORDS, CONTEXT, draft, story, reviewer)
    assert verdict["issues"] == ["첫 문단에서 어떤 설정인지 설명하세요."]


@pytest.mark.parametrize("change", [
    dict(evidence=[]), dict(visual_reason="   "), dict(paragraphs=["## 추가 제목"]),
    dict(paragraphs=["첫 줄\n두 번째 줄"]), dict(paragraphs=["| 열 |"]),
    dict(heading="두 프레임 전에 예약하면"),
    dict(evidence=[dict(file="api.h", quote="Locking costs one frame.")]),
    dict(evidence=[dict(file="invented", quote="Locking costs one frame.")]),
    dict(evidence=[dict(file="driver.cpp", quote="schedule(frame + 2); … notify();")]),
    dict(evidence=[dict(file="driver.cpp", quote="schedule(frame + 2);\n…\nnotify();")]),
    dict(evidence=[dict(file="design.md", quote="Locking costs two frames.")]),
    dict(nodes=["한 개"]), dict(nodes=["하나", "둘", "셋"]),
    dict(nodes=["하나", "둘"], edges=[dict(start=1, end=3, label="예약")]),
])
def test_invalid_section_rejected_on_generation_and_reload(draft, change):
    draft["sections"][0].update(change)
    with pytest.raises(ValueError):
        problem_story.write(PROBLEM, RECORDS, CONTEXT, 2, lambda *_: draft)
    with pytest.raises(ValueError):
        problem_story.render(draft, RECORDS, 2)


def test_later_verbatim_quote_survives_similar_line(draft):
    records = dict(RECORDS, **{"design.md": "Locking  costs one frame.\n" + RECORDS["design.md"]})
    problem_story.render(draft, records, 2)


def test_story_size_and_verdict(draft):
    for count in (1, 5):
        with pytest.raises(ValueError):
            problem_story.render(dict(sections=draft["sections"][:1] * count), RECORDS, 2)
    story, _ = problem_story.render(draft, RECORDS, 2)
    with pytest.raises(ValueError):
        problem_story.review(PROBLEM, RECORDS, CONTEXT, draft, story,
                             lambda *_: dict(issues=[], rationale=""))
