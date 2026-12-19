"""Assemble reviewed Markdown without exposing the editorial plan."""
import re

from . import architecture_view
from .author import _plain
from .outline import _key, _validate


def _section(article, max_nodes):
    """Nest a standalone article under the book title, leaving fences intact."""
    if not isinstance(article, str) or not article.startswith("# "):
        raise ValueError("원고 첫 줄에 제목이 필요합니다.")
    first, _, body = article.partition("\n")
    title = _plain(first[2:].strip())
    if not body.strip():
        raise ValueError("제목에 이어 원고 본문이 필요합니다.")
    lines = body.strip("\n").split("\n")
    fence = None
    for i, line in enumerate(lines):
        if fence:
            if fence.fullmatch(line):
                fence = None
            elif mermaid and re.match(r'^\s*v\d+\["', line):
                nodes += 1
                if nodes > max_nodes:
                    raise ValueError(f"그림의 노드는 {max_nodes}개 이하여야 합니다.")
            continue
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)", line)
        if marker:
            run, info = marker.groups()
            fence = re.compile(r" {0,3}" + run + run[0] + r"*\s*")
            mermaid, nodes = info.strip() == "mermaid", 0
        elif heading := re.match(r"^ {0,3}(#{1,6})(?:\s|$)", line):
            if len(heading[1]) in (1, 6):
                raise ValueError("원고의 제목 단계를 확인하세요.")
            lines[i] = "#" + line.lstrip()
    if fence:
        raise ValueError("원고의 코드 블록이 닫히지 않았습니다.")
    return title, "\n".join(lines)


def render(outline, model, articles: dict[int, str], max_nodes: int, *, archived_numbers=False) -> str:
    """Build one complete book. Only reviewed headings supply chapter transitions."""
    _validate(outline)
    chapters = outline["chapters"]
    numbers = range(1, len(chapters) + 1)
    if (not isinstance(articles, dict) or any(type(n) is not int for n in articles)
            or set(articles) != set(numbers)):
        raise ValueError("목차의 모든 장에 번호가 일치하는 원고가 필요합니다.")

    overview = architecture_view.render(model, max_nodes)
    sections = [("architecture", *_section(overview, max_nodes))]
    for n in numbers:
        title, body = _section(articles[n], max_nodes)
        sections.append((f"chapter-{n:02}", f"{n}장. {title}" if archived_numbers else title, body))

    links = [f"[{title}](#{anchor})" for anchor, title, _ in sections]
    blocks = ["# " + _plain(outline["title"]), _plain(outline["premise"]),
              '<a id="contents"></a>', "## 목차", "\n".join("- " + link for link in links)]
    for i, (anchor, title, body) in enumerate(sections):
        blocks.extend([f'<a id="{anchor}"></a>', "## " + title, body])
        if i + 1 < len(links):
            blocks.append("다음 장으로 → " + links[i + 1])
        else:
            blocks.append("[목차로 돌아가기](#contents)")
    book = "\n\n".join(blocks) + "\n"
    visible = _key(book)
    if any(_key(c["task"]) in visible for c in chapters):
        raise ValueError("설계서에 독자 시험 과제를 노출할 수 없습니다.")
    return book
