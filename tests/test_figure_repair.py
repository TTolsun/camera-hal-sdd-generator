import pytest

from sdd.auto_views import _prepare, _restore_figure_calls, diagrams
from sdd.figure_repair import apply_edits, prepare
from sdd.state_io import read_json, text_digest

GRAPH = '''flowchart TB
  v1["요청"]
  v2["대기"]
  v1 -->|"접수"| v2'''
SECTION = f"## 처리\n\n대기합니다.\n\n```mermaid\n{GRAPH}\n```\n"
ARTICLE = "# 원문\n" + SECTION + SECTION
PATCH = dict(labels=[dict(key="v2", text="완료 대기")],
             additions=[dict(start="v2", end="v1", condition="retry()")],
             prose=[dict(before="대기합니다.", after="실패하면 다시 시도합니다.")])


def test_repair_is_scoped_and_rechecked(tmp_path):
    seen = []
    def ask(role, folder, name, system, data, schema):
        seen.append((role, name))
        if role == "writer":
            assert data["problems"] == ["missing return"]
            return PATCH
        changed = "previous" in data
        if changed:
            assert list(data["graphs"]) == ["figure_2"]
            assert data["previous"]["article"] == ARTICLE
            assert data["graphs"]["figure_2"]["edges"]["v2>v1"] == "retry()"
        return {k: dict(scope="caller", flow="retry", exceptions="failure", terminals={},
                        evidence=[dict(path="call.cpp", quote="retry()")],
                        blockers=["missing return"] if k=="figure_2" and not changed else [])
                for k in data["graphs"]}
    article, req = prepare(ARTICLE, {"call.cpp":"retry();"}, 2, tmp_path, 2, ask, diagrams)
    assert seen == [("technical","source"),("writer","figure_2"),("technical","source")]
    assert article.startswith("# 원문\n"+SECTION)
    assert len(req) == 2
    status = read_json(tmp_path/"source-status.json")
    assert status["checked"] == {"figure_1":0,"figure_2":1}
    assert not status["blocked"] and status["article"] == text_digest(article)
    assert (tmp_path/"repairs/1/article.md").read_text("utf8") == article


def test_repair_cannot_escape_section_or_replace_existing_edges():
    for edit in [dict(before="# 원문", after="무관"), dict(before="대기합니다.", after="<b>test"),
                 dict(before="대기합니다.", after="a\n## 다른 절")]:
        with pytest.raises(ValueError, match="local fragment"):
            apply_edits(ARTICLE, "figure_2", dict(PATCH, prose=[edit]))
    with pytest.raises(ValueError, match="Duplicate"):
        apply_edits(ARTICLE, "figure_2", dict(PATCH, additions=[dict(start="v1",end="v2",condition="x")]))
    with pytest.raises(ValueError, match="Unchanged"):
        apply_edits(ARTICLE, "figure_1", dict(labels=[], additions=[], prose=[]))


def test_unresolved_source_stops_before_svg(tmp_path):
    def ask(role, folder, name, system, data, schema):
        if role == "writer":
            return PATCH
        return {"figure_1":dict(blockers=["still wrong"], evidence=[])}
    with pytest.raises(ValueError, match="blocked before SVG"):
        prepare(SECTION, {}, 2, tmp_path, 1, ask, diagrams)
    assert read_json(tmp_path/"source-status.json")["blocked"]
    assert not list(tmp_path.rglob("*.svg"))


def test_strict_recheck_preserves_accepted_graph(tmp_path):
    def call(role, folder, name):
        def ask(system, data, schema):
            if role == "writer":
                return PATCH
            return {key: dict(scope="scope", flow="flow", exceptions="exception",
                              terminals={n:"exception" for n in graph["terminals"]},
                              evidence=[dict(path="call.cpp", quote="retry()")],
                              blockers=["resume"] if key=="figure_2" and graph["terminals"] else [])
                    for key, graph in data["graphs"].items()}
        return ask
    article, requirements = _prepare(ARTICLE, {"call.cpp":"retry();"}, 2, tmp_path, 1, call)
    assert "retry#40;#41;" in article
    assert requirements["figure_1"]["terminals"] == {"v2":"exception"}
    assert requirements["figure_2"]["terminals"] == {}


