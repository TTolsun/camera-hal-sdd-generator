from types import SimpleNamespace as NS

import pytest

from sdd.design_study import story_volume as sv
from sdd.design_study.__main__ import save


def test_chapter_repairs_with_configured_style_and_independent_review(tmp_path, monkeypatch):
    (tmp_path / "README.md").write_text("1. 팀 규칙", encoding="utf-8")
    calls = []

    def archived(agent, directory, verify):
        def ask(system, payload, schema):
            calls.append((agent, directory.name, verify))
            if agent == "writer":
                assert "팀 규칙" in system and "camera-sw-writing" in system
                if len(calls) == 3:
                    assert payload["context"]["feedback"] == ["누락된 조건"]
                    assert "초안" in payload["context"]["previous_draft"]
                return dict(sections=[dict(id="1", slots=[["초안" if len(calls) == 1 else "조건 보완"]])])
            assert payload["original"] == original
            return dict(sections=[dict(heading="입력", visual="omitted", reason="단순 조건")],
                        issues=["누락된 조건"] if len(calls) == 2 else [], rationale="검토")
        return ask

    monkeypatch.setattr(sv, "archived", archived)
    original = "# 설정\n\n## 입력\n\n기존 본문\n"
    new = sv.chapter(NS(verify=False), NS(agent="writer", style_dir=tmp_path), NS(agent="judge"),
                     "a.md", original, {}, tmp_path)
    assert "조건 보완" in new
    assert calls == [("writer", "write", False), ("judge", "review", False)] * 2


def test_volume_rewrites_only_flagged_chapter_then_checks_whole_book(tmp_path, monkeypatch):
    args = NS(stories=tmp_path, verify=False, commit="a"*40)
    save(tmp_path / "baseline.json", {})
    pages = {"index.md": "# Overview", "a.md": "# A\n\n## Input\n\nBody"}
    refs = {"a.html": ["source/a.cpp"]}
    cfg = NS(agent="judge", visuals=NS(max_nodes=12))
    checks = []

    def archive(agent, directory, verify):
        def ask(system, payload, schema):
            checks.append((payload["articles"].copy(), verify))
            issues = [dict(page="a.md", issue="중복")] if "Body" in payload["articles"]["a.md"] else []
            return dict(issues=issues, rationale="심사")
        return ask

    def repair(args, cfg, review, name, original, context, folder):
        assert name == "a.md" and context["corrections"] == ["중복"]
        return original.replace("Body", "Edited")

    monkeypatch.setattr(sv, "archived", archive)
    monkeypatch.setattr(sv, "chapter", repair)

    def run():
        return sv.finish(args, cfg, cfg, pages, pages.copy(), refs, {})

    revised, links = run()
    assert links == refs and checks == [(pages, False), (revised, False)]
    args.verify = True
    assert run() == (revised, refs)
    assert checks[-1] == (revised, True)
    (tmp_path / "book.md").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="검토본"):
        run()


def test_unresolved_volume_cannot_publish(tmp_path, monkeypatch):
    monkeypatch.setattr(sv, "archived", lambda *a, **kw: lambda *args: {
        "issues": [{"page": "a.md", "issue": "conflict"}], "rationale": "conflict"})
    monkeypatch.setattr(sv, "chapter", lambda *args: "unresolved")
    args = NS(stories=tmp_path, verify=False)
    with pytest.raises(ValueError, match="conflict"):
        sv.finish(args, None, NS(agent="judge"), {"a.md": "old"}, {"a.md": "new"}, {}, {})
    assert not (tmp_path / "story.json").exists()


