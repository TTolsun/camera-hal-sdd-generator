from sdd.design_study.relations import Relations


def test_callback_and_member_leads_are_bidirectional_and_ambiguous():
    index = Relations()
    index.add('front.cc', 'out->deliver(x); hook(&Client::onTimeout);')
    index.add('sink.cc', 'void Sink::deliver(int x) {}')
    index.add('other.cc', 'void Other::deliver(int x) {}')
    index.add('client.cc', 'void Client::onTimeout() { mutex.lock(); }')
    edges = index.links()
    assert edges['front.cc'] == {'sink.cc': ['deliver'], 'other.cc': ['deliver'],
                                 'client.cc': ['onTimeout']}
    assert edges['client.cc']['front.cc'] == ['onTimeout']
    assert 'mutex' in index.areas['synchronization']['client.cc']
    assert 'onTimeout' in index.areas['recovery']['front.cc']


def test_common_names_do_not_explode_graph():
    index = Relations()
    index.add('caller.c', 'api->run();')
    for n in range(10):
        index.add(f'impl{n}.cpp', f'void Driver{n}::run() {{}}')
    assert index.links() == {}


def test_gap_review_cannot_inject_files():
    import pytest
    from sdd.design_study.relations import gap_routes

    index = Relations()
    index.add("service.cc", "stop();")
    def ask(*args):
        return {"groups": [{"question": "종료?", "picks": [{"id": 1, "anchors": ["stop"]}]}]}
    with pytest.raises(ValueError, match="후보"):
        gap_routes(index, [], ask, 96000)
    assert gap_routes(index, [], lambda *args: {"groups": []}, 96000) == []


def test_expansion_preserves_quotes_and_limits_unrelated_edges():
    from sdd.design_study.relations import expand
    anchors = {"device.cc": ["Sink *sink; sink->complete(id);"]}
    links = {"device.cc": {"sink.cc": ["complete"], "noise.cc": ["create"]}}
    added = expand(anchors, links, {"sink.cc": "// complete(id);\nvoid Sink::complete(int id) {"}.__getitem__)
    assert added == {**anchors, "sink.cc": ["void Sink::complete(int id) {"]}
    assert list(anchors) == ["device.cc"]


def test_continuity_requires_known_chapter_and_omits_diagram_syntax():
    import pytest
    from sdd.design_study.continuity import audit

    def ask(system, payload, schema):
        assert "flowchart" not in payload["one"]
        assert "after" in payload["one"]
        return {"repairs": [{"chapter": "absent", "question": "Why?"}], "limitations": []}
    with pytest.raises(ValueError):
        audit({"one": "before\n```mermaid\nflowchart\n```\nafter"}, ask)


def test_two_menus_have_the_same_targets_and_readers():
    from sdd.design_study.full_edition import classify, navigation
    ko = {"index.md": "# 전체", "chapter-01.md": "# 내부", "chapter-02.md": "# 통합"}
    groups = classify(ko, lambda *args: {"chapter-01.md": "developer", "chapter-02.md": "vendor"})
    nav = navigation(ko, dict(pages=[
        dict(path=name[:-3] + ".html", group=groups[name], ko=ko[name][2:], en=label)
        for name, label in [("index.md", "Home"), ("chapter-02.md", "Integration"),
                            ("chapter-01.md", "Internal")]]))
    assert [r[2] for r in nav["ko"]] == [r[2] for r in nav["en"]]
    assert [r[0] for r in nav["ko"]] == ["시작하기", "For Vendors", "For Developers"]
    assert [r[0] for r in nav["en"]] == ["Introduction", "For Vendors", "For Developers"]
    assert nav["en"][1][1] == "Integration"


def test_full_collection_routes_after_indexing(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from sdd.design_study import project

    def inventory(*args, relations):
        relations.add("a.cc", "void A::stop() {}")
        return {"files": {"a.cc": {"symbols": ["A::stop"], "includes": []}}}
    monkeypatch.setattr(project, "inventory", inventory)
    args = SimpleNamespace(out=tmp_path, repo=tmp_path, commit="0" * 40, full=True, compact=True, jobs=1)
    cfg = SimpleNamespace(agent=SimpleNamespace(max_input_chars=96000), exclude=[])
    review = SimpleNamespace(agent=SimpleNamespace(max_input_chars=96000))
    def caller(agent, path):
        def ask(system, payload, schema):
            if "index" in payload:
                return {"groups": [{"question": "종료?", "picks": [{"id": 1, "anchors": ["stop"]}]}]}
            assert agent is review.agent and payload["leads"][0][1] == "a.cc"
            return {"groups": []}
        return ask
    monkeypatch.setattr(project, "read_windows", lambda *args: ({"a.cc": "stop"}, {"a.cc": [[0, 4]]}))
    monkeypatch.setattr(project, "discover_batch", lambda *args: [[{"name": "one"}]])
    _, concepts, seen, _ = project._collect(args, cfg, review, caller, lambda *args: None)
    assert seen and concepts[0]["group"] == 1

def test_translation_allows_member_access_only_inside_identifiers():
    import pytest
    from sdd.design_study.book_translation import _slots, _assemble
    article = "# 캐시\n\ncache_->get이 실패한다."
    fields, spans = _slots(article, 16)
    assert "cache_->get" in _assemble(article, spans, dict(zip(fields, ["Cache", "cache_->get fails."])))
    with pytest.raises(ValueError):
        _slots(article + "\n> 제목", 16)


def test_expansion_filters_different_qualified_factory():
    from sdd.design_study.relations import expand
    anchors = {"consumer.cc": ["DeviceFactory::list();"]}
    links = {"consumer.cc": {"other.cc": ["list"]}}
    assert expand(anchors, links, lambda p: "void OtherFactory::list() {}") == anchors

def test_continuity_reuses_only_approved_draft_and_rechecks(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from sdd.design_study import continuity
    from sdd.design_study.__main__ import save
    key = "chapter-01"
    folder = tmp_path / key / "1"
    folder.mkdir(parents=True)
    save(folder / "draft.json", {"title": "approved"})
    save(folder / "knowledge.json", {"problem": "initial"})
    save(tmp_path / (key + ".json"), {"goal": "goal"})
    monkeypatch.setattr("sdd.design_study.author.markdown", lambda draft, **kw: draft["title"])
    args = SimpleNamespace(out=tmp_path, writers=1)
    cfg = SimpleNamespace(agent=None, visuals=SimpleNamespace(max_nodes=16))
    def caller(agent, path):
        def ask(system, data, schema):
            repairs = [] if data[key] == "fixed" else [{"chapter": key, "question": "missing?"}]
            return {"repairs": repairs, "limitations": []}
        return ask
    def write(child, cfg, review, spec, *, prepared, revision):
        assert prepared == "pinned" and "missing?" in revision[2]
        assert revision[0]["title"] == "approved"
        return child.out / "1", "fixed", prepared
    results = {key: (folder, "approved", "pinned")}
    assert continuity.finish(args, cfg, cfg, caller, save, write, results) == 0
    assert (tmp_path / "continuity-2.json").is_file()
    assert results[key][1] == "fixed"
