import pytest

from sdd.design_study.evaluation import evaluate


SOURCES = {"pipe.cpp": "if (ready) send();"}
ANSWER = {"solved": True, "role": "개발자", "answer": "준비가 끝나면 전송합니다.", "basis": "전송 조건 절"}
PASS = {"resolved": True, "outcome": "pass", "file": "pipe.cpp", "reason": "ready 검사와 일치", "revision": ""}


def test_readers_see_only_their_task_and_comparison_cannot_steer_rewrite():
    calls = []
    fail = dict(PASS, outcome="visual", reason="실패 경로 누락", revision="실패 분기를 표시")
    responses = iter([ANSWER, ANSWER, {"task_1": PASS, "task_2": fail},
                      {"recovered": "전송", "missing": "비공개 대조 정보", "differences": "없음"}])

    def ask(system, payload, schema):
        calls.append(payload)
        assert schema["additionalProperties"] is False
        return next(responses)

    result = evaluate("원고", SOURCES, ["전송 조건", "실패 조건"], ask, reference="대조 문서")
    assert calls[:2] == [{"article": "원고", "task": t} for t in ["전송 조건", "실패 조건"]]
    assert calls[2] == {"article": "원고", "sources": SOURCES, "answers": result["answers"]}
    assert calls[3]["reference"] == "대조 문서"
    assert not result["passed"]
    assert result["feedback"] == "task_2 (visual) 실패 경로 누락 실패 분기를 표시"
    assert result["comparison"]["missing"] == "비공개 대조 정보"


def test_no_reference_needs_no_comparison():
    replies = iter([ANSWER, {"task_1": PASS}])
    result = evaluate("원고", SOURCES, ["전송 조건"], lambda *_: next(replies))
    assert result["passed"] and not result["feedback"] and result["comparison"] is None


def test_renderer_entities_explained_without_rewriting_evidence():
    from sdd.mermaid_text import label

    article = '```mermaid\nflowchart TB\n  v1["' + label("uint32_t") + '"]\n```'
    answers = iter([ANSWER, {"task_1": PASS}])

    def ask(system, payload, schema):
        assert "#95; → _" in system and "#35; → #" not in system
        assert payload["article"] == article and "uint32#95;t" in article
        return next(answers)

    assert evaluate(article, SOURCES, ["변환"], ask)["passed"]


@pytest.mark.parametrize("tasks", [[], [" "], ["전송", "전송 "], "전송"])
def test_invalid_tasks_do_not_call_model(tasks):
    with pytest.raises(ValueError):
        evaluate("원고", SOURCES, tasks, lambda *_: pytest.fail("invalid tasks"))


@pytest.mark.parametrize("verdict", [
    {}, {"task_2": PASS}, {"task_1": dict(PASS, outcome="analysis")},
    {"task_1": dict(PASS, file="other.cpp")}, {"task_1": dict(PASS, reason=" ")},
    {"task_1": dict(PASS, outcome="ok")}, {"task_1": PASS, "task_2": PASS},
])
def test_malformed_or_unsupported_judgment_fails_closed(verdict):
    replies = iter([ANSWER, verdict])
    with pytest.raises(ValueError):
        evaluate("원고", SOURCES, ["전송"], lambda *_: next(replies))


@pytest.mark.parametrize("solved,resolved", [(False, True), (True, False), (False, False)])
def test_correct_abstention_does_not_solve_a_source_answerable_task(solved, resolved):
    replies = iter([dict(ANSWER, solved=solved, answer="원고로는 알 수 없습니다."),
                    {"task_1": dict(PASS, resolved=resolved)}])
    result = evaluate("전송 가능", SOURCES, ["전송 조건"], lambda *_: next(replies))
    assert not result["passed"]
    assert result["evaluations"]["task_1"]["outcome"] == "explanation"
    assert result["feedback"]


def test_multiple_evidence_paths_preserve_rejection_and_require_every_source():
    sources = dict(SOURCES, **{"queue.cpp": "send();"})
    for paths in ("pipe.cpp, queue.cpp", "pipe.cpp, missing.cpp", "pipe.cpp, "):
        verdict = dict(PASS, outcome="analysis", file=paths, revision="조건 수정")
        replies = iter([ANSWER, {"task_1": verdict}])
        if paths.endswith("queue.cpp"):
            result = evaluate("원고", sources, ["전송 조건"], lambda *_: next(replies))
            assert not result["passed"] and "조건 수정" in result["feedback"]
            assert result["evaluations"]["task_1"]["file"] == paths
        else:
            with pytest.raises(ValueError, match="소스"):
                evaluate("원고", sources, ["전송 조건"], lambda *_: next(replies))


@pytest.mark.parametrize("workers", [1, 2])
def test_fatal_chapter_error_stops_queued_calls(workers):
    from sdd.design_study.decisions_book import write_chapters

    called = []

    def write(key):
        called.append(key)
        if key == 0:
            raise RuntimeError("quota")

    with pytest.raises(RuntimeError, match="quota"):
        write_chapters(range(7), write, workers)
    assert 0 in called and set(called) <= set(range(workers))


def test_repair_receives_all_cited_windows_including_literal_comma_path():
    from sdd.design_study.__main__ import _next_action

    sources = {"pipe.cpp": "a", "queue.cpp": "b", "a,b.cpp": "c", "other": "d"}
    verdicts = {"one": dict(PASS, outcome="visual", file="pipe.cpp, queue.cpp"),
                "two": dict(PASS, outcome="analysis", file="a,b.cpp"), "ok": dict(PASS, file="other")}
    action, evidence = _next_action("repair", False, verdicts, sources, {}, {}, {}, "", "", "", 10000)
    assert action == "repair"
    assert evidence == {"pipe.cpp": "a", "queue.cpp": "b", "a,b.cpp": "c"}
