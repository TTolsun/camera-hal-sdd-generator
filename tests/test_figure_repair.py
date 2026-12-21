import pytest

from sdd.auto_views import _prepare, diagrams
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
