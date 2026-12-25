import json
from types import SimpleNamespace

import pytest

from sdd.behavior_edition import pages, write_pages
from sdd.design_study.review_checkpoint import check_copies
from sdd.index_navigation import guide_symbols
from sdd.state_io import save


def test_search_links_only_navigable_guide_entries():
    link = '<a href="#code-stage-1"><code>handle()</code></a>'
    target = '<p id="code-stage-1"><code>int handle()</code></p>'
    assert list(guide_symbols(link*2 + target, "a.html", "API")) == [
        dict(kind="symbol", title="handle()", page="API", url="a.html#code-stage-1")]
    assert not list(guide_symbols(link, "a.html", "API"))
    assert not list(guide_symbols(link + target*2, "a.html", "API"))


@pytest.mark.parametrize("name", ["response.json", "001_study.response.md"])
def test_study_copy_integrity(tmp_path, name):
    data = dict(passed=False)
    record = SimpleNamespace(raw=json.dumps(data))
    save(tmp_path/"response.json", data)
    (tmp_path/"001_study.response.md").write_text(record.raw + "\n", "utf8")
    check_copies(record, tmp_path)
    (tmp_path/name).write_text('{"passed":true}\n', "utf8")
    with pytest.raises(ValueError, match="response copy"):
        check_copies(record, tmp_path)
    (tmp_path/name).unlink()
    with pytest.raises(ValueError, match="response copy"):
        check_copies(record, tmp_path)


def test_vendor_conditions_follow_focus_and_fail_closed():
    row = dict(id="notify", question="알림 시점", guide=dict(start="연동", next="조건 변경", story=[dict(text="제약")]),
               scope="유효 범위", flow="동작", exceptions="예외", visual_checks=[dict(focus="호출"), dict(focus="수명")],
               visual=dict(notes=["직접 호출", "반환까지 유지"]))
    model = dict(edition=dict(vendor="기기 연동", introduction="고객사", headings={"notify":"알림 등록"},
                              vendor_conditions={"notify":["수명"]}), sections=[row])
    vendor = pages("# 알림 처리 구조", model)[0][2]
    assert "반환까지 유지" in vendor and "직접 호출" not in vendor
    for replacement in ["호출", "수명"]:
        row["visual_checks"][0]["focus"] = replacement
        if replacement == "호출":
            row["visual"]["notes"].pop()
        else:
            row["visual"]["notes"].append("수명")
        with pytest.raises(ValueError, match="vendor condition"):
            pages("# 알림 처리 구조", model)


def test_role_projection_and_titles(tmp_path):
    row = dict(id="notify", question="알림 시점", guide=dict(start="연동", next="조건 변경", story=[dict(text="수명 제약")]),
               scope="유효 범위", flow="동작", exceptions="예외")
    model = dict(edition=dict(vendor="기기 연동", introduction="고객사", headings={"notify":"알림 등록"}), sections=[row])
    article = "# 알림 처리 구조\n\n## 알림 전달\n\n코드 경로"
    output = pages(article, model)
    write_pages(tmp_path, output)
    sections = json.loads((tmp_path/"sections.yaml").read_bytes())["sections"]
    assert all(section["offline_search"] for section in sections)
    assert [r[0] for r in output] == ["For Vendors", "For Developers"]
    assert (tmp_path/"pages/developer.md").read_text("utf8") == article
    assert "수명 제약" in output[0][2]
    assert "유효 범위" in output[0][2] and "코드 경로" not in output[0][2]
    for bad in ("# 알림이 올까?", article + "\n## 어떻게 처리할까?"):
        with pytest.raises(ValueError):
            pages(bad, model)
    row["question"] = "누가 알리나요?"
    with pytest.raises(ValueError):
        pages(article, model)


def test_reader_and_technical_receive_visible_notes_not_reader_evidence(monkeypatch, tmp_path):
    from sdd.design_study import revision_review as rr

    views = [dict(title="처리 경계", summary="수락과 완료", rows=[], note="반환까지 입력 유지")]
    calls = {}

    def ask(profile, out, role):
        def capture(system, data, schema):
            calls[role] = data
        return capture

    def evaluate(article, sources, tasks, judge, **kwargs):
        judge("read", dict(article=article, task=tasks[0]), {})
        judge("check", dict(article=article, sources=sources), {})
        return {}

    monkeypatch.setattr(rr, "invoke", ask)
    monkeypatch.setattr(rr, "evaluate", evaluate)
    args = SimpleNamespace(technical="technical", reader="reader")
    rr.review("guide", {"file":"code"}, ["task"], args, tmp_path, views=views)
    assert calls["reader-1"] == dict(article="guide", task="task", rendered_views=views)
    assert calls["technical"]["rendered_views"] == views
    rr.review("guide", {"file":"code"}, ["task"], args, tmp_path)
    assert all("rendered_views" not in payload for payload in calls.values())


