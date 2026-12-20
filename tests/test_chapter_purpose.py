"""Keep the chapter's subject through planning, blind reading and volume editing."""
from types import SimpleNamespace

import pytest

from sdd import editorial
from sdd.design_study import author, decisions_book, evaluation, full_edition, routes
from sdd.design_study.volume_judge import judge


def test_route_repairs_question_and_preserves_internal_task():
    seen = []
    question = "두 사용자가 동시에 열면 누가 기다리는가?"

    def ask(system, data, schema):
        assert "대상·책임" in system
        seen.append(data.get("correction"))
        return dict(title="파일 공유", premise="사용권을 조정합니다.", chapters=[
            dict(title=question if len(seen) == 1 else "공유 파일의 사용권 획득",
                 task=question, picks=[dict(file=1, symbols=["open"])], prior=[])])

    plan = routes.route(["file.cc"], {}, None, ask, 12000)
    assert len(seen) == 2 and seen[1]
    snap = dict(files={"file.cc": dict(symbols=[], includes=[])}, source_commit="a")
    spec = decisions_book.specifications(snap, {}, plan, {})["chapter-01"]
    title, task, *_ = spec["goal"].splitlines()
    assert title.endswith("공유 파일의 사용권 획득") and question not in title
    assert task.endswith(question) and spec["tasks"] == [question]
    assert editorial._example("purpose") in editorial.writing_prompt(author.SYSTEM, spec["goal"])
    assert editorial._example("purpose") in editorial.repair_prompt(
        "write", author.SYSTEM, {"feedback": "제목과 도입의 불일치를 수정하세요."})


def test_blind_reading_only_sees_public_text_and_task():
    def ask(system, data, schema):
        if "task" in data:
            assert set(data) == {"article", "task"}
            assert "첫 그림" in system
            return dict(role="신입", answer="거절", solved=True, basis="오류 결과")
        assert "검증용 반례만" in system
        return dict(task_1=dict(outcome="sequence", resolved=True, file="queue.cc",
                                reason="접수와 완료를 구분할 맥락이 없음", revision="처리 주체부터 설명"))

    result = evaluation.evaluate("오류가 나면 거절합니다.", {"queue.cc": "reject();"}, ["실패 결과"], ask)
    assert not result["passed"] and "처리 주체" in result["feedback"]


def test_volume_compares_initial_scope_even_after_reordering():
    initial = {"one.md": dict(title="파일 열기", task="잠긴 파일 처리"),
               "two.md": dict(title="파일 닫기", task="기록 중 종료")}
    pages = {"index.md": "# 안내", "two.md": "# 저장 완료", "one.md": "# 파일 접근"}
    nav = dict(pages=[dict(path=name.replace(".md", ".html")) for name in pages])

    def ask(system, data, schema):
        assert data["chapter_purposes"]["two.md"]["task"] == "기록 중 종료"
        assert data["articles"]["two.md"] == "# 저장 완료"
        assert "제목 변경으로 덮지" in system
        return dict(coverage=["two.md", "one.md"], issues=["two.md 종료 조건 누락"], rationale="대기 조건")

    verdict = judge(pages, pages, nav, [], full_edition._with_purposes(ask, initial))
    assert verdict["issues"]
    assert full_edition._with_purposes(ask, None) is ask
    with pytest.raises(ValueError, match="모든 장"):
        full_edition.edit(SimpleNamespace(chapter_purposes={"one.md": initial["one.md"]}),
                          None, None, None, None, pages)


def test_getting_started_has_one_unnumbered_entry_and_no_chapter_aliases():
    from sdd.design_study.entry_guide import EN_TITLE, TITLE, opening

    guide = opening("공유 파일을 쓰려면 사용권을 먼저 확인합니다.")
    assert guide.startswith("# 한눈에 보기\n\n")
    assert "시작하기" not in guide
    pages = {"index.md": guide, "chapter-01.md": "# 파일 사용권"}
    menu = full_edition.classify(pages, lambda *_: {"chapter-01.md": "developer"})
    assert [k for k, v in menu.items() if v == "start"] == ["index.md"]
    nav = full_edition.navigation(pages, dict(pages=[
        dict(path="index.html", group="start", ko=TITLE, en=EN_TITLE),
        dict(path="chapter-01.html", group="developer", ko="파일 사용권", en="File access")]))
    assert nav["ko"][0] == ("시작하기", "한눈에 보기", "index.html")
    with pytest.raises(ValueError):
        full_edition.classify(pages, lambda *_: {"chapter-01.md": "start"})
