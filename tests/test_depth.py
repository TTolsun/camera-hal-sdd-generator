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
    anchors = {"device.cc": ["sink->complete(id);"]}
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
