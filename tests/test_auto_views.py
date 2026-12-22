"""Tests for graph-bound automatic view production, separate from CLI trials."""
import json
import threading
from types import SimpleNamespace

import pytest

from sdd import auto_views as auto
from sdd.auto_views import page_views
from sdd.state_io import save, text_digest

GRAPH = """flowchart TB
  v1["요청"]
  v2["완료"]
  v1 -->|"대기"| v2"""
ARTICLE = f"# 소유권\n\n## 요청\n\n```mermaid\n{GRAPH}\n```"
SOURCES = {"sender.cpp": "send();"}
COMMIT = "a"*40


def candidate(kind):
    item = dict(refs=["v1", "v1>v2", "v2"], label="완료 대기", detail="보내고 기다립니다.", tone="accent")
    base = dict(title="누가 기다리나요?", note="보낸 쪽이 기다립니다.", summary="")
    if kind == "sequence":
        return dict(base, lanes=["호출자", "작업자"], rows=[{**item, "from": "left", "local": False}])
    return dict(base, rows=[dict(phase="요청", items=[item])])


def factory(log, on_review=None):
    def call(role, folder, name):
        def ask(system, data, schema):
            log.append((role, name, data))
            if name == "source":
                return {k: dict(scope="호출자", flow="대기", exceptions="실패", blockers=[],
                                terminals={node:"완료" for node in graph["terminals"]},
                                evidence=[dict(path="sender.cpp", quote="send();")])
                        for k,graph in data["graphs"].items()}
            if name == "plan":
                return {k:dict(kind="sequence", question="누가?", reason="시간 순서") for k in data["order"]}
            if name == "layout":
                return candidate(data["plan"]["kind"])
            assert ("article" in data) == (role != "reader")
            assert ("sources" in data) == (role == "technical")
            result = {k:dict(defects=[], reason="검사함", replace_kind="") for k in data["views"]}
            if on_review:
                on_review(role, folder, result)
            return result
        return ask
    return call


def test_rerender_and_review_only_changed_figures(tmp_path):
    log = []
    def review(role, folder, result):
        if role == "final" and folder.name == "1":
            result["figure_2"].update(defects=["수명 표현 필요"], replace_kind="timeline")
    article = ARTICLE+"\n\n"+ARTICLE
    views = auto.generate(article, SOURCES, 2, tmp_path, 2, factory(log, review), lambda svg: None)
    assert [v["kind"] for v in views] == ["sequence", "timeline"]
    assert [d["figure"] for _,n,d in log if n == "layout"] == ["figure_1", "figure_2", "figure_2"]
    assert [n for r,n,_ in log if r != "writer"] == ["source"] + ["reader", "technical", "final"]*2
    assert [list(d["views"]) for _,n,d in log if n == "technical"] == [
        ["figure_1","figure_2"], ["figure_2"]]
    ledger = json.loads((tmp_path/"2/decisions.json").read_bytes())
    assert [v["reviewed"] for v in ledger.values()] == [1,2]
    assert "수명 표현 필요" in [d["feedback"] for _,n,d in log if n == "layout"]


def test_reviews_share_one_plan_and_repair_together(tmp_path):
    log = []
    def review(role, folder, result):
        if folder.name == "1":
            result["figure_1"].update(defects=[role], replace_kind="timeline")
    auto.generate(ARTICLE, SOURCES, 2, tmp_path, 2, factory(log, review), lambda svg: None)
    layouts = [d for _,n,d in log if n == "layout"]
    assert len(layouts) == 2
    assert layouts[1]["feedback"].splitlines() == ["reader", "technical", "final"]
    assert layouts[1]["plan"]["kind"] == "timeline"


