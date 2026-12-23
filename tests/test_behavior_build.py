from copy import deepcopy

import pytest

from sdd import behavior_model, compact_views
from sdd.auto_views import _contexts, _local_sources
from sdd.figure_repair import review_text
from test_compact_views import example, projection, SOURCES, render_view


def test_english_repair_chain_replays_previous_changes_before_new_calls(tmp_path, monkeypatch):
    from argparse import Namespace
    from sdd import behavior_localization as loc
    rounds = [tmp_path/"first", tmp_path/"second"]
    args = Namespace(out=tmp_path, repair_english=rounds, verify_english=None)
    calls = []
    def step(args, catalog, commit, rejected, prior, index):
        calls.append((rejected, prior, index))
        return [str(index)]
    monkeypatch.setattr(loc, "_repair_round", step)
    loc.repair_english(args, {}, "sha")
    assert calls == [(rounds[0], rounds[1], 0), (rounds[1], None, 1)]
    args.verify_english = tmp_path/"accepted"
    calls.clear()
    loc.repair_english(args, {}, "sha")
    assert calls == [(rounds[0], rounds[1], 0), (rounds[1], args.verify_english, 1)]


def test_english_repair_targets_do_not_change_a_quoted_heading():
    from sdd.behavior_localization import repair_targets
    strings = {"제목": "Heading", "{{0}}  요청": "{{0}}  Pending request"}
    issues = [{"location": '"Heading" / "Pending request"', "reason": "actor"},
              {"location": '"{{0}}  요청"', "reason": "order"}]
    assert repair_targets(strings, issues) == {"{{0}}  요청": ["actor", "order"]}
    with pytest.raises(ValueError, match="exact translation"):
        repair_targets({**strings, "다른 요청": "Pending request"}, issues)


def test_guard_repair_requires_a_unique_complete_label():
    from sdd.behavior_localization import repair_targets
    issue = {"location": '"[Acquire lock]"', "reason": "actor"}
    assert repair_targets({"획득": "Acquire lock"}, [issue]) == {"획득": ["actor"]}
    for strings in ({"획득": "Acquire lock", "조건": "[Acquire lock]"},
                    {"획득": "Acquire lock now"}):
        with pytest.raises(ValueError, match="exact translation"):
            repair_targets(strings, [issue])


def test_reader_success_keeps_technical_blocker(tmp_path):
    from sdd.behavior_build import _chapter_route
    from sdd.behavior_chapter import ChapterRejection
    from sdd.state_io import save, read_json
    issue = {"resolved": True, "outcome": "sequence", "reason": "wrong order"}
    save(tmp_path/"evaluation.json", {"evaluations": {
        "first": issue, "second": {"resolved": True, "outcome": "pass"}}})
    with pytest.raises(ChapterRejection, match="revise-chapter"):
        _chapter_route(tmp_path)
    assert read_json(tmp_path/"revision.json")["blockers"] == [issue]


def test_nonfigure_major_stops_before_visual_repair(tmp_path):
    from sdd.behavior_build import _chapter_route
    from sdd.behavior_chapter import ChapterRejection
    from sdd.state_io import save, read_json
    issue = {"kind": "evidence", "impact": "missing_contract"}
    save(tmp_path/"design.json", {"defects": [issue], "advisories": [{"impact": "wording"}]})
    with pytest.raises(ChapterRejection, match="revise-chapter"):
        _chapter_route(tmp_path)
    assert read_json(tmp_path/"revision.json") == {"target": "chapter", "blockers": [issue]}
    save(tmp_path/"design.json", {"defects": [{"kind": "figure"}]})
    _chapter_route(tmp_path)


def test_private_translation_requires_reviewed_input(tmp_path):
    from argparse import Namespace
    from sdd.behavior_build import run
    with pytest.raises(ValueError, match="requires --reuse"):
        run(Namespace(prepare_english=tmp_path/"translator.yaml", reuse=None))
    with pytest.raises(ValueError, match="requires --english-review"):
        run(Namespace(verify_english=tmp_path, english_review=None))


def test_translation_preview_isolates_generation_and_translation_settings(tmp_cfg, tmp_path):
    from copy import deepcopy
    translator = deepcopy(tmp_cfg)
    translator.raw.update(site=dict(translation_batch_size=8), review=dict(cli_checkpoint=True))
    tmp_cfg.set_figure_views({"developer.md": []})
    tmp_cfg.set_translation_preview(tmp_path/"translator.yaml", translator, tmp_path/"catalog.json")
    assert tmp_cfg.site.figure_views == {"developer.md": []}
    assert tmp_cfg.review.cli_checkpoint and tmp_cfg.site.batch_size() == 8
    assert tmp_cfg.paths["translation_profile"] == tmp_path/"translator.yaml"
    assert tmp_cfg.site.english_catalog == str(tmp_path/"catalog.json")


