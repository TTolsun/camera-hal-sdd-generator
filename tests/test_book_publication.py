from hashlib import sha256
import json
from types import SimpleNamespace as NS

import pytest

from sdd.design_study.__main__ import save
from sdd.design_study.author import markdown
from sdd.design_study.book_publication import articles, translate_pages
from sdd.design_study.book_review import audit
from sdd.design_study.book_view import render


COMMIT = "a" * 40


def _record(folder, number, payload, response):
    folder.mkdir(parents=True, exist_ok=True)
    prefix = folder / f"{number:03}_study"
    save(prefix.with_suffix(".response.md"), response)
    prefix.with_suffix(".md").write_text("\n<!-- user -->\n" + json.dumps(payload), encoding="utf-8")


@pytest.mark.parametrize("change", ["none", "outline", "reader_input", "reader_output"])
def test_review_material_matches_published_manuscript(tmp_path, change):
    folder = tmp_path / "pass-1"
    path = folder / "chapter-01/1"
    path.mkdir(parents=True)
    model = dict(purpose="정지", components=[dict(name="큐", responsibility="반환", concepts=[1])],
                 gaps=[], relations=[])
    edition = dict(opening="의문")
    chapter = dict(title="제출", goal="제출 조건", concepts=[1], requires=[], task="독자 시험", transition="종료")
    outline = dict(title="흐름", premise="어디로?", chapters=[chapter], deferred=[])
    draft = dict(title="신호", plan="순서", sections=[
        dict(heading="시작", lead="대기", explanation="알림", findings=[1], nodes=["처리", "완료"],
             edges=[dict(start=1, end=2, label="보낸다")], visual_reason="순서")])
    text = markdown(draft)
    (path / "article.md").write_bytes(text.encode())
    save(path / "draft.json", draft)
    save(path.parent / "inputs.json", dict(source_commit=COMMIT, study=dict(source_commit=COMMIT)))
    save(path / "evidence.json", dict(source_commit=COMMIT, sha256={"a.cpp": sha256(b"run();").hexdigest()}))
    answer = dict(role="독자", answer="답", basis="설명")
    answers = dict(task_1=dict(task=chapter["task"], **answer))
    evaluations = dict(task_1=dict(outcome="pass", file="a.cpp", revision="", reason="확인"))
    save(path / "evaluation.json", dict(passed=True, evaluations=evaluations, answers=answers))
    _record(path / "review", 1, dict(article="changed" if change == "reader_input" else text, task=chapter["task"]),
            dict(answer, answer="changed") if change == "reader_output" else answer)
    _record(path / "review", 2, dict(article=text, sources={"a.cpp": "run();"}, answers=answers), evaluations)

    def ask(system, payload, schema):
        result = dict(issues=[], coverage=[dict(chapter=1, finding="확인")], rationale="승인")
        _record(folder / "review", 1, payload, result)
        return result

    save(folder / "review.json", audit(outline, model, {1: text}, ask, principles=[], edition=edition))
    if change == "outline":
        outline["premise"] = "검토되지 않은 내용"
    save(tmp_path / "inputs.json", dict(source_commit=COMMIT, outline=outline, model=model, principles=[]))
    save(tmp_path / "edition.json", edition)
    book = render(outline, model, {1: text}, 4).encode()
    (tmp_path / "book.md").write_bytes(book)
    accepted = {"1": dict(origin=path.relative_to(tmp_path).as_posix(), sha256=sha256(text.encode()).hexdigest())}
    save(folder / "chapters.json", dict(accepted=accepted))
    save(tmp_path / "book.json", dict(passes=1, source_commit=COMMIT, sha256=sha256(book).hexdigest(), chapters=accepted))
    if change == "none":
        assert articles(tmp_path, COMMIT, 4)["chapter-01.md"] == text
    else:
        with pytest.raises(ValueError):
            articles(tmp_path, COMMIT, 4)


def test_translation_cache(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("en")
    cfg = NS(agent=NS(model="writer"), visuals=NS(max_nodes=4))
    judge = NS(agent=NS(model="judge"))
    calls = []

    def caller(profile, directory):
        def ask(system, data, schema):
            calls.append(directory)
            if len(calls) == 1:
                raise RuntimeError("interrupted")
            if profile is cfg.agent:
                return {"heading_1": "Queue"}
            verdict = dict(issues=[], rationale="approved")
            _record(directory, 1, data, verdict)
            return verdict
        return ask

    def run(commit=COMMIT):
        return translate_pages({"index.md": "# 대기열"}, cfg, judge, tmp_path, caller, save, 1, commit)

    with pytest.raises(RuntimeError, match="interrupted"):
        run()
    assert run() == run() == {"index.md": "# Queue"}
    assert len(calls) == 3 and calls[0].parent.is_dir() and calls[0] != calls[1]
    cfg.agent.model = "another"
    run()
    judge.agent.model = "replacement"
    run()
    run("b" * 40)
    assert len(calls) == 9
    (calls[-1].parents[1] / "article.md").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError):
        run("b" * 40)
