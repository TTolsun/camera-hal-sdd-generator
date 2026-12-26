from copy import deepcopy

import pytest

from sdd.chapter_pair import chapter_pair


def example():
    figure = dict(kind="timeline", title="Recovery", note="Two outcomes",
                  groups=[1, 2, 1], joins=[2],
                  rows=[["Before", "Attempt", "Send"], ["OK", "Accept", "Read"],
                        ["Error", "Reject", "Skip"], ["After", "Finish", "Log status"]])
    section = dict(id="result", heading="Outcomes", body=["Result"],
                   table=[["Case", "Status"], ["Accepted", "OK"]], figure=figure)
    draft = dict(title="Queue", menu="Device", intro="Setup", sections=[section])
    return draft, deepcopy(draft)


def test_pair_tracks_shared_continuation():
    ko, en = example()
    result = chapter_pair(ko, en, "job")
    assert result["links"] == ["fig-job-result"]
    assert "v2 --> v4" in result["article"] and "v3 --> v4" in result["article"]
    assert len(result["views"]) == len(result["localized"]) == 1
    for draft in (ko, en):
        fig = draft["sections"][0]["figure"]
        fig["groups"] = [1, 2]
        fig["rows"].pop()
        del fig["joins"]
    assert "v4" not in chapter_pair(ko, en, "job")["article"]


@pytest.mark.parametrize("field", ["id", "table", "body", "figure", "joins", "groups", "heading"])
def test_pair_rejects_drift(field):
    ko, en = example()
    s = en["sections"][0]
    if field in ("joins", "groups"):
        s["figure"].pop(field)
    elif field == "table":
        s["table"][1].pop()
    else:
        s[field] = dict(id="other", body=[], figure=None, heading="결과").get(field)
    with pytest.raises(ValueError):
        chapter_pair(ko, en, "job")
