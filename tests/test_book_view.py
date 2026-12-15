import re

import pytest

from sdd.design_study.book_view import render


@pytest.fixture
def inputs():
    outline = dict(title="작업의 흐름", premise="요청은 어디로 갈까요?", deferred=[],
                   chapters=[dict(title=f"계획 {n}", goal=f"학습 {n}", task=f"비공개 과제 {n}",
                                  concepts=[n], requires=list(range(1, n)), transition="검토 전 주장")
                             for n in (1, 2)])
    model = dict(purpose="요청을 받아 처리합니다.", components=[
        dict(name="입력", responsibility="접수", concepts=[1]),
        dict(name="출력", responsibility="처리", concepts=[2])],
        relations=[dict(source=1, target=2, contract="작업 전달", condition="접수 성공", concepts=[1, 2])],
        gaps=[])
    articles = {2: "# 결과를 언제 받을까요?\n\n## 처리 완료\n\n결과를 반환합니다.\n",
                1: '# 어떻게 맡길까요?\n\n## 접수\n\n```mermaid\nflowchart TB\n  v1["입력"]\n'
                   '  v2["출력"]\n  v1 --> v2\n```\n\n요청을 전달합니다.\n'}
    return outline, model, articles


def test_complete_book_links_and_reviewed_text(inputs):
    book = render(*inputs, max_nodes=2)
    assert book.startswith("# 작업의 흐름\n\n요청은 어디로 갈까요?")
    assert book.count("\n# ") == 0
    assert re.findall(r'<a id="([^"]+)"></a>', book) == [
        "contents", "architecture", "chapter-01", "chapter-02"]
    assert re.findall(r'\]\(#([^)]+)\)', book) == [
        "architecture", "chapter-01", "chapter-02", "chapter-01", "chapter-02", "contents"]
    assert "### 각 구성 요소가 맡은 일" in book and "입력 → 출력" in book
    assert book.index("## 1장. 어떻게 맡길까요?") < book.index("## 2장. 결과를 언제 받을까요?")
    assert "### 처리 완료\n\n결과를 반환합니다." in book
    assert "### 접수" in book and inputs[2][1].split("## 접수")[1] in book
    assert book.count("```mermaid") == 2
    assert "비공개" not in book and "검토 전 주장" not in book
    assert render(*inputs, max_nodes=2) == book


def test_preserves_heading_like_lines_inside_long_fences(inputs):
    inputs[2][1] += "\n````text\n# example\n```\n## example\n````\n\n### 자세히\n"
    book = render(*inputs, max_nodes=2)
    assert "\n# example\n```\n## example\n````\n\n#### 자세히" in book


@pytest.mark.parametrize("keys", [(1,), (1, 2, 3), (True, 2), ("1", 2)])
def test_requires_exact_chapter_numbers(inputs, keys):
    with pytest.raises(ValueError, match="모든 장"):
        render(*inputs[:2], {n: inputs[2][1] for n in keys}, 2)


@pytest.mark.parametrize("article", ["", "제목 없음", "# 제목\n", "# 제목\n# 다른 제목",
                                     "# 제목\n```mermaid\nflowchart TB", "# 제목\n###### 너무 깊음"])
def test_rejects_broken_chapter_structure(inputs, article):
    inputs[2][1] = article
    with pytest.raises(ValueError):
        render(*inputs, max_nodes=2)


def test_detects_task_from_another_chapter(inputs):
    inputs[2][1] += "\n비공개  과제 2?\n"
    with pytest.raises(ValueError, match="독자 시험"):
        render(*inputs, max_nodes=2)


def test_checks_limits_in_both_overview_and_chapter(inputs):
    model = inputs[1]
    model["components"].append(dict(name="기록", responsibility="저장", concepts=[]))
    model["relations"].append(dict(source=2, target=3, condition="성공", contract="기록"))
    with pytest.raises(ValueError, match="노드"):
        render(*inputs, max_nodes=2)
    model["relations"].pop()
    inputs[2][1] = inputs[2][1].replace("flowchart TB", 'flowchart TB\n  v3["기록"]')
    with pytest.raises(ValueError, match="노드"):
        render(*inputs, max_nodes=2)