def test_member_access_is_plain_text_not_markup():
    edit = dict(PATCH, prose=[dict(before="대기합니다.", after="receiver->thread()를 확인합니다.")])
    assert "receiver->thread()" in apply_edits(SECTION, "figure_1", edit)
    edit["prose"][0]["after"] = "<script>alert(1)</script>"
    with pytest.raises(ValueError, match="local fragment"):
        apply_edits(SECTION, "figure_1", edit)


def test_only_added_routes_can_be_withdrawn():
    draft = apply_edits(SECTION, "figure_1", PATCH)
    patch = dict(labels=[], additions=[], prose=[], withdraw=["v2>v1"])
    corrected = apply_edits(draft, "figure_1", patch, GRAPH)
    assert "retry" not in corrected and "접수" in corrected
    with pytest.raises(ValueError, match="Cannot withdraw"):
        apply_edits(draft, "figure_1", dict(patch, withdraw=["v1>v2"]), GRAPH)


@pytest.mark.parametrize("isolated", [False, True])
def test_continue_restores_calls_but_not_verdicts(tmp_path, monkeypatch, isolated):
    from sdd.state_io import save
    prior, new = tmp_path/"prior", tmp_path/"new"
    save(prior/"input.json", {"article_sha": text_digest(SECTION)})
    (prior/"article.md").write_text(SECTION, "utf8")
    prefix = "1/figure_1" if isolated else "1"
    if isolated:
        save(prior/"review-criteria.json", {"figure_1":{"checks":["join"]}})
    for name in ["plan", "1/figure_1/layout", f"{prefix}/technical", f"{prefix}/reader", f"{prefix}/final"]:
        save(prior/name/"time.json", {"returned":True})
    save(prior/"1/decisions.json", {"figure_1":{"reviewed":1}})
    save(prior/"1/final.json", {"untrusted": True})
    monkeypatch.setattr("sdd.auto_views._receipt", lambda folder: (folder, None))
    manifest = read_json(prior/"input.json")
    with pytest.raises(ValueError, match="another article"):
        _restore_figure_calls(prior, new, SECTION+"!", manifest)
    assert _restore_figure_calls(prior, new, SECTION, manifest) == 1
    assert (new/"1/figure_1/layout/time.json").exists()
    assert (new/prefix/"technical/time.json").exists()
    assert not (new/"1/final.json").exists()
    assert not (new/"1/decisions.json").exists()


def test_downstream_review_checks_source_before_editing(tmp_path):
    issues = {"chapter": "join", "figures": {"figure_2": "concurrent update"}}
    calls = []

    def ask(role, folder, name, system, data, schema):
        calls.append(name)
        if role == "writer":
            assert name == "figure_2" and data["problems"] == ["missing condition"]
            assert "조인 완료" in system
            return PATCH
        assert data["downstream"] == issues
        return {key: dict(scope="caller", flow="join", exceptions="none", terminals={},
                          blockers=["missing condition"] if key == "figure_2" and "previous" not in data else [],
                          evidence=[]) for key in data["graphs"]}

    article, requirements = prepare(ARTICLE, {}, 2, tmp_path, 1, ask, diagrams, downstream=issues)
    assert calls == ["source", "figure_2", "source"]
    assert article.startswith("# 원문\n"+SECTION)
    assert "대기 진입" in requirements["figure_2"]["boundaries"]


def test_downstream_rejects_mismatched_manifest(tmp_path):
    from sdd.auto_views import _downstream
    from sdd.state_io import save
    save(tmp_path/"input.json", {"source_commit": "old"})
    with pytest.raises(ValueError, match="corrected article"):
        _downstream(tmp_path, None, ARTICLE, {"source_commit": "new"}, {}, {}, 2, None)