def test_private_translation_checks_revision_and_never_publishes(tmp_cfg, tmp_path, monkeypatch):
    from argparse import Namespace
    from sdd import behavior_build, localization_cli
    from sdd.state_io import save, read_json
    profile = tmp_path/"translate.yaml"
    profile.write_text("agent: {kind: cli, runner: claude, model: test}\nsite: {translation_batch_size: 8}\n")
    args = Namespace(prepare_english=profile, repo=tmp_cfg.root, out=tmp_path/"private")
    args.out.mkdir()
    monkeypatch.setattr(behavior_build, "_configure_pages", lambda cfg, *a: cfg.set_figure_views({}))
    from sdd import behavior_localization
    monkeypatch.setattr(behavior_localization, "labels", lambda *a: {"제목"})
    monkeypatch.setattr(behavior_localization, "figures", lambda *a: [])
    def prepare(cfg, target, *, translate, figure_labels, recover_batches):
        assert figure_labels == {"제목"}
        assert translate and cfg.paths["translation_profile"] == profile
        assert cfg.site.batch_size() == 8
        save(target, {"source_commit": "a", "strings": {"제목": "Title"}})
        return {"missing_translations": 0}
    monkeypatch.setattr(localization_cli, "prepare_catalog", prepare)
    monkeypatch.setattr(behavior_build, "resolve_commit", lambda *a: "b")
    with pytest.raises(ValueError, match="changed source"):
        behavior_build._prepare_english(args, tmp_cfg, tmp_path, "a")
    assert not (args.out/"translation.json").exists()
    monkeypatch.setattr(behavior_build, "resolve_commit", lambda *a: "a")
    behavior_build._prepare_english(args, tmp_cfg, tmp_path, "a")
    assert read_json(args.out/"translation.json")["source_commit"] == "a"
    assert not (args.out/"site").exists()


def structured():
    spec = example("state")
    spec["dependencies"] = ["source"]
    spec["visual_checks"] = [dict(focus="실패 처리", require=["실패", "중단"])]
    spec["visual"]["facts"] = {"condition_1": dict(when="실패", effect="중단",
                                                  path="source", quote="wait();")}
    spec["visual"]["notes"] = ["실패 → 중단"]
    return spec


def test_facts_are_projected_and_visible():
    spec = structured()
    graph, view = projection(spec)
    assert view["rows"][0]["changes"] == ["item · A → B"]
    svg = render_view(graph, view)
    assert "실패 → 중단" in svg and "item · A → B" in svg
    body, _, _ = behavior_model.project(spec, SOURCES, 4)
    assert "조건별 결과" in body and "실패 → 중단" in body
    assert "wait();" not in body and "소스 근거" not in body


@pytest.mark.parametrize("damage", [
    lambda s: s.update(traces={}),
    lambda s: s.update(dependencies=["unrelated"]),
    lambda s: s["traces"]["item"].update(initial="B"),
    lambda s: s["visual"]["facts"]["condition_1"].update(quote="made_up()"),
    lambda s: s["visual"]["facts"]["condition_1"].update(effect="계속"),
    lambda s: s["visual"]["facts"].clear(),
    lambda s: s["visual"].update(notes=["실패 → 계속"]),
])
def test_incomplete_or_changed_conditions_rejected(damage):
    spec = structured()
    damage(spec)
    with pytest.raises(ValueError):
        projection(spec)


def test_review_scope_follows_declared_dependencies():
    body, row, _ = behavior_model.project(structured(), SOURCES, 4)
    article = "# Guide\n\nIntro\n\n## One\n\n" + body + "\n\n## Next\n\nEnd"
    key = "figure_1"
    requirements = {key:dict(row, policy=5)}
    assert _local_sources(dict(SOURCES, other="abc"), row) == SOURCES
    assert "Intro" not in review_text(article, key, requirements)
    def context(text, sources):
        return _contexts(text, sources, requirements)[key]
    baseline = context(article, SOURCES)
    assert context(article.replace("Intro", "New").replace("End", "Changed"), dict(SOURCES, other="new")) == baseline
    assert context(article.replace("One", "Changed"), SOURCES) != baseline
    assert context(article, dict(source="other")) != baseline
    assert _local_sources(dict(source="a", other="b"), {}) == dict(source="a", other="b")


