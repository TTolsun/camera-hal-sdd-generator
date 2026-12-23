import json
from xml.etree import ElementTree

import pytest

from sdd import uml_atlas
from sdd.atlas_drawing import render
from sdd.auto_views import _check_svg
from sdd.state_io import text_digest
from sdd.behavior_draft import ordered


def evidence():
    cfg = dict(components=[
        dict(header="a.h",source="a.cpp",name="Sender",role="보내기",member="port",operation="send"),
        dict(header="b.h",name="Port",role="전달")],
        hierarchy=dict(header="b.h",base="Port",operation="send"),
        runtime=dict(record="record.txt",inputs=["a.cpp"],signal="대기 수",scope="단일 관측"))
    src = {"a.h":"class Sender { Port * port; };","a.cpp":"void Sender::run() { port->send(); }",
           "b.h":"class Port { public: virtual void send() = 0; }; class Child : public Port { void send() override; };"}
    src["record.txt"] = json.dumps(dict(environment="Linux arm64",artifact="driver",
        inputs={"a.cpp":text_digest(src["a.cpp"])},samples=[[0,0],[33,1],[65,1],[98,2]]))
    return cfg,src


def test_intro_matches_evidence(tmp_path, monkeypatch):
    from types import SimpleNamespace
    cfg, src = evidence()
    monkeypatch.setattr(uml_atlas, "corpus", lambda *args: src)
    args = SimpleNamespace(repo=tmp_path, out=tmp_path)
    for key, label in [("components", "Sender"), ("hierarchy", "공통 계약"), ("runtime", "보장하지 않습니다")]:
        body, _, _ = uml_atlas.project(args, {key: cfg[key]}, "commit", 8)
        intro = body.split("\n\n")[1]
        assert label in intro
        assert ("시험" in intro) == (key == "runtime")


def test_auto_selection_and_unchanged_structural_views():
    cfg,src = evidence()
    views = uml_atlas.build(cfg,src,8)
    assert [v["kind"] for v in views] == ["component","class","deployment","timing"]
    for view in views:
        svg = render(view)
        root = ElementTree.fromstring(svg)
        assert root.get("data-view")==view["kind"]
        assert root.find(".//*[@data-uml]").get("data-uml")==view["kind"]
    assert "stroke-dasharray" in render(views[0])
    assert "«artifact»" in render(views[2])
    trace = json.loads(src["record.txt"])
    trace["samples"][-1][1] = 1
    src["record.txt"] = json.dumps(trace)
    updated = uml_atlas.build(cfg,src,8)
    assert list(map(render,views[:3]))==list(map(render,updated[:3]))
    assert render(views[-1])!=render(updated[-1])


@pytest.mark.parametrize("damage",["comment","member","override","order","digest","limit","injection"])
def test_invalid_evidence_stops_the_build(damage):
    cfg,src = evidence()
    trace = json.loads(src["record.txt"])
    if damage=="comment":
        src["a.cpp"]="// "+src["a.cpp"]
    elif damage=="member":
        src["a.h"]=src["a.h"].replace("Port","Other")
    elif damage=="override":
        src["b.h"]=src["b.h"].replace("override","")
    elif damage=="order":
        trace["samples"][2][0]=33
    elif damage=="digest":
        trace["inputs"]["a.cpp"]="changed"
    elif damage=="injection":
        trace["artifact"]="<script>"
    src["record.txt"]=json.dumps(trace)
    with pytest.raises(ValueError):
        uml_atlas.build(cfg,src,2 if damage=="limit" else 8)


def test_parallel_work_keeps_order_and_errors():
    from threading import Barrier
    barrier = Barrier(2,timeout=5)
    def worker(n):
        barrier.wait()
        return n
    assert ordered([3,1],worker,2)==[3,1]
    with pytest.raises(ZeroDivisionError):
        ordered([1,0],lambda n:1/n,2)


def test_abstract_notation_is_in_review_and_cannot_be_dropped():
    view = uml_atlas.build(*evidence(),8)[1]
    root = ElementTree.fromstring(render(view))
    assert uml_atlas.class_notation(view, root)["abstract_operation"] == "send() : void"
    labels = [e for e in root.iter() if e.tag.endswith("}text")]
    labels[2].attrib.pop("font-style")
    with pytest.raises(ValueError, match="abstract"):
        uml_atlas.class_notation(view, root)


def test_atlas_glossary_checks_visible_text_only():
    from sdd.glossary import Glossary, undefined
    views = uml_atlas.build(*evidence(),8)
    markup = "".join(render(v) for v in views)
    assert undefined(Glossary([],set(),True), {"page":markup}) == {"UML":["page"]}
    assert undefined(Glossary([],{"UML"},True), {"page":markup.replace("Sender","SDK")}) == {"SDK":["page"]}


def test_atlas_browser(tmp_path):
    pw = pytest.importorskip("playwright.sync_api")
    from sdd.site_markdown import _render
    from sdd.state_io import replace_text
    views = uml_atlas.build(*evidence(),8)
    with pw.sync_playwright() as p:
        try:
            browser=p.chromium.launch()
        except pw.Error as exc:
            if "Executable doesn't exist" not in str(exc):
                raise
            pytest.skip("Requires Chromium")
        page=browser.new_page()
        for i,view in enumerate(views,1):
            svg=render(view)
            _check_svg(page,svg)
            replace_text(tmp_path/f"{i}.svg",svg)
        doc=uml_atlas.embed("\n\n".join(f"<!-- uml-{i} -->" for i in range(1,5)),tmp_path,views)
        html,_,_=_render(doc,"architecture.md",set(),None,"","")
        page.set_content(html)
        assert page.locator("pre.mermaid > svg > g[data-uml]").count()==4
        browser.close()