def test_timeline_no_duplicate_step_numbers(tmp_path):
    from sdd.auto_views import _candidate

    def ask(system, payload, schema):
        return dict(title="wait", summary="join", note="concurrent", rows=[
            dict(phase="대기", items=[dict(refs=["v1"], label="13. wait() 진입", detail="", tone="")]),
            dict(phase="완료", items=[dict(refs=["v2", "v1>v2"], label="1.5 ms", detail="", tone="")])])

    plan = dict(kind="timeline", requirements={"boundaries": "join"})
    candidate = _candidate("figure_1", GRAPH, SECTION, {}, plan, None, "", tmp_path, ask)
    assert [r["items"][0]["label"] for r in candidate["rows"]] == ["wait() 진입", "1.5 ms"]


@pytest.mark.parametrize("resolved", [True, False])
def test_missing_quote_only_rechecks_evidence(tmp_path, resolved):
    def ask(role, folder, name, system, data, schema):
        assert role == "technical" and data["article"] == SECTION
        retry = "previous" in data
        quote = "a();\n\nb();" if retry and resolved else "a();\nb();"
        return {"figure_1": dict(scope="s", flow="f", exceptions="e", terminals={},
                                 evidence=[dict(path="a.cpp", quote=quote)], blockers=[])}

    args = (SECTION, {"a.cpp": "a();\n\nb();"}, 2, tmp_path, 1, ask, diagrams)
    if resolved:
        assert prepare(*args)[0] == SECTION
    else:
        with pytest.raises(ValueError, match="blocked before SVG"):
            prepare(*args)
    assert (tmp_path/"repairs/1/changes.diff").read_text("utf8") == ""


def test_frozen_checks_survive_source_resume(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from sdd import auto_views as auto
    from sdd.state_io import save
    prior, new = tmp_path/"prior", tmp_path/"new"
    prior.mkdir()
    (prior/"source").mkdir()
    manifest = {"article_sha": text_digest(SECTION)}
    save(prior/"original-input.json", manifest)
    feedback = {"review_policy": 1}
    save(prior/"repair-settings.json", dict(downstream=feedback))
    original = []
    response = {"figure_1": dict(scope="caller", flow="join", exceptions="none",
                                 terminals={"v2":"done"}, checks=["join"], blockers=[],
                                 evidence=[dict(path="a", quote="b")])}

    def ask(role, folder, name, system, data, schema):
        original.append((system, data, schema))
        return response

    _, expected = prepare(SECTION, {"a":"b"}, 2, prior, 0, ask, diagrams, downstream=feedback)
    assert read_json(prior/"review-criteria.json") == expected
    assert "checks" in original[0][2]["properties"]["figure_1"]["required"]
    monkeypatch.setattr(auto, "_receipt", lambda folder: (folder, SimpleNamespace()))
    monkeypatch.setattr(auto, "revision_prompt", lambda name, system, payload: system)
    monkeypatch.setattr(auto, "fit_example", lambda system, *args: system)

    def verify(record, folder, agent, system, data, schema):
        assert original == [(system, data, schema)]
        return response
    monkeypatch.setattr(auto, "verified_call", verify)
    auto._seed_rejection(prior, new, manifest, SECTION, {"a":"b"}, 2, None, figures=True)


def test_partial_round_restores_successful_siblings_only(tmp_path, monkeypatch):
    from sdd.state_io import save
    prior, new = tmp_path/"prior", tmp_path/"new"
    manifest = {"article_sha": text_digest(SECTION)}
    save(prior/"input.json", manifest)
    (prior/"article.md").write_text(SECTION, "utf8")
    save(prior/"review-criteria.json", {"figure_1": {"checks":["join"]}})
    for name in ("plan", "1/figure_1/layout", "1/figure_1/technical", "1/figure_1/reader"):
        save(prior/name/"time.json", {"returned": not name.endswith("reader")})
    save(prior/"2/figure_1/layout/time.json", {"returned": True})
    save(prior/"1/technical.json", {"untrusted": True})
    monkeypatch.setattr("sdd.auto_views._receipt", lambda folder: (folder, None))
    assert _restore_figure_calls(prior, new, SECTION, manifest) == 0
    assert (new/"1/figure_1/technical/time.json").exists()
    assert (new/"1/figure_1/layout/time.json").exists()
    assert not (new/"1/figure_1/reader").exists()
    assert (new/"2/figure_1/layout/time.json").exists()
    assert not (new/"1/technical.json").exists()
