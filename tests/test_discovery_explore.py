import json

import pytest

from sdd.cli_agent import build_prompt
from sdd.design_study import explore


def test_batches_count_the_full_wire_prompt_and_preserve_global_edges():
    files = {"shared.h": dict(symbols=["Base"], includes=[])}
    files.update({f"장치/{i}.cpp": dict(symbols=['Name"\\' * 12], includes=["shared.h"])
                  for i in range(20)})
    overhead = len(build_prompt(explore._SYSTEM, json.dumps({"index": []}), explore._SCHEMA))
    budget = overhead + 230
    batches = list(explore.batches(files, budget))
    assert len(batches) > 1
    rows = [r for batch in batches for r in batch]
    assert [(r[0], r[1]) for r in rows] == list(enumerate(files, 1))
    assert rows[0][2] == 20
    assert all(r[-1] == [1] for r in rows[1:])
    for batch in batches:
        assert batch
        payload = json.dumps({"index": batch}, ensure_ascii=False)
        assert len(build_prompt(explore._SYSTEM, payload, explore._SCHEMA)) <= budget


def test_batches_reject_missing_or_unrepresentable_index():
    with pytest.raises(ValueError):
        list(explore.batches({}, 96000))
    with pytest.raises(ValueError, match="main.cpp"):
        list(explore.batches({"main.cpp": dict(symbols=[], includes=[])}, 1))


ROWS = [[7, "device.cc", 0, "Device", [1]], [8, "worker.cc", 0, "Worker", []]]


def _pick(*ids):
    return {"groups": [{"question": "누가 작업을 넘기나요?",
                        "picks": [{"id": i, "anchors": ["submit"]} for i in ids]}]}


def test_select_resolves_only_visible_paths():
    def ask(system, payload, schema):
        assert payload == {"index": ROWS}
        return _pick(8, 7)

    assert explore.select(ROWS, ask) == [
        dict(question="누가 작업을 넘기나요?", files={"worker.cc": ["submit"], "device.cc": ["submit"]})
    ]


@pytest.mark.parametrize("ids", [[1], [9], [7, 7], [7.0], [True], ["7"], ["../other.cc"], []])
def test_select_rejects_unseen_or_duplicate_ids(ids):
    with pytest.raises(ValueError):
        explore.select(ROWS, lambda *_: _pick(*ids))


def test_selection_cannot_inject_a_path_next_to_a_valid_id():
    choice = _pick(7)
    choice["groups"][0]["picks"][0]["path"] = "../other.cc"
    with pytest.raises(ValueError):
        explore.select(ROWS, lambda *_: choice)


def test_spans_merge_neighbors_and_sample_first_and_last_anchor():
    text = "가" * 500 + "start run" + "나" * 2600 + "run" + "다" * 500
    spans = explore.spans(text, ["start", "run", "run", "missing"], 600)
    assert spans[0][0] == 0 and spans[-1][1] == len(text)
    assert all(a < b for a, b in spans)
    assert all(left[1] < right[0] for left, right in zip(spans, spans[1:]))
    assert sum(b - a for a, b in spans) <= 600
    assert [text[a:b].count("run") for a, b in spans] == [0, 1, 0, 1, 0]
    assert explore.spans("짧음", ["없음"], 2) == [[0, 2]]
    with pytest.raises(ValueError):
        explore.spans(text, ["run"], 5)


def test_read_windows_mark_only_real_gaps_and_keep_unicode_offsets(tmp_path, monkeypatch):
    texts = {"device.cc": "가" * 600 + "omitted" + "나" * 2900, "worker.cc": "짧은 본문"}
    seen = []

    def corpus(repo, commit, files, mode):
        assert (repo, commit, mode) == (tmp_path, "abc", "source")
        seen.extend(files)
        return {path: texts[path] for path in files}

    monkeypatch.setattr(explore, "corpus", corpus)
    picks = {path: ["absent"] for path in texts}
    with pytest.raises(ValueError):
        explore.read_windows(tmp_path, "abc", picks, 1023)
    assert not seen
    windows, bounds = explore.read_windows(tmp_path, "abc", picks, 1200)
    assert sorted(seen) == sorted(texts)
    assert windows["worker.cc"] == texts["worker.cc"]
    assert "omitted" not in windows["device.cc"]
    assert windows["device.cc"].count("\n…\n") == 2
    for path, ranges in bounds.items():
        assert windows[path] == "\n…\n".join(texts[path][a:b] for a, b in ranges)
        assert len(windows[path]) <= 600


def test_chapter_preserves_all_quotes_before_context():
    quotes = [str(i) + "x" * 110 for i in range(12)]
    text = ("_" * 500).join(quotes)
    ranges = explore.quoted_spans(text, quotes, 2250)
    result = "\n…\n".join(text[a:b] for a, b in ranges)
    assert len(result) <= 2250 and all(q in result for q in quotes)
    with pytest.raises(ValueError, match="한도"):
        explore.quoted_spans(text, quotes, 500)
    with pytest.raises(ValueError, match="근거"):
        explore.quoted_spans(text, ["absent"], 2250)