def test_parallel_cli_keeps_order_and_checks_svg_on_owner_thread(tmp_path):
    owner = threading.get_ident()
    gate = threading.Barrier(2, timeout=5)
    base = factory([])
    def call(role, folder, name):
        run = base(role, folder, name)
        def ask(system, data, schema):
            if name in ("layout", "reader", "technical"):
                gate.wait()
            result = run(system, data, schema)
            if name == "layout":
                result["title"] = data["figure"]
            return result
        return ask
    checks = []
    views = auto.generate(ARTICLE+"\n\n"+ARTICLE, SOURCES, 2, tmp_path, 1, call,
                          lambda svg: checks.append(threading.get_ident()), jobs=2)
    assert checks == [owner, owner]
    assert [v["title"] for v in views] == ["figure_1", "figure_2"]


def test_geometry_failure_blocks_publication(tmp_path):
    log = []
    def check(svg):
        raise ValueError("Overlap")
    with pytest.raises(ValueError, match="Overlap"):
        auto.generate(ARTICLE, SOURCES, 2, tmp_path, 2, factory(log), check)
    assert [name for _,name,_ in log] == ["source", "plan", "layout", "layout"]
    assert log[-1][2]["feedback"] == "Overlap"
    assert not (tmp_path/"views.json").exists()


def test_source_and_limits_checked_before_dispatch(tmp_path):
    log = []
    with pytest.raises(ValueError, match="node limit"):
        auto.generate(ARTICLE, SOURCES, 1, tmp_path, 2, factory(log), None)
    assert log == []
    with pytest.raises(ValueError, match="supported"):
        auto.diagrams("no graph", 12)
    with pytest.raises(ValueError, match="repeated"):
        auto._normalise({"refs": ["v1","v1"]}, {"v1":"노드"})


@pytest.mark.parametrize("reason", ["missing path", "wrong quote"])
def test_source_gate_blocks_all_planning_and_svg(tmp_path, reason):
    log = []
    def call(role, folder, name):
        ask = factory(log)(role, folder, name)
        def reject(*args):
            result = ask(*args)
            if reason == "missing path":
                result["figure_1"]["blockers"] = ["missing path"]
            else:
                result["figure_1"]["evidence"][0]["quote"] = "never_called()"
            return result
        return reject
    with pytest.raises(ValueError, match="before SVG"):
        auto.generate(ARTICLE, SOURCES, 2, tmp_path, 2, call, pytest.fail)
    assert [n for _,n,_ in log] == ["source"]
    assert log[0][2]["graphs"]["figure_1"]["terminals"] == ["v2"]
    assert not list(tmp_path.rglob("*.svg"))
    assert json.loads((tmp_path/"source-review.json").read_bytes())["blocked"]


def test_repeated_rejection_cannot_be_rejudged(tmp_path):
    log = []
    def review(role, folder, result):
        if role == "technical" and folder.name == "1":
            result["figure_1"]["defects"] = ["오류"]
    with pytest.raises(ValueError, match="prior verdict retained"):
        auto.generate(ARTICLE, SOURCES, 2, tmp_path, 3, factory(log, review), lambda svg: None)
    assert [n for _,n,_ in log].count("technical") == 1
    assert json.loads((tmp_path/"2/decisions.json").read_bytes())["figure_1"]["reviewed"] == 1
    assert not (tmp_path/"views.json").exists()


def _study_copies(path, record):
    save(path/"response.json", json.loads(record.raw))
    (path/"001_study.response.md").write_text(record.raw + "\n", "utf8")
    return [record]


