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


def retries(bypass=True):
    pairs = ["ra", "rb", "ac", "bc", "ca", "cb", "ce"]
    if bypass:
        pairs.extend(["as", "sa", "se"])
    f = panel(*pairs)
    for e in f["edges"]:
        e["label"] = "to " + e["end"]
    return f


@pytest.mark.parametrize("bypass", [True, False])
@pytest.mark.parametrize("lang", ["ko", "en"])
def test_comparison_preserves_each_route_and_return(bypass, lang):
    from xml.etree import ElementTree as ET
    f = retries(bypass)
    f["edges"].reverse()
    graph, view = project_events(f, language=lang)
    assert view["presentation"] == "retry-comparison"
    svg = render_view(graph, view)
    assert 'data-layout="retry-comparison"' in svg
    nodes = {n.get("data-refs"): "".join(n.itertext()) for n in ET.fromstring(svg).iter()
             if n.get("data-refs")}
    assert len(nodes) == len(f["events"]) + len(f["edges"])
    ids = {e["id"]: "v"+str(i) for i,e in enumerate(f["events"],1)}
    for e in f["edges"]:
        s, t = e["start"], e["end"]
        text = nodes[ids[s]+">"+ids[t]]
        assert e["label"] in text
        if s in ("c","s") and t in ("a","b"):
            letter = "A" if (t == "a") == bypass else "B"
            assert letter+" / " in nodes[ids[t]]
            assert ("Back to "+letter if lang=="en" else letter+"로 돌아감") in text
    view["rows"][0]["routes"].pop()
    with pytest.raises(ValueError):
        render_view(graph, view)


@pytest.mark.parametrize("change", ["different exit", "unguarded", "cross", "long"])
def test_retry_comparison_does_not_capture_other_branches(change):
    f = retries()
    if change == "different exit":
        f["edges"].pop()
    elif change == "unguarded":
        f["edges"][0]["label"] = ""
    elif change == "cross":
        f["edges"][-2]["end"] = "b"
    else:
        f["edges"][0]["label"] = "X"*18
    graph, view = project_events(f)
    assert view.get("presentation") != "retry-comparison"
    if change == "unguarded":
        with pytest.raises(ValueError, match="non-empty"):
            render_view(graph, view)
        return
    assert 'data-view="branch"' in render_view(graph, view)


@pytest.mark.parametrize("links,layout", [
    (["ab", "ac", "ad", "ae"], "outcome-grid"),
    (["ab", "ad", "bc", "bd"], "check-chain"),
    (["ab", "bc", "bd", "ca"], "return-map"),
    (["ab", "ac", "bc"], "decision-cards"),
])
def test_complex_routes(links, layout):
    graph, view = project_events(panel(*links))
    assert "presentation" not in view
    svg = render_view(graph, view)
    assert f'data-layout="{layout}"' in svg
    ids = dict(zip(sorted(set("".join(links))), (r["refs"] for r in view["rows"])))
    for a, b in links:
        assert svg.count(f'data-refs="{ids[a]}&gt;{ids[b]}"') == 1


def test_earlier_destination_without_cycle_is_not_a_return():
    graph, view = project_events(panel("ac", "ad", "cb", "cd"))
    svg = render_view(graph, view)
    assert "return-map" not in svg and "돌아감" not in svg and "Back to" not in svg


@pytest.mark.parametrize("fence", ["~~~", "```"])
def test_article_omits_only_local_repeated_note(fence):
    from sdd.auto_views import article_views

    graph, view = project_events(panel("ab"))
    block = f"{fence}mermaid\n{graph}\n{fence}"
    for paragraph in ["Scope", "Scope\n\n`start()` returns 0."]:
        copy, = article_views(f"{paragraph}\n\n{block}", [view])
        svg = render_view(graph, copy)
        assert "Scope" not in svg and '<circle cx="33"' not in svg
    assert not article_views("Scope\r\n\r\n" + block.replace("\n", "\r\n"), [view])[0]["notes"]
    assert "Scope" in render_view(graph, view)
    for paragraph in ["Scope changes.", "Scope\n\n## Other", "Scope\n\nFirst\n\nSecond"]:
        assert article_views(f"{paragraph}\n\n{block}", [view]) == [view]
    multiple = dict(view, notes=["Scope", "Exception"], note="Scope · Exception")
    assert article_views("Scope\n\n" + block, [multiple]) == [multiple]
    assert article_views("Scope\n\n" + block.replace("ready", "unknown"), [view]) == [view]


def test_reading_hint_shared_per_article_without_hiding_conditions():
    from sdd.auto_views import article_views

    graph, view = project_events(panel("ab"))
    block = f"~~~mermaid\n{graph}\n~~~"
    hint = dict(view, reading_hint=True)
    first, second, condition = article_views("\n\n".join([block]*3), [hint, hint, view])
    assert first == hint and condition == view
    assert second["notes"] == [] and second["note"] == ""
    assert "Scope" in render_view(graph, hint)
    assert "Scope" not in render_view(graph, second)
    assert article_views(block, [hint]) == [hint]
