from copy import deepcopy

import pytest

from sdd.chapter_illustrations import compile_illustration, insert_illustration
from sdd.chapter_routes import apply_route, compile_routes, route_fingerprint
from sdd.editorial_titles import fingerprint


def pair():
    item = dict(kind="tree", title="Device ownership", note="Role boundaries",
                rows=[[0, "Owner", ""], [1, "Device", "Opens"], [1, "Driver", "Queries"]])
    return dict(ko=item, en=deepcopy(item))


def test_chapter_tree_and_timeline():
    data = pair()
    for lang, view in compile_illustration(data).items():
        assert view["svg"].count('data-refs="v1"') == 1
        assert 'data-refs="v1&gt;v3"' in view["svg"]
        assert view["view"]["language"] == lang
    data["en"]["rows"][2][0] = 2
    with pytest.raises(ValueError, match="parents"):
        compile_illustration(data)
    for part in data.values():
        part.update(kind="timeline", rows=[["First", "Read", "Candidate"],
                                           ["Next", "Apply", "Actual state"]])
    assert 'data-view="timeline"' in compile_illustration(data)["ko"]["svg"]
    data["en"]["rows"].pop()
    with pytest.raises(ValueError):
        compile_illustration(data)


def test_add_once_in_source_order():
    source = "# Chapter\n\n## Roles {#roles}\n\nText.\n\n## Status {#state}\n"
    views, english, links, titles = [], [], [], {}
    out = insert_illustration(source, "roles", "roles-map", pair(), views, english, links, titles)
    assert out.index("{#roles}") < out.index("~~~mermaid") < out.index("{#state}")
    assert links == ["roles-map"] and len(views) == len(english) == 1
    assert titles["roles-map"]["en"] == views[0]["title"]
    for name in ("roles-map", "other"):
        with pytest.raises(ValueError):
            insert_illustration(out, "roles", name, pair(), views, english, links, titles)


def test_verified_chapter_routes():
    label = dict(ko="장치", en="Device")
    target = dict(ko="사용권 획득", en="Device access")
    graph = dict(title=label, edges=["open"])
    edge = dict(source="app", target="device")
    model = dict(nodes={"device": dict(name=label), "app": dict(name=target)}, legend={},
                 diagrams={"map": graph}, edges={"open": edge})
    route = dict(guide="map", node="device", detail="access", identifiers=["OPEN"],
                 question=dict(ko="왜 OPEN 실패?", en="Why did OPEN fail?"),
                 decision=dict(ko="점유 확인", en="Check ownership"))
    titles = {"index": {"fig-map": label}, "one": {"menu": label, "access": target}}
    links = {"index": ["fig-map"], "one": ["access"]}
    reviewed = {"one": route_fingerprint(model, "one", route, target)}
    articles, strings = compile_routes(model, titles, links, {"one": route}, reviewed)
    assert strings["왜 {{1}} 실패?"] == "Why did {{1}} fail?"
    md = "# Page\n\nIntro\n\n## Topic {#topic}\n\n### Access {#access}\n\n~~~mermaid\nx\n~~~"
    out = apply_route(md, articles["one"])
    assert "index.md#fig-map" in out and "점유 확인\n\n~~~mermaid" in out
    with pytest.raises(ValueError):
        apply_route(out, articles["one"])
    for routes in ({}, {"one": dict(route, node="unrelated")},
                   {"one": dict(route, decision=label)}, {"one": dict(route, detail="missing")}):
        with pytest.raises(ValueError):
            compile_routes(model, titles, links, routes, reviewed)
    model["nodes"]["app"]["name"] = label
    with pytest.raises(ValueError, match="changed reading route"):
        compile_routes(model, titles, links, {"one": route}, reviewed)


def test_alternatives_share_one_stage_and_merge():
    data = pair()
    data["groups"] = [1, 2, 1]
    for lang in ("ko", "en"):
        data[lang].update(kind="timeline", rows=[
            ["Start", "Candidate", "Read"],
            ["A", "Apply", "First user"],
            ["B", "Reuse", "Already in use"],
            ["Next", "Observe", "Compare"]])
    diagram = compile_illustration(data)["ko"]
    assert len(diagram["view"]["rows"]) == 3
    assert "v2 --> v3" not in diagram["graph"]
    assert all(f"v{i} --> v4" in diagram["graph"] for i in (2, 3))
    data["groups"] = [1, 2]
    with pytest.raises(ValueError, match="alternatives"):
        compile_illustration(data)


def test_review_scope_and_blocking_findings():
    from sdd.chapter_routes import verify_section_reviews
    data = {"one": {"owner": "Who holds the device?"}}
    addition = {("one", "owner"): pair()}
    record = dict(status="add", reason="Show who retains the handle",
                  input=fingerprint(data["one"]["owner"]), reviewed=fingerprint(pair()))
    decisions = {"one": {"owner": record}}
    issues = [dict(page="one", id="owner", severity="Major", reason="Missing ownership")]
    verify_section_reviews(data, decisions, issues, addition)
    with pytest.raises(ValueError):
        verify_section_reviews(data, decisions, issues, {})
    for key, change in (("reason", ""), ("status", "omit"), ("reviewed", "stale"), ("input", "")):
        bad = deepcopy(decisions)
        bad["one"]["owner"][key] = change
        with pytest.raises(ValueError):
            verify_section_reviews(data, bad, issues, addition)
    issues[0]["severity"] = "Query"
    record["status"] = "omit"
    verify_section_reviews(data, decisions, issues, {})