def test_mixed_round_receipts_must_match_unchanged_and_changed_views(tmp_path, monkeypatch):
    log, receipts = [], {}
    def reject(role, folder, result):
        if role == "final" and folder.name == "1":
            result["figure_2"].update(defects=["순서"], replace_kind="timeline")
    def call(role, folder, name):
        original = factory(log, reject)(role, folder, name)
        def ask(system, data, schema):
            response = original(system, data, schema)
            receipts[folder/name] = SimpleNamespace(request={"user":json.dumps(data)}, raw=json.dumps(response))
            return response
        return ask
    article = ARTICLE+"\n\n"+ARTICLE
    views = auto.generate(article, SOURCES, 2, tmp_path, 2, call, lambda svg: None)
    monkeypatch.setattr(auto, "iter_records", lambda path: _study_copies(path, receipts[path]))
    manifest = dict(evidence_sha={k:text_digest(v) for k,v in SOURCES.items()})
    auto._check_reviews(tmp_path, article, views, manifest, 2)
    ledger = json.loads((tmp_path/"2/decisions.json").read_bytes())
    ledger["figure_1"]["reviewed"] = 2
    save(tmp_path/"2/decisions.json", ledger)
    with pytest.raises(ValueError, match="review inputs"):
        auto._check_reviews(tmp_path, article, views, manifest, 2)


def test_consumer_rejects_modified_artifacts(tmp_path, monkeypatch):
    log = []
    views = auto.generate(ARTICLE, SOURCES, 2, tmp_path, 1, factory(log), lambda svg: None)
    save(tmp_path/"views.json", views)
    save(tmp_path/"input.json", dict(source_commit=COMMIT, article_sha=text_digest(ARTICLE),
        evidence_sha={k:text_digest(v) for k,v in SOURCES.items()}))
    svg = auto.render_view(GRAPH, views[0])
    (tmp_path/"1.svg").write_text(svg, "utf8")
    def records(path):
        data = next(d for _,name,d in log if name == path.name)
        if path.name == "source":
            verdict = json.loads((tmp_path/"source-review.json").read_bytes())["findings"]
            return _study_copies(path, SimpleNamespace(request={"user":json.dumps(data)}, raw=json.dumps(verdict)))
        verdict = {k:dict(defects=[], reason="검사함", replace_kind="") for k in data["views"]}
        return _study_copies(path, SimpleNamespace(request={"user":json.dumps(data)}, raw=json.dumps(verdict)))
    monkeypatch.setattr(auto, "iter_records", records)
    assert page_views(tmp_path, {"generated":"."}, ARTICLE, COMMIT, 2) == views
    for article, commit in [(ARTICLE+"!",COMMIT), (ARTICLE,"b"*40)]:
        with pytest.raises(ValueError, match="Stale"):
            auto.load_result(tmp_path, article, commit)
    (tmp_path/"1.svg").write_text("changed", "utf8")
    with pytest.raises(ValueError, match="changed after review"):
        auto.load_result(tmp_path, ARTICLE, COMMIT)
    views = json.loads((tmp_path/"views.json").read_bytes())
    views[0]["note"] = "changed"
    save(tmp_path/"views.json", views)
    with pytest.raises(ValueError, match="review inputs"):
        auto.load_result(tmp_path, ARTICLE, COMMIT)


def test_sequence_dot_is_not_a_text_container():
    pw = pytest.importorskip("playwright.sync_api")
    view = candidate("sequence")
    view = auto._normalise(view, auto._references(GRAPH))
    svg = auto.render_view(GRAPH, dict(view, kind="sequence", sha256=text_digest(GRAPH)))
    with pw.sync_playwright() as api:
        try:
            browser = api.chromium.launch()
        except pw.Error as exc:
            pytest.skip(str(exc))
        page = browser.new_page()
        auto._check_svg(page, svg)
        with pytest.raises(ValueError, match="Overflow"):
            auto._check_svg(page, svg.replace('x="396"', 'x="1"'))
        browser.close()


