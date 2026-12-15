import pytest

from sdd.design_study import book_research


GAP = dict(question="누가 요청을 취소하나요?", reason="구현 미확인", terms=["cancel"])
TEXT = "구현 시작\nvoid cancel();\n정리 끝"
SOURCE = {"api.h": "void cancel();"}
BOUNDS = {"api.h": [[TEXT.index("void"), TEXT.index(";") + 1]]}


def test_skipped_peer_window_is_still_available_to_later_chapter(monkeypatch):
    text = "a" * 2000
    monkeypatch.setattr(book_research, "corpus", lambda *args: {"a.cpp": text})
    peer = {"a.cpp": [[0, len(text)]]}

    def select(system, data, schema):
        assert [row["chapter"] for row in data["excerpts"]] == [2]
        return dict(picks=[1])

    sources, _, _ = book_research.cross_check(
        "repo", "revision", {"a.cpp": {}}, {}, {}, {1: peer, 2: peer}, ["대조"], 5000, select)
    assert sources == {"a.cpp": text}


def test_peer_evidence_is_reread_without_duplicate_spans(monkeypatch):
    def read(repo, commit, paths, mode):
        assert (repo, commit, mode, paths) == ("repo", "revision", "source", ["api.h"])
        return {"api.h": TEXT}

    def select(system, data, schema):
        assert data["requests"] == ["취소 순서"]
        assert [row["text"] for row in data["excerpts"]] == ["구현 시작\n", "\n정리 끝"]
        return {"picks": [2]}

    monkeypatch.setattr(book_research, "corpus", read)
    peer = {"api.h": [[0, len(TEXT)]]}
    sources, bounds, report = book_research.cross_check(
        "repo", "revision", {"api.h": {}}, SOURCE, BOUNDS, {1: peer, 2: peer}, ["취소 순서"], 500, select)
    assert sources["api.h"] == "void cancel();\n…\n\n정리 끝"
    assert report["ranges"]["api.h"] == [[TEXT.index(";") + 1, len(TEXT)]]
    assert bounds["api.h"] == BOUNDS["api.h"] + report["ranges"]["api.h"]


@pytest.fixture
def expand(monkeypatch):
    def run(*picks, sources=SOURCE, bounds=BOUNDS, budget=800, extra=None):
        texts = {"api.h": TEXT, **(extra or {})}
        files = {name: dict(symbols=["Cancel"] if name == "impl.cpp" else [], includes=[])
                 for name in texts}
        calls = []

        def read(repo, commit, paths, mode):
            assert (repo, commit, mode) == ("repo", "revision", "source")
            return {name: texts[name] for name in paths}

        def ask(system, payload, schema):
            calls.append(payload)
            return dict(picks=[dict(id=i, anchors=["cancel"]) for i in picks])

        monkeypatch.setattr(book_research, "corpus", read)
        return (*book_research.expand("repo", "revision", files, sources, bounds, GAP, budget, ask), calls)
    return run


def test_both_existing_file_and_new_symbol(expand):
    text = "void cancel() { clear(); }"
    sources, bounds, report, calls = expand(1, 2, extra={"impl.cpp": text, "other.cpp": "other"})
    assert report["candidates"] == ["impl.cpp", "api.h", "other.cpp"]
    assert calls[0]["candidates"][1]["partial"]
    assert calls[0]["gap"] == GAP
    assert sources == {"impl.cpp": text, "api.h": "구현 시작\n\n…\nvoid cancel();\n…\n\n정리 끝"}
    a, b = BOUNDS["api.h"][0]
    assert report["ranges"] == {"api.h": [[0, a], [b, len(TEXT)]], "impl.cpp": [[0, len(text)]]}
    assert not report["remaining"]
    assert bounds["api.h"] == [[0, a], [a, b], [b, len(TEXT)]]
    assert len(BOUNDS["api.h"]) == 1 and len(SOURCE) == 1
    _, _, again, calls = expand(sources=sources, bounds=bounds, extra={"impl.cpp": text})
    assert not calls and not again["ranges"] and again["remaining"]


def test_budget_includes_old_windows_and_separators(expand):
    extra = {"impl.cpp": "가" * 2000 + "cancel();" + "나" * 2000}
    sources, bounds, report, _ = expand(2, 1, budget=512, extra=extra)
    assert sum(map(len, sources.values())) <= 512
    assert "cancel();" in sources["impl.cpp"]
    assert len(report["ranges"]) == 2
    assert bounds["impl.cpp"] == report["ranges"]["impl.cpp"]
    assert sources["impl.cpp"] == "\n…\n".join(extra["impl.cpp"][a:b] for a, b in bounds["impl.cpp"])


def test_hold_on_empty_selection_or_full_budget(expand):
    for budget in (len(SOURCE["api.h"]), 100):
        sources, bounds, report, calls = expand(budget=budget)
        assert sources == SOURCE and bounds == BOUNDS and report["remaining"] and not report["ranges"]
        assert len(calls) == int(budget == 100)


@pytest.mark.parametrize("picks", [(0,), (2,), (1, 1), (1.0,), (True,), (1, 2, 3, 4)])
def test_invalid_selection_fails(expand, picks):
    with pytest.raises(ValueError):
        expand(*picks)


@pytest.mark.parametrize("options", [
    dict(sources={"api.h": "stale"}), dict(bounds={"api.h": [[0, len(TEXT) + 1]]}),
    dict(bounds={}), dict(budget=1),
])
def test_bad_input_fails(expand, options):
    with pytest.raises(ValueError):
        expand(**options)
