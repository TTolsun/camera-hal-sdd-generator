import pytest

from sdd.auto_views import project_events
from sdd.figure_checks import check_html, check_markdown
from sdd.process_views import render_view


def panel(*pairs):
    ids = sorted({k for edge in pairs for k in edge})
    events = [dict(id=k, actor="A" if k=="a" else "B", action=k, detail="step") for k in ids]
    return dict(title="Panel", caption="Scope", events=events,
                edges=[dict(start=a, end=b, label="ready") for a,b in pairs])


@pytest.mark.parametrize("links,layered", [
    (["ab", "ac", "bd", "cd"], True), (["ac", "bc"], True),
    (["ab", "bc", "ba"], False), (["ab", "ac", "bc"], False),
    (["ra", "rb", "rc", "ax", "ay", "bz"], False),
    (["ra", "rb", "rc", "bx", "cy", "cz"], False),
])
def test_routes_are_not_serialized(links, layered):
    graph, view = project_events(panel(*links))
    assert view["kind"] == "branch"
    svg = render_view(graph, view)
    assert ('data-layout="layered"' in svg) == layered
    assert "Scope" in svg
    assert sum(len(r["routes"]) for r in view["rows"]) == len(links)


@pytest.mark.parametrize("lang", ["ko","en"])
def test_evidence_selects_panel_not_parent_or_language(lang):
    f = panel("ab")
    graph, view = project_events(f, language=lang)
    assert 'data-uml="activity"' in render_view(graph, view)
    a, b = f["events"]
    a.update(message="call",peer="B")
    b.update(message="reply",peer="A")
    graph, view = project_events(f, language=lang)
    assert 'data-uml="sequence"' in render_view(graph, view)
    a["message"] = "signal"
    with pytest.raises(ValueError, match="Unmatched"):
        project_events(f)
    f = panel("ab")
    f["traces"] = {"status": {"kind": "state"}}
    for e in f["events"]:
        e["phase"] = "state "+e["id"]
    graph, view = project_events(f, language=lang)
    svg = render_view(graph, view)
    assert 'data-uml="state-machine"' in svg
    assert ("Initial" if lang=="en" else "실행 전") in svg
    f["initial"] = "Running"
    assert ">Running<" in render_view(*project_events(f, language=lang))
    with pytest.raises(ValueError):
        project_events(f, node_limit=1)
    f["events"].pop()
    with pytest.raises(ValueError):
        project_events(f)


@pytest.mark.parametrize("sample", [
    "> Thread::start() --------------> run()", "> manager -&gt; worker",
    "> factory 등록 != match 성공 != 카메라 등록", "A -> B -> C",
    r"> start() --------\> run()", "~~~text\n+-----+\n~~~",
    "┌─────┐", "sequenceDiagram", "flowchart TB",
    "> 관리자 → 핸들러 → 카메라", "A ──▶ B", "~~~text\nA -> B\nB -> C\n~~~",
    "A\n|\nv\nB", "~~~text\nA\n│\n▼\nB\n~~~",
    "~~~text\nA → B\nB → C\n~~~", "관리자\n↓\n핸들러\n▼\n카메라",
    "관리자 -> pipeline/uvcvideo -> 카메라", "~~~text\nA -> B\nready\nB -> C\n~~~",
    "관리자 ==> 핸들러", "Worker <== Client",
    "관리자 ─▶ 핸들러", "A ━► B", "A ─> B",
])
def test_text_diagrams_block_publication(sample):
    with pytest.raises(ValueError, match="chapter.md"):
        check_markdown(sample, "chapter.md")


def test_print_html_and_markdown_distinguish_rendered_graphs_and_source():
    check_html('<pre><svg data-view="branch"></svg><code hidden>flowchart TB</code></pre>', "ok")
    with pytest.raises(ValueError):
        check_html("<pre><code hidden>flowchart TB</code></pre>", "missing")
    with pytest.raises(ValueError, match="full.html"):
        check_html("<blockquote><p>start ---&gt; <b>run</b></p></blockquote>", "full.html")
    check_markdown("~~~mermaid\nflowchart TB\nA --> B\n~~~\nobj->next(); x <= y", "ok")
    check_html("<script>a --> b</script><svg><title>a --> b</title></svg><p>cam -l</p>", "ok")
    check_markdown("<!-- 생성 정보 -->\n~~~cpp\n// --> 설명\n~~~", "ok")
    check_html('<pre><code class="language-cpp">// --&gt; 설명</code></pre>', "ok")


def test_merge_labels_use_source_column_even_with_terminal_siblings():
    from xml.etree import ElementTree
    f = panel("ra", "rb", "rc", "ad")
    f["edges"][-1]["label"] = "Long guard condition " * 3
    svg = ElementTree.fromstring(render_view(*project_events(f)))
    for box in svg.findall(".//{*}rect"):
        x = float(box.get("x", 0))
        assert 0 <= x <= 792 - float(box.get("width"))

def test_navigation_and_independent_values_are_not_diagrams():
    check_html('<a>← Previous</a><a>Next →</a>', "nav")
    check_markdown("[a](#x) → [b](#y) → [c](#z)", "tour")
    check_markdown("> held · false → true pending · none → buffer", "changes")
    check_markdown("<ul><li>A → B</li><li>C → D</li></ul>", "items")
    check_markdown("| false → true | none → buffer |", "table")
    check_html("<p>held는 false → true로 바뀝니다.\nbuffer는 none → allocated로 바뀝니다.</p>", "normal")
    for code in ("/dev/v4l/by-id/usb-cam -> ../../video0", "auto f() -> int;"):
        check_markdown("~~~text\n"+code+"\n~~~", "example")
        check_html("<pre><code>"+code+"</code></pre>", "example")
