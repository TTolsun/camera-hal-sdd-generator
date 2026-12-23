from copy import deepcopy
from xml.etree import ElementTree

import pytest

from sdd.auto_views import _check_svg
from test_compact_views import example, projection, render_view
from test_behavior_build import structured


@pytest.mark.parametrize("kind", ["state", "swimlane", "sequence", "timeline", "branch"])
def test_english_projection_reflows_without_changing_references(kind, tmp_path, monkeypatch):
    from sdd import behavior_localization as loc
    from sdd.state_io import save
    graph, view = projection(scenario(kind))
    save(tmp_path/"views/views.json", [view])
    pages = tmp_path/"review/pages"
    pages.mkdir(parents=True)
    (pages/"developer.md").write_text("fixture")
    monkeypatch.setattr(loc.auto_views, "diagrams", lambda *args: {"figure": graph})
    units = loc.labels(tmp_path, 16)
    lookup = {text: f"Label {i}" for i, text in enumerate(sorted(units))}
    (_, svg), = loc.figures(tmp_path, 16, lambda s: lookup.get(s.strip(), s))
    assert not loc.KOREAN.search(svg)
    def refs(source):
        return [e.get("data-refs") for e in ElementTree.fromstring(source).iter() if e.get("data-refs")]
    assert refs(svg) == refs(render_view(graph, view))
    from sdd.full_document import to_markdown
    md = to_markdown('<pre class="mermaid">'+svg+'</pre>')
    for ref in refs(svg):
        if ">" in ref:
            assert ref.replace(">", " → ") in md


def scenario(kind):
    spec = structured() if kind == "state" else example(kind)
    spec["uml"] = {e["id"]: dict(phase="단계 "+str(i), message="none", peer="")
                   for i,e in enumerate(spec["events"])}
    if kind == "sequence":
        for m,peer,sort in zip(spec["uml"].values(), ["수신자","발신자","수신자"],
                               ["call","reply","signal"], strict=True):
            m.update(message=sort,peer=peer)
    return spec


@pytest.mark.parametrize(("kind","notation"), [
    ("state","state-machine"),("swimlane","activity"),("sequence","sequence"),
    ("timeline","activity"),("branch","dependency")])
def test_uml_selection_and_coverage(kind,notation):
    graph, view = projection(scenario(kind))
    assert view["uml"]["type"] == notation
    svg = render_view(graph,view)
    assert svg.count("data-refs=") == 5
    if kind == "branch":
        assert "data-uml=" not in svg
        return
    assert f'data-uml="{notation}"' in svg
    if kind == "swimlane":
        assert svg.count('data-symbol="fork"') == 1
        assert svg.count('data-symbol="flow-final"') == 2
        assert "[ready]" in svg and "[done]" in svg
    if kind == "state":
        assert "단계 1" in svg and "item · A → B" in svg and "[ready] / 성공" in svg
    if kind == "sequence":
        assert svg.count("stroke-dasharray") == 3
    invalid = deepcopy(view)
    invalid["uml"]["type"] = "bogus"
    with pytest.raises(ValueError):
        render_view(graph,invalid)


def test_do_not_infer_messages_or_states_from_order():
    spec = scenario("state")
    spec["uml"]["emit"]["phase"] = ""
    assert projection(spec)[1]["uml"]["type"] == "activity"
    spec = scenario("sequence")
    spec["uml"]["emit"].update(message="none",peer="")
    assert projection(spec)[1]["uml"]["type"] == "activity"


def test_false_order_and_unmatched_reply_are_blocked():
    spec = scenario("sequence")
    spec["uml"]["emit"]["message"] = "reply"
    with pytest.raises(ValueError,match="reply"):
        projection(spec)
    graph, view = projection(scenario("swimlane"))
    view["rows"][0]["routes"].pop()
    with pytest.raises(ValueError):
        render_view(graph,view)


def test_join_is_only_rendered_for_a_real_barrier():
    spec = scenario("swimlane")
    spec["events"].append(dict(spec["events"][0],id="finish",instance="finish"))
    spec["uml"]["finish"] = dict(phase="완료",peer="",message="none")
    spec["visual"]["events"]["finish"] = dict(action="합류",result="완료")
    spec["terminals"] = {"finish":"종료"}
    spec["joins"] = {"finish":"all"}
    for parent in ("wait","resume"):
        spec["edges"].append([parent,"finish","완료"])
        spec["visual"]["edges"][parent+">finish"] = "완료"
    raw = render_view(*projection(spec))
    assert raw.count('data-symbol="fork"') == raw.count('data-symbol="join"') == 1
    assert raw.count('data-symbol="flow-final"') == 1
    spec["joins"].clear()
    with pytest.raises(ValueError,match="join"):
        projection(spec)


def test_symbol_comparison_detects_a_missing_fork():
    from sdd.behavior_build import _uml_shapes
    svg = render_view(*projection(scenario("swimlane")))
    root = ElementTree.fromstring(svg)
    shapes = _uml_shapes(root, "activity")
    fork = root.find(".//*[@data-symbol='fork']")
    fork.set("width","0")
    assert shapes != _uml_shapes(root, "activity")


def test_browser_geometry_for_all_uml_layouts(tmp_path):
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except pw.Error as exc:
            if "Executable doesn't exist" not in str(exc):
                raise
            pytest.skip("Install Playwright Chromium for the browser integration test")
        page = browser.new_page()
        for kind in ("state","sequence","swimlane","timeline"):
            svg = render_view(*projection(scenario(kind)))
            ElementTree.fromstring(svg)
            _check_svg(page,svg)
            page.locator("svg").screenshot(path=tmp_path/(kind+".png"))
        browser.close()


def test_each_trigger_reaches_its_own_post_state():
    graph, view = projection(scenario("state"))
    steps = view["uml"]["transitions"]
    assert steps[0]["before"] == "실행 전"
    assert [step["guard"] for step in steps] == ["", "ready", "done"]
    for i, (step, row) in enumerate(zip(steps, view["rows"], strict=True)):
        assert step["event"] == row["refs"] and step["after"] == "단계 "+str(i)
        assert step["trigger"].endswith(row["label"])
    steps[0]["after"] = steps[1]["after"]
    with pytest.raises(ValueError, match="post-state"):
        render_view(graph, view)


def test_dependency_cannot_be_relabelled_as_a_linear_activity():
    graph, view = projection(scenario("branch"))
    view["uml"]["type"] = "activity"
    with pytest.raises(ValueError, match="Inconsistent UML"):
        render_view(graph, view)
