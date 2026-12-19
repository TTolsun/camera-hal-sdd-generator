"""The publication boundary must not leak research prompts or unreviewed translations."""
from types import SimpleNamespace as NS
import json

import pytest

from sdd.design_study import full_edition as edition
from sdd.design_study.__main__ import save
from sdd.design_study.concept_titles import check_article, concept
from sdd.design_study.regression import read_book
from sdd.design_study.entry_guide import TOPICS


@pytest.mark.parametrize("value", [
    "장치가 없으면?", "장치는 어디에 있나요", "버퍼가 반환됩니다", "제2장 등록",
    "1. 설계", "배경", "How buffers return", "Can buffers be reused", "Who owns a buffer",
    "Chapter 3 Ownership", "Next steps", "What happens？",
])
def test_concepts_reject_questions_sentences_and_placeholders(value):
    with pytest.raises(ValueError):
        concept(value, set())


def test_heading_scope_and_prose():
    check_article("# 장치 소유권\n\n## 장치 등록\n\n장치를 등록합니다.")
    for extra in ("### 등록할 수 있나요?", "## 장치등록", "어떻게 등록하나요?"):
        with pytest.raises(ValueError):
            check_article("# 장치 소유권\n\n## 장치 등록\n\n" + extra)


@pytest.mark.parametrize("bilingual", [False, True])
def test_full_edition_replans_and_grades_the_edited_copy(tmp_path, monkeypatch, bilingual):
    commit = "a" * 40
    args = NS(out=tmp_path, commit=commit, bilingual=bilingual, writers=1)
    cfg = NS(agent="writer", visuals=NS(max_nodes=12))
    review = NS(agent="reader")
    name = "chapter-01"
    folder = tmp_path / name
    folder.mkdir()
    original = "# 어디로 갈까?\n\n## 언제?\n\n버퍼가 반환됩니다.\n\n## 어떻게?\n\n먼저 등록합니다.\n"
    (folder / "article.md").write_text(original, encoding="utf8")
    (tmp_path / "outline.md").write_text("# 설계 안내\n\n장치를 살펴봅니다.\n", encoding="utf8")
    save(tmp_path / "inventory.json", dict(source_commit=commit))
    save(tmp_path / "accepted.json", {name: name})
    save(tmp_path / "continuity-1.json", dict(repairs=[]))
    save(tmp_path / (name + ".json"), {})
    save(folder / "evaluation.json", dict(passed=True))
    english = {"설계 안내": "Design guide", "장치를 살펴봅니다.": "This guide covers devices.",
               "버퍼 소유권": "Buffer ownership", "버퍼 등록": "Registration", "버퍼 반환": "Return",
               "먼저 등록합니다.": "Registration comes first.", "버퍼가 반환됩니다.": "The buffer returns."}
    calls = []
    english.update(zip(TOPICS.values(), ["Project benefits", "System architecture", "Request lifecycle",
                                         "Customer evaluation", "Developer onboarding"]))
    english.update({"등록합니다.": "Register a buffer.", "반환합니다.": "Return a buffer.",
                    "등록": "Register", "반환": "Return", "완료": "Complete"})

    def caller(agent, path):
        def ask(system, data, schema):
            calls.append(path.name)
            if "entry-guide" in path.parts:
                if path.name == "writing":
                    assert agent == "writer" and "weekly" not in data
                    return guide_draft()
                assert agent == "reader" and data["article"].count("flowchart TB") == 2
                return dict(issues=[], rationale="근거 확인")
            if path.name == "classification":
                return {"chapter-01.md": "vendor"}
            if path.name == "planning":
                assert agent == "writer"
                title = "버퍼 소유권" if data["feedback"] else "버퍼를 소유하나"
                return dict(chapters=[dict(path="chapter-01.html", title=title, ko="소유권", en="Ownership",
                                           sections=[dict(id="1.2", heading="버퍼 등록"),
                                                     dict(id="1.1", heading="버퍼 반환")])], edits=[])
            if "coverage" in schema["properties"]:
                assert agent == "reader" and "어디로" not in data["articles"]["chapter-01.md"]
                return dict(coverage=["chapter-01.md"], issues=[], rationale="등록과 반환")
            if path.name == "inspect":
                assert agent == "reader"
                return dict(sections=[dict(heading=h, visual="omitted", reason="짧은 설명")
                                      for h in data["headings"]], issues=[], rationale="조건 확인")
            if path.name == "translation":
                assert agent == "writer"
                fields = {k: english[v] for k, v in data["fields"].items()}
                if name in path.parts and path.parent.name == "1":
                    fields["heading_1"] = "Who owns buffers?"
                return fields
            assert agent == "reader" and "?" not in data["translation"]
            return dict(issues=[], rationale="일치")
        return ask

    def build(root, cfg, ko, en, sha, nav):
        assert "## 전체 아키텍처" in ko["index.md"]
        assert "## System architecture" in en["index.md"]
        assert en["index.md"].count("[Buffer ownership](chapter-01.md)") == 2
        assert nav["ko"][1][1] == "소유권" and nav["en"][1][1] == "Ownership"
        assert en["chapter-01.md"].startswith("# Buffer ownership")
        assert ko["chapter-01.md"].index("등록") < ko["chapter-01.md"].index("반환")

    monkeypatch.setattr(edition, "build_pages", build)
    monkeypatch.setattr(edition, "build_downloads", lambda *a: None)
    monkeypatch.setattr(edition, "write_manifest", lambda *a: None)
    monkeypatch.setattr(edition, "verify_site", lambda *a: {})
    edition.publish(args, cfg, review, caller, save, {name: (folder, original, None)})
    assert calls.count("inspect") == 1
    assert calls.count("planning") == 2
    assert calls.count("translation") == (3 if bilingual else 0)
    pages, _ = read_book(tmp_path)
    assert pages["1"].startswith("# 버퍼 소유권")
    assert json.loads((tmp_path / "editing.json").read_bytes())["passes"] == 2
    (tmp_path / "edited/chapter-01.md").write_text("changed")
    with pytest.raises(ValueError, match="변경"):
        read_book(tmp_path)


