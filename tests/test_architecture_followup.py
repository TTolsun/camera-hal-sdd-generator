import pytest

from sdd.design_study import followup


SOURCE = "이미 확인\nkeep();\nskip();\nif (ready) send();\n기존 설명"
SEEN = [[SOURCE.index("기존"), len(SOURCE)], [0, 5], [3, SOURCE.index("keep")],
        [SOURCE.index("skip"), SOURCE.index("if")]]
GAP = dict(question="언제 전송할까?", reason="조건 미상", concepts=[1], terms=["send"])
KNOWN = dict(name="대기", principle="준비될 때까지 기다린다", evidence=[dict(file="a.cpp", quote="skip();")])
PICK = dict(id=1, anchors=["send"])


def answer(quote="if (ready) send();", index=1):
    ref = dict(id=index, quote=quote)
    return dict(concepts=[dict(name="전송 조건", principle="준비되면 전송한다",
                               example="준비된 경우", limit="실패 동작 미상", evidence=[ref, ref])],
                remaining="")


@pytest.fixture
def run(monkeypatch):
    def read(repo, commit, paths, mode):
        assert (repo, commit, paths, mode) == ("repo", "revision", ["a.cpp"], "source")
        return {"a.cpp": SOURCE}

    monkeypatch.setattr(followup, "corpus", read)

    def invoke(*responses, seen=SEEN, gap=GAP, budget=512):
        replies = iter(responses)
        calls = []

        def ask(system, payload, schema):
            calls.append(payload)
            return next(replies)

        result = followup.investigate("repo", "revision", {"a.cpp": dict(symbols=[], includes=[])},
                                      [KNOWN], gap, {"a.cpp": seen}, budget, ask)
        return result, calls
    return invoke


def test_ranking_uses_global_symbols_edges_and_siblings():
    files = {p: dict(includes=[], symbols=[]) for p in (
        "a.cpp", "src/api.h", "z/client.cc", "src/api.cc", "s/far.cpp", "b.cc")}
    files["a.cpp"]["includes"] = ["src/api.h"]
    files["z/client.cc"]["includes"] = ["a.cpp"]
    files["s/far.cpp"]["symbols"] = ["Pipe::Send"]
    files["a.h"] = dict(includes=[], symbols=[])
    ranked = followup._rank(files, [KNOWN], ["send"])
    assert ranked[:2] == ["s/far.cpp", "a.cpp"]
    assert all(ranked.index(p) < ranked.index("b.cc") for p in ("src/api.h", "z/client.cc", "a.h"))


def test_only_unread_ranges_with_exact_evidence(run):
    result, calls = run(dict(picks=[PICK]), answer("if  (ready) send();"))
    assert calls[1]["windows"] == [dict(id=1, text="keep();\n\n…\nif (ready) send();\n")]
    assert [SOURCE[a:b] for a, b in result["ranges"]["a.cpp"]] == ["keep();\n", "if (ready) send();\n"]
    assert result["concepts"][0]["files"] == ["a.cpp"]
    assert result["concepts"][0]["evidence"] == [dict(file="a.cpp", quote="if (ready) send();")]
    assert not result["remaining"]


def test_anchor_preferred_and_bounded():
    text = "가" * 2200 + "send();" + "나" * 1800
    ranges = followup._sample(text, [[2000, 2100]], ["send"], 512)
    window = "\n…\n".join(text[a:b] for a, b in ranges)
    assert "send();" in window and len(window) <= 512
    assert all(b <= 2000 or a >= 2100 for a, b in ranges)


def test_no_candidates_no_call(run):
    result, calls = run(seen=[[0, len(SOURCE)]])
    assert not calls and not result["ranges"] and not result["concepts"] and result["remaining"]


def test_small_remaining_budget_only_reads_complete_gaps():
    block = "start ready send finish " * 10
    text = block + "X" + block + "Xsend();"
    spans = followup._sample(text, [[240, 241], [481, 482]], ["start", "ready", "send", "finish"], 253)
    assert spans == [[0, 240], [482, len(text)]]


def test_existing_name_can_refine_a_principle(run):
    refinement = answer()
    refinement["concepts"][0]["name"] = KNOWN["name"]
    result, _ = run(dict(picks=[PICK]), refinement)
    assert result["concepts"][0]["name"] == KNOWN["name"]
    assert result["concepts"][0]["principle"] == "준비되면 전송한다"


def test_open_questions_keep_coverage_without_new_claims(run):
    result, _ = run(dict(picks=[]))
    assert not result["ranges"] and result["remaining"]
    duplicate = answer()
    duplicate["concepts"][0]["principle"] = "  준비될  때까지\n기다린다  "
    for reply in [duplicate, dict(concepts=[], remaining="확인할 수 없음")]:
        result, _ = run(dict(picks=[PICK]), reply)
        assert result["ranges"] and result["remaining"] and not result["concepts"]


@pytest.mark.parametrize("pick", [[PICK, PICK], [dict(PICK, id=2)], [dict(PICK, id=True)],
                                  [dict(PICK, path="other.cc")]])
def test_invalid_selection(run, pick):
    with pytest.raises(ValueError):
        run(dict(picks=pick), budget=1024)


@pytest.mark.parametrize("reply", [answer("skip();"), answer("keep(); if (ready)"),
                                   answer(index=2), dict(concepts=[], remaining=" ")])
def test_rejects_old_or_spliced_quotes_and_unexplained_failure(run, reply):
    with pytest.raises(ValueError):
        run(dict(picks=[PICK]), reply)


def test_rejects_invalid_inputs(run):
    with pytest.raises(ValueError):
        run(gap=dict(GAP, concepts=[0]))
    with pytest.raises(ValueError):
        run(seen=[[0, len(SOURCE) + 1]])
    with pytest.raises(ValueError):
        run(budget=511)