def test_edition_titles_keep_product_in_site_only():
    from sdd.behavior_edition import chapter_titles
    model = dict(edition=dict(vendor="Optics 연결과 확인"))
    source = "# Optics SDD 처리 흐름\n\nOptics 본문"
    template, result = chapter_titles(source, model, "Optics SDD")
    assert template == "# 처리 흐름\n\nOptics 본문"
    assert result["edition"]["vendor"] == "연결과 확인"
    assert model["edition"]["vendor"] == "Optics 연결과 확인"
    assert chapter_titles("# OpticsPlus 내부", model, "Other SDD") == ("# OpticsPlus 내부", model)
    with pytest.raises(ValueError, match="topic"):
        chapter_titles("# Optics", model, "Optics SDD")


def test_existing_edition_model_creates_new_output(tmp_path, monkeypatch):
    from sdd import behavior_model, config
    from sdd.design_study import analysis

    args = SimpleNamespace(config=tmp_path/"config", template=tmp_path/"page.md",
                           repo=tmp_path, out=tmp_path/"new", evidence=tmp_path/"facts.json",
                           model=tmp_path/"original.json")
    args.template.write_text("# Optics 처리 흐름", "utf8")
    save(args.model, dict(edition=dict(vendor="Optics 연동 조건")))
    save(args.evidence, dict(source_commit="abc", ranges={}, evidence_sha={}))
    monkeypatch.setattr(analysis, "corpus", lambda *a, **kw: {})
    monkeypatch.setattr(config, "load", lambda path: SimpleNamespace(
        site=SimpleNamespace(title="Optics SDD"), visuals=SimpleNamespace(max_nodes=8)))
    monkeypatch.setattr(behavior_model, "compile_article", lambda template, *a: (template, {}))
    behavior_model.run(args)
    assert (args.out/"article.md").read_text("utf8").strip() == "# 처리 흐름"
    assert json.loads((args.out/"model.json").read_text("utf8"))["edition"]["vendor"] == "연동 조건"
    with pytest.raises(ValueError, match="new behavior output"):
        behavior_model.run(args)


def test_audience_titles_are_grounded_and_translated_separately():
    from sdd.behavior_edition import audience_titles

    def write(prompt, data, schema):
        assert data["articles"] == dict(vendor="지원 판정", developer="등록 순서")
        assert "고객사" in prompt and "신입" in prompt
        return dict(vendor="지원 장치 확인", developer="장치 등록 순서")

    def translate(prompt, data, schema):
        assert data["ko"]["vendor"] == "지원 장치 확인"
        return dict(vendor="Checking device support", developer="Device registration order")

    args = ("# 공통\n지원 판정", "# 공통\n등록 순서")
    result = audience_titles(*args, write=write, translate=translate)
    assert result["en"]["developer"] == "Device registration order"
    with pytest.raises(ValueError):
        audience_titles(*args, write=write, translate=lambda *_: dict(vendor="Same", developer="SAME"))
    with pytest.raises(ValueError):
        audience_titles(*args, write=lambda *_: dict(vendor="장치 등록", developer="장치등록"),
                        translate=translate)


def test_duplicate_reader_titles_rejected_before_any_write(tmp_path):
    entries = [("For Vendors", "a.md", "# Camera setup\n\nA"),
               ("For Developers", "b.md", "# CAMERA  SETUP\n\nB")]
    with pytest.raises(ValueError, match="duplicate reader title"):
        write_pages(tmp_path, iter(entries))
    assert not (tmp_path / "pages").exists()


def test_paired_chapter_keeps_anchors_and_bodies():
    from sdd.behavior_edition import paired_chapter

    pair = dict(vendor="# Common\n\n## A {#a}\n\nexample", developer="# Common\n\n## B {#b}")
    articles = dict(ko=pair, en=pair)
    out = paired_chapter(articles, write=lambda *_: dict(vendor="장치 지원", developer="장치 등록"),
                         translate=lambda *_: dict(vendor="Device support", developer="Device registration"))
    assert out["en"]["vendor"] == "# Device support\n\n## A {#a}\n\nexample"
    assert out["ko"]["developer"] == "# 장치 등록\n\n## B {#b}"
    assert pair["vendor"].startswith("# Common")
