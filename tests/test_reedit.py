"""Exercise book-level editing boundaries without a model CLI or prior verdicts."""
from types import SimpleNamespace as NS

import pytest
from jsonschema import ValidationError

from sdd import editorial
from sdd.design_study import __main__ as study, reedit, revision_review
from sdd.design_study.author import markdown
from sdd.state_io import read_json, save, text_digest


@pytest.fixture
def book(tmp_path, monkeypatch):
    args = NS(book=tmp_path / "book.json", repo=tmp_path, out=tmp_path / "new", chapters=None,
              check=False, reader="reader", technical="tech", writer="writer", final="final")
    sources = {"service.cpp": "submit();"}
    monkeypatch.setattr("sdd.design_study.revise.corpus", lambda *a, **kw: sources)
    chapters = {}
    for key in ("one", "two"):
        prior = tmp_path / key / "1"
        prior.mkdir(parents=True)
        save(prior.parent / "inputs.json", dict(source_commit="pin", mode="source",
             sha256={"service.cpp": text_digest("submit();")}, study=dict(tasks=["소유권 이전"])))
        save(prior / "knowledge.json", dict(findings=[dict(files=["service.cpp"], claim="원래 근거")]))
        save(prior / "evaluation.json", {"passed": True})
        save(prior / "windows.json", {"service.cpp": [[0, 9]]})
        row = dict(heading="경계", lead="기존 설명", explanation="원문입니다.", findings=[1],
                   nodes=["입력", "제출"], edges=[dict(start=1, end=2, label="전달")], visual_reason="순서")
        draft = dict(title=key, plan="internal", sections=[row, dict(row, heading="완료")])
        save(prior / "draft.json", draft)
        (prior / "article.md").write_text(markdown(draft), "utf8")
        chapters[key] = dict(prior=key + "/1", windows=key + "/1/windows.json",
                             sha256=text_digest(markdown(draft)))
    save(args.book, dict(commit="pin", chapters=chapters))
    return args


def fake_roles(monkeypatch, *, block=False, cross=False, retry=False):
    seen = []
    def invoke(profile, folder, role):
        def call(system, data, schema):
            seen.append(role)
            if role == "write":
                assert len(data["sections"]) == 2 and "sources" not in data
                assert data["findings"]["1"]["claim"] == "원래 근거"
                assert "evaluation" not in data
                assert all(rule in system for rule in editorial._sections()["집필"])
                if folder.name == "candidate":
                    assert editorial._example("transition") in system
                return {k: dict(lead="편집된 도입", paragraphs=["결과입니다.", folder.name])
                        for k in data["sections"]}
            assert " → " not in system
            if role == "reader-1":
                assert set(data) == {"article", "task"} and "편집된 도입" in data["article"]
                return dict(solved=True, role="신입", answer="제출", basis="도입")
            if role == "technical":
                assert "previous_prose" in data and "service.cpp" in data["sources"]
                verdict = dict(resolved=True, file="service.cpp", reason="확인", outcome="pass", revision="")
                state = "unsupported" if block else "consistent"
                return dict(verdict=dict(task_1=verdict), repairs=[], suggestions=[],
                            retention={}, branches={"1": [state], "2": ["consistent"]})
            if role == "design":
                assert set(data) == {"article", "tasks"}
                fail = retry and folder.name == "candidate"
                defects = [dict(kind="prose", quote="# " + folder.parent.name + "\n", reason="주어 누락")] if fail else []
                return dict(passed=not fail, depth="근거", readability="설명", visuals="확인",
                            blockers="주어" if fail else "", defects=defects)
            assert role == "book.review" and set(data) == {"one", "two"}
            return dict(repairs=[dict(chapter="one", question="확인")] if cross else [], limitations=[])
        return call
    monkeypatch.setattr(revision_review, "invoke", invoke)
    monkeypatch.setattr(reedit.incremental, "invoke", invoke)
    return seen


def test_edit_all_previously_passed_chapters_and_blind_review(book, monkeypatch):
    seen = fake_roles(monkeypatch)
    assert reedit.run(book)
    assert seen == ["write", "reader-1", "technical", "design"] * 2 + ["book.review"]
    assert read_json(book.out / "reedit.json")["complete"]
    for key in ("one", "two"):
        before, after = book.repo / key / "1", book.out / key / "candidate"
        assert read_json(before / "knowledge.json") == read_json(after / "knowledge.json")
        a, b = read_json(before / "draft.json"), read_json(after / "draft.json")
        for old, new in zip(a["sections"], b["sections"], strict=True):
            for field in ("findings", "heading", "nodes", "edges"):
                assert old[field] == new[field]
            assert old["lead"] != new["lead"]


@pytest.mark.parametrize("scenario", ["cross", "block", "subset", "retry"])
def test_only_completed_whole_book_can_advance(book, monkeypatch, scenario):
    seen = fake_roles(monkeypatch, block=scenario == "block", cross=scenario == "cross", retry=scenario == "retry")
    if scenario == "subset":
        book.chapters = ["two"]
    assert reedit.run(book) == (scenario in ("subset", "retry"))
    assert read_json(book.out / "reedit.json")["complete"] == (scenario == "retry")
    if scenario == "retry":
        assert seen.count("technical") == seen.count("design") == 4
    if scenario == "block":
        assert seen == ["write", "reader-1", "technical"]


def test_preflight_every_chapter_before_writing(book, monkeypatch):
    seen = fake_roles(monkeypatch)
    book.check = True
    assert reedit.run(book)
    book.check = False
    book.chapters = ["one"]
    (book.repo / "two/1/article.md").write_text("changed", "utf8")
    with pytest.raises(ValueError, match="원고 불일치"):
        reedit.run(book)
    assert not seen and not book.out.exists()


def test_reject_noop_and_extra_fields(book, monkeypatch):
    def invoke(*a):
        def same(system, data, schema):
            return {k: dict(lead=s["lead"], paragraphs=[s["explanation"]]) for k, s in data["sections"].items()}
        return same
    monkeypatch.setattr(revision_review, "invoke", invoke)
    with pytest.raises(ValueError, match="본문 변경"):
        reedit.run(book)
    assert not read_json(book.out / "reedit.json")["complete"]
    monkeypatch.setattr(revision_review, "invoke", lambda *a: lambda *_: {"nodes": []})
    with pytest.raises(ValidationError):
        reedit.run(book)


def test_first_book_routes_blind_and_technical_separately(tmp_path, monkeypatch):
    profiles = NS(reader_profile=NS(agent="reader"))
    monkeypatch.setattr(study, "caller", lambda agent, directory: lambda *a: agent)
    judge = study._judge(profiles, NS(agent="tech"), tmp_path)
    assert judge("", dict(article="", task=""), {}) == "reader"
    assert judge("", dict(article="", sources={}, answers={}), {}) == "tech"
    assert study._judge(NS(), NS(agent="default"), tmp_path)("", {}, {}) == "default"
