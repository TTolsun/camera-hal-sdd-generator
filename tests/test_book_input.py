import json
from types import SimpleNamespace as NS

import pytest

from sdd.design_study.architecture_view import context, render
from sdd.design_study.book_input import load_plan
from sdd.design_study.outline import markdown


COMMIT = "a" * 40
CFG = NS(exclude=[], visuals=NS(max_nodes=4))


def _save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _review(folder, payload):
    verdict = dict(issues=[], rationale="검토 완료")
    _save(folder / "review.json", verdict)
    _save(folder / "review/001_study.response.md", verdict)
    (folder / "review/001_study.md").write_text("\n<!-- user -->\n" + json.dumps(payload), encoding="utf-8")


@pytest.fixture
def book(tmp_path):
    model = dict(purpose="제출", components=[dict(name="큐", responsibility="전송", concepts=[1, 2])],
                 relations=[], gaps=[])
    chapter = dict(title="누가 제출하나?", goal="제출 경계", task="반환 조건을 설명하세요.",
                   transition="정지", concepts=[1, 2], requires=[])
    outline = dict(title="흐름", premise="구성", chapters=[chapter], deferred=[])
    fields = dict(name="제출", principle="신호", example="실행", limit="준비")
    initial = dict(**fields, group=1, evidence=[dict(file="a.cpp", quote="run();")])
    extra = dict(**fields, evidence=[dict(file="a.cpp", quote="run();")])
    concepts = [initial, dict(extra, followup=1)]
    findings = [dict(step=1, added=[2])]
    _save(tmp_path / "inputs.json", dict(source_commit=COMMIT, exclude=[]))
    _save(tmp_path / "inventory.json", dict(source_commit=COMMIT))
    _save(tmp_path / "architecture.json", dict(schema=1, source_commit=COMMIT, model=model,
                                               concepts=concepts, findings=findings))
    _save(tmp_path / "group-1/ranges.json", {"a.cpp": [[0, 10]]})
    _save(tmp_path / "integration/pass-1/result-1.json", dict(ranges={"a.cpp": [[20, 30]]}, concepts=[extra]))
    _review(tmp_path / "integration/check-1", dict(model=model, concepts=concepts, findings=findings,
                                                   article=render(model, 4)))
    _review(tmp_path / "plan-1", dict(outline=outline, concepts=concepts, architecture=model))
    _save(tmp_path / "plan-1/outline.json", outline)
    (tmp_path / "outline.md").write_text(markdown(outline), encoding="utf-8")
    spec = dict(source_commit=COMMIT, goal=chapter["title"] + " " + chapter["goal"], tasks=[chapter["task"]],
                files=["a.cpp"], anchors={"a.cpp": ["run();", "run();"]}, positions={"a.cpp": [1, 21]},
                architecture=context(model, [1, 2]))
    _save(tmp_path / "chapter-01.json", spec)
    return outline, model, [spec], [dict(id=i, **fields) for i in (1, 2)]


def test_load_reviewed_plan(tmp_path, book):
    assert load_plan(tmp_path, COMMIT, CFG) == book


@pytest.mark.parametrize("change", [
    dict(source_commit="b" * 40), dict(goal="기타"), dict(tasks=["다른 과제"]), dict(architecture={}),
    dict(references=["guide.md"]), dict(anchors={"a.cpp": ["run();", "new();"]}),
    dict(positions={"a.cpp": [1, 25]}), dict(positions={"a.cpp": [21, 1]}), dict(positions={"a.cpp": [1, 1]}),
])
def test_chapter_must_match_reviewed_plan(tmp_path, book, change):
    _save(tmp_path / "chapter-01.json", {**book[2][0], **change})
    with pytest.raises(ValueError):
        load_plan(tmp_path, COMMIT, CFG)


@pytest.mark.parametrize("path", ["integration/check-2/review.json", "plan-2/review.json"])
def test_failed_latest_review_blocks_old_pass(tmp_path, book, path):
    _save(tmp_path / path, dict(issues=["재검토"], rationale="불일치"))
    with pytest.raises(ValueError, match="최종 검토"):
        load_plan(tmp_path, COMMIT, CFG)


def test_missing_chapter(tmp_path, book):
    (tmp_path / "chapter-01.json").unlink()
    with pytest.raises(ValueError, match="파일 수"):
        load_plan(tmp_path, COMMIT, CFG)