@pytest.mark.parametrize("kind", ["state", "branch"])
def test_graph_controls_each_visible_destination_and_condition(tmp_path, kind):
    graph = GRAPH + '\n  v3["다음"]\n  v1 -->|"바로 <br/>진행"| v3\n  v2 -->|"반복"| v2\n  v2 -->|"복귀"| v1'
    captions = {k: dict(label=k, detail="") for k in ("v3", "v2", "v1")}
    def ask(system, data, schema):
        assert data["sources"] == SOURCES
        assert data["references"]["v1>v3"] == "바로 진행"
        assert "rows" not in schema["properties"]
        return dict(captions=captions, title="분기", summary="", note="결과 확인")
    candidate_view = auto._candidate("figure_1", graph, ARTICLE, SOURCES, dict(kind=kind),
                                     None, "", tmp_path, ask)
    view, _, error = auto._draw(candidate_view, graph, kind, tmp_path, lambda svg: None)
    assert not error
    assert [[r["target"] for r in row["routes"]] for row in view["rows"]] == [["v2","v3"],["v2","v1"],[]]
    svg = auto.render_view(graph, view)
    assert "바로 진행" in svg and 'data-refs="v2&gt;v2"' in svg
    route = view["rows"][0]["routes"][0]
    for key in ("condition", "target"):
        old = route[key]
        route[key] = "v3"
        with pytest.raises(ValueError, match="route differs"):
            auto.render_view(graph, view)
        route[key] = old
    view["rows"][1]["routes"].pop()
    with pytest.raises(ValueError, match="route differs"):
        auto.render_view(graph, view)


def test_route_wraps_heading_and_resizes_for_identifier(tmp_path):
    title = "호출자의 작업은 언제 끝나고 수신자는 언제 다음 메시지를 처리할 수 있나요?"
    name = "createProcessingHandler()"
    payload = dict(title=title, summary="", note="조건 확인", captions={
        "v1": dict(label="생성", detail=name), "v2": dict(label="처리", detail="")})
    view, _, error = auto._draw(payload, GRAPH, "branch", tmp_path, lambda svg: None)
    assert view and not error
    svg = (tmp_path/"diagram.svg").read_text("utf8")
    assert name in svg and 'd="M24 96H768"' in svg


def test_timeline_join_requires_both_predecessors():
    rows = [dict(items=[dict(refs=k)]) for k in ("v1", "v3", "v2")]
    with pytest.raises(ValueError, match="v2>v3"):
        auto._check_timeline(rows, ["v1>v3", "v2>v3"])
    auto._check_timeline(rows, ["v1>v3", "v2>v3", "v3>v2"])


def test_scoped_review_keeps_checks_and_all_earlier_defects(tmp_path):
    log = []
    mock = factory(log)
    criteria = {f"figure_{i}": dict(scope="caller", checks=["join", "notify"]) for i in (1, 2)}

    def call(role, folder, name):
        ask = mock(role, folder, name)
        def answer(system, data, schema):
            result = ask(system, data, schema)
            if name == "layout":
                result["note"] = f"시도 {folder.parent.name}"
            if name in ("technical", "reader", "final"):
                assert list(data["views"]) == [folder.name]
            if name == "technical":
                key = folder.name
                assert data["plans"][key]["requirements"] == criteria[key]
                n = int(folder.parent.name)
                result[key]["coverage"] = dict(check_1="met", check_2="met")
                if key == "figure_2" and n < 3:
                    result[key]["coverage"][f"check_{n}"] = "missing"
                    result[key]["defects"] = [f"fix {n}"]
            return result
        return answer

    auto.generate(ARTICLE+"\n"+ARTICLE, SOURCES, 2, tmp_path, 3, call, lambda _: None,
                  requirements=criteria, jobs=2)
    layouts = [data for _, name, data in log if name == "layout"]
    assert layouts[-1]["feedback"].splitlines() == ["fix 1", "fix 2"]
    ledger = auto.read_json(tmp_path/"3/decisions.json")
    assert [r["reviewed"] for r in ledger.values()] == [1, 3]
    assert len([1 for _, name, _ in log if name == "technical"]) == 4


def test_technical_review_cannot_pass_unmet_condition():
    def ask(*args):
        return {"figure_1": dict(defects=[], reason="good", replace_kind="", coverage={"check_1":"missing"})}
    plans = {"figure_1": dict(requirements=dict(checks=["join"]))}
    with pytest.raises(ValueError, match="unmet check"):
        auto._review("technical", ask, {"figure_1": {}}, plans, ARTICLE, SOURCES)