def test_incremental_translation_is_bound_to_the_edited_korean(tmp_path):
    from sdd.design_study.reuse import digest, translation

    name = "chapter-01"
    folder = tmp_path / "translation" / name
    folder.mkdir(parents=True)
    en = b"# Ownership"
    (folder / "article.md").write_bytes(en)
    edited = "# 소유권"
    save(tmp_path / "verified.json", {name: dict(
        key="source", korean=digest(b"# Who owns it?"),
        published=digest(edited.encode()), english=digest(en))})
    dest = tmp_path / "new"
    assert translation(tmp_path, name, "# Who owns it?", dest, save) is None
    assert translation(tmp_path, name, edited, dest, save) == en.decode()


def test_time_clause_in_english_noun_phrase_is_not_a_question():
    concept("Default matrix when metering modes are missing", set(), english=True)


def guide_draft():
    draft = {key: dict(lead="등록합니다.", detail="반환합니다.", chapter="chapter-01.md") for key in TOPICS}
    draft["developer"]["lead"] = "먼저 등록합니다."
    draft["architecture"].update(nodes=["API", "Queue"], edges=[dict(start=1, end=2, label="등록")])
    draft["flow"].update(nodes=["등록", "반환"], edges=[dict(start=1, end=2, label="완료")])
    return draft


def test_weekly_hints_are_not_review_evidence(tmp_path):
    from sdd.design_study.entry_guide import generate
    args = NS(out=tmp_path, wiki_guide={"wiki": {"Claim.md": "무제한 처리"}})
    pages = {"index.md": "# 큐 설계\n\n큐를 사용합니다.", "chapter-01.md": "# 버퍼 소유권\n\n버퍼를 반환합니다."}
    cfg = NS(agent="writer", visuals=NS(max_nodes=3))
    calls = []

    def caller(agent, path):
        def ask(system, data, schema):
            calls.append(agent)
            if agent == "writer":
                assert data["weekly"] == args.wiki_guide
                draft = guide_draft()
                if path.parent.name == "1":
                    draft["developer"]["chapter"] = "chapter-99.md"
                return draft
            assert "무제한" not in str(data) and "weekly" not in data
            return dict(issues=["근거 없는 성능 보장"], rationale="출처 없음")
        return ask

    with pytest.raises(ValueError, match="근거 없는 성능"):
        generate(args, cfg, NS(agent="reviewer"), pages, caller, save)
    assert calls == ["writer", "writer", "reviewer", "writer", "reviewer"]