@pytest.mark.parametrize("tamper", [False, True])
def test_publish_replays_story_before_translation_and_pins_both_editions(tmp_path, monkeypatch, tamper):
    from sdd.design_study import publish_book as pub

    concepts, stories = tmp_path / "concepts", tmp_path / "stories"
    concepts.mkdir()
    stories.mkdir()
    for path in (concepts / "navigation.json", concepts / "volume.json", stories / "story.json", stories / "book.md"):
        path.write_text(path.name, encoding="utf-8")
    args = NS(concepts=concepts, stories=stories, translations=tmp_path / "en", jobs=1, commit="b"*40,
              out=tmp_path / "output", site=tmp_path / "site")
    pages = {"index.md": "# New"}
    refs = {"index.html": ["source/file"]}

    def replay(options, cfg, review):
        assert options.verify and options.stories == stories
        return pages, refs

    def assemble(stage, cfg, site, nav, ko, en, commit, manuscript, **kw):
        assert ko == pages and en == pages and kw["references"] == refs
        assert manuscript == sv.digest(stories / "book.md")
        assert kw["concepts"] == sv.digest(concepts / "volume.json")
        assert kw["stories"] == sv.digest(stories / "story.json")
        stage.mkdir()
        if tamper:
            (stories / "story.json").write_text("changed", encoding="utf-8")

    monkeypatch.setattr(sv, "run", replay)
    monkeypatch.setattr(pub, "assemble", assemble)
    def translate(ko, *args, concepts):
        assert concepts is True
        return ko

    monkeypatch.setattr(pub, "translate_pages", translate)
    monkeypatch.setattr(pub, "verify_site", lambda stage: {})
    if tamper:
        with pytest.raises(ValueError, match="변경"):
            pub.publish_concepts(args, None, None)
        assert not args.out.exists()
    else:
        pub.publish_concepts(args, None, None)
        assert args.out.is_dir()


def test_edit_plan_keeps_one_copy_of_every_section():
    pages = {"index.md": "# Book", "a.md": "# Design\n\n## Trigger\n\nA\n\n## Cause\n\nB"}
    row = dict(page="a.md", order=[2, 1], reason="순서")
    assert sv.plan(pages, lambda *_: dict(orders=[row])) == {"a.md": row}
    for bad in ([row, row], [dict(row, order=[1, 1])], [dict(row, order=[2])], [dict(row, order=[1.0, 2])]):
        with pytest.raises(ValueError, match="편집 순서"):
            sv.plan(pages, lambda *_: dict(orders=bad))


def test_failed_figure_is_repaired_and_rechecked_against_original(tmp_path, monkeypatch):
    (tmp_path / "README.md").write_text("1. 규칙", encoding="utf-8")
    cfg = NS(agent="writer", style_dir=tmp_path, visuals=NS(max_nodes=7))
    monkeypatch.setattr(sv, "archived", lambda *a, **kw: None)
    monkeypatch.setattr(sv, "rewrite_chapter", lambda source, *_: source + " prose")
    seen = []

    def judge(original, draft, context, ask):
        seen.append((original, draft))
        return [] if "repaired" in draft else ["절 그림 검토 필요. 관계 오류"]

    def repair(source, issues, limit, ask):
        assert limit == 7 and issues == ["절 그림 검토 필요. 관계 오류"]
        return "repaired"

    monkeypatch.setattr(sv, "repair_figures", repair)
    monkeypatch.setattr(sv, "review_chapter", judge)
    result = sv.chapter(NS(verify=False), cfg, cfg, "a.md", "old", {}, tmp_path)
    assert result == "repaired prose"
    assert seen == [("old", "old prose"), ("old", "repaired prose")]


def test_invalid_archived_order_gets_fresh_attempt_on_replay(tmp_path, monkeypatch):
    pages = {"index.md": "# Book", "a.md": "# A\n\n## Input\n\nBody"}
    attempts = []

    def archive(agent, directory, verify):
        def ask(system, payload, schema):
            attempts.append((directory.name, verify))
            if directory.name == "order":
                return dict(orders=[dict(page="a.md", order=[1, 1], reason="duplicate")])
            assert "직전 배치 오류" in system
            return dict(orders=[])
        return ask

    monkeypatch.setattr(sv, "archived", archive)
    for verify in (False, True):
        assert sv.reading_order(NS(stories=tmp_path, verify=verify), NS(agent="a"), pages) == {}
    assert attempts == [(folder, mode) for mode in (False, True) for folder in ("order", "order-2")]