def test_review_evidence_can_only_grow_by_new_files():
    previous = dict(source_commit=COMMIT, article_sha="abc", ranges={"old":[[0,1]]}, evidence_sha={"old":"1"})
    manifest = dict(previous, ranges={"old":[[0,1]], "new":[[1,2]]}, evidence_sha={"old":"1", "new":"2"})
    sources = {"old":"a", "new":"b"}
    assert auto._prior_sources(previous, manifest, sources) == {"old":"a"}
    for changes in (dict(source_commit="other"), dict(article_sha="new"),
                    dict(ranges={"old":[[0,2]], "new":[[1,2]]}), dict(evidence_sha={"old":"x","new":"2"})):
        with pytest.raises(ValueError, match="does not match"):
            auto._prior_sources(previous, dict(manifest, **changes), sources)


def test_identical_rejected_figure_is_not_rejudged_in_parallel(tmp_path):
    calls = []
    def call(role, folder, name):
        base = factory(calls)(role, folder, name)
        def ask(system, data, schema):
            value = base(system, data, schema)
            if role == "technical":
                value["figure_1"].update(coverage={"check_1":"incorrect"}, defects=["wrong"])
            return value
        return ask
    with pytest.raises(ValueError, match="Repeated rejected layout"):
        auto.generate(ARTICLE, SOURCES, 2, tmp_path, 2, call, lambda _: None, jobs=3,
                      requirements={"figure_1": dict(checks=["join"])})
    assert len([1 for _, name, _ in calls if name == "technical"]) == 1


@pytest.mark.parametrize("change, redraw", [("", False), ("\n새 조건", True)])
def test_verified_layout_requires_same_section_and_fresh_reviews(tmp_path, change, redraw):
    prior = tmp_path/"prior"
    new = tmp_path/"new"
    prior.mkdir()
    new.mkdir()
    views = auto.generate(ARTICLE, SOURCES, 2, prior, 1, factory([]), lambda _: None)
    key = "figure_1"
    retained = {key: dict(view=views[0], section=auto.section_digest(ARTICLE, key),
                          plan=auto.read_json(prior/"plan.json")[key])}
    log = []
    checked = []
    base = factory(log)

    def call(role, directory, name):
        run = base(role, directory, name)
        def ask(system, data, schema):
            result = run(system, data, schema)
            if name == "technical":
                assert data["plans"][key]["requirements"]["scope"] == "new scope"
                result[key]["coverage"] = {"check_1":"met"}
            return result
        return ask

    got = auto.generate(ARTICLE+change, SOURCES, 2, new, 1, call, checked.append,
                        requirements={key:dict(scope="new scope",checks=["received"])}, drafts=retained)
    assert got == views and len(checked) == 1
    assert (new/"1"/key/"reuse.json").exists() != redraw
    assert [n for _, n, _ in log] == ["plan"] + (["layout"] if redraw else []) + ["technical","reader","final"]


def test_duplicate_reference_requires_fresh_routed_layout(tmp_path):
    log = []
    normal = factory(log)

    def call(role, folder, name):
        if name != "layout":
            return normal(role, folder, name)

        def layout(system, data, schema):
            if data["plan"]["kind"] == "sequence":
                value = candidate("sequence")
                value["rows"][0]["refs"].append("v1")
                return value
            assert data["previous"] is None
            assert "repeated refs" in data["feedback"]
            return dict(captions={k: dict(label=k, detail="") for k in ("v1", "v2")},
                        title="분기", summary="", note="결과 확인")
        return layout

    views = auto.generate(ARTICLE, SOURCES, 2, tmp_path, 2, call, lambda svg: None, route_fallback=True)
    assert views[0]["routing"] == "source"
    assert (tmp_path/"1/figure_1/rejection.json").exists()
    assert len([n for _, n, _ in log if n in ("technical", "reader", "final")]) == 3