def test_condition_field_selection_preserves_source_path():
    spec = structured()
    fields = compact_views._editable(spec, spec["visual"], [["notes", 0]])
    assert list(fields.values()) == [["facts", "condition_1", k] for k in ("when","effect","path","quote")]


def test_reuse_projection_requires_unchanged_evidence_and_semantics():
    original = structured()
    old = dict(behavior_model=dict(sections=[original]), evidence_sha={"source": "abc"})
    for changed in ("other", "source", "checks"):
        entry = deepcopy(original)
        del entry["visual"]
        if changed == "checks":
            entry["checks"] = ["changed"]
        manifest = dict(evidence_sha={"other": "new", "source": "new" if changed == "source" else "abc"})
        pending = behavior_model.carry(dict(sections=[entry]), old, manifest)
        assert bool(pending["sections"]) == (changed != "other")
        assert ("visual" in entry) == (changed == "other")


def test_chapter_rejection_cannot_be_silently_downgraded(tmp_path, monkeypatch):
    from sdd import behavior_draft
    calls = []

    def route(config, dest, data, contract, *args, **kwargs):
        calls.append(data)
        return {"0": ["figure_2"]}

    monkeypatch.setattr(behavior_draft, "_write", route)
    model = dict(sections=[structured(), structured()])
    issue = dict(resolved=False, outcome="visual", reason="missing condition")
    report = dict(passed=False, evaluations=dict(task_1=issue, task_2=dict(resolved=True)))
    actual = compact_views._route_visuals("config", tmp_path, model, report)
    assert actual == {"figure_1": [], "figure_2": [issue]}
    issue["outcome"] = "technical"
    with pytest.raises(ValueError, match="non-figure"):
        compact_views._route_visuals("config", tmp_path, model, report)
    assert len(calls) == 1


@pytest.mark.parametrize(("when", "effect"), [("실패 /", "취소 중 하나 → 중단"), ("실패", "/ 취소 중 하나 → 중단")])
def test_condition_list_cannot_cross_the_result_arrow(when, effect):
    spec = structured()
    visual = spec["visual"]
    visual["facts"]["condition_1"].update(when=when, effect=effect)
    visual["notes"] = [when + " → " + effect]
    with pytest.raises(ValueError, match="조건 목록"):
        projection(spec)
    assert ["notes", 0] in compact_views._repair_fields(spec, visual).values()


def test_model_correction_is_local_and_keeps_obligations(tmp_path):
    from sdd.behavior_build import _correct_source
    from sdd.state_io import save
    save(tmp_path/"source-status.json", {"blocked":{"figure_2":["required_gap"]}})
    save(tmp_path/"source/response.json", {"figure_2":{"findings":[{"counterexample":"before"}]}})
    plan = dict(sections=[dict(id=k, checks=["required"], files=[k]) for k in ("one","two")])
    original = deepcopy(plan)
    model = dict(sections=[dict(id="two", events=["event"])])
    _correct_source(plan, tmp_path, model)
    assert plan["sections"][1].pop("correction")["findings"] == [{"counterexample":"before"}]
    assert plan == original
    save(tmp_path/"source/response.json", {"figure_2":{"findings":[]}})
    with pytest.raises(ValueError, match="counterexample"):
        _correct_source(plan, tmp_path, model)


@pytest.mark.parametrize("name", ["index.html","assets/search.json","download/full.md","figure.svg"])
def test_source_leaks_are_blocked_in_reader_artifacts(tmp_path, name):
    from sdd.behavior_edition import check_public_files
    section = dict(guide=dict(tour=[dict(declaration="bool start() {")]),
                   events=[dict(quote="return stop();")], visual=dict(facts={}))
    manifest = dict(ranges={"src/a.cpp":[]}, behavior_model=dict(sections=[section]))
    target = tmp_path/name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("start()", encoding="utf8")
    check_public_files(tmp_path, manifest, tmp_path/"missing")
    if name.endswith(".html"):
        from sdd.full_document import SCRIPT
        section["events"].append(dict(quote="return true;"))
        target.write_text(f"<script>{SCRIPT}</script>", encoding="utf8")
        check_public_files(tmp_path, manifest, tmp_path/"missing")
        target.write_text("<script>return true;</script>", encoding="utf8")
        with pytest.raises(ValueError, match="Source evidence"):
            check_public_files(tmp_path, manifest, tmp_path/"missing")
    for leaked in ["src%2Fa.cpp", "return stop();", "bool start() {", "소스 근거"]:
        target.write_text(leaked, encoding="utf8")
        with pytest.raises(ValueError, match="Source evidence"):
            check_public_files(tmp_path, manifest, tmp_path/"missing")
