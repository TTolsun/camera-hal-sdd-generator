"""Source-only first draft and bounded section repairs for independent trials."""
from copy import deepcopy

from . import author
from .analysis import _record, analyze


_RULES = """
한 사건을 따라가며 최초 진입과 재진입, 정상 경로와 조기 반환, 콜백과 즉시 실행,
상태 검사와 실제 동작을 구분하세요. 결론이 달라지는 경계 조건과 예외를 본문과 그림에서 대조하세요.
그림의 화살표가 조건 검사를 건너뛰지 않도록 하세요. 실제로 없는 연결이나 보장을 만들지 마세요.
한 질문과 직접 관련 없는 구현 세부는 빼세요. 근거의 조건과 반례는 유지하세요.
모든 노드는 화살표로 연결하고, 코드 식별자에도 백틱, 대괄호, 부등호, 줄바꿈을 쓰지 마세요.
"""


def first_draft(inputs, goal, generate, style, limit):
    """One author call, two independently validated structures. No reader tasks."""
    def compose(system, payload, schema):
        nonlocal draft
        result = generate(system + "\n분석을 knowledge에, 그 근거에 따른 원고를 draft에 쓰세요.\n"
                          + author.SYSTEM + "\n" + style + _RULES,
                          dict(payload, max_nodes=limit), _record(knowledge=schema, draft=author.SCHEMA))
        draft = result["draft"]
        return result["knowledge"]

    draft = None
    knowledge = analyze(inputs, goal, compose)
    return knowledge, draft


def repair(previous, knowledge, goal, feedback, generate, style, limit):
    """Replace only selected sections. Validate the complete draft again at the caller."""
    change = _record(number={"type": "integer"}, section=author._SECTION)
    system = (author.SYSTEM + "\n" + style + _RULES +
              "\n수정할 절만 changes에 반환하세요. number는 기존 절 번호로 1부터 시작합니다. "
              "각 section은 그 절을 완전히 대체합니다. 제목 형식도 확인하세요. "
              "검토 의견은 근거가 아닙니다. 수정한 내용이 다른 절의 설명과 모순되지 않게 하세요.")
    result = generate(system, dict(previous=previous, knowledge=knowledge, goal=goal,
                                   feedback=feedback, max_nodes=limit),
                      _record(title=author._TEXT, changes=author._array(change)))
    updated = deepcopy(previous)
    updated["title"] = result["title"]
    seen = set()
    for row in result["changes"]:
        number = row["number"]
        if type(number) is not int or not 1 <= number <= len(updated["sections"]) or number in seen:
            raise author.DraftError("기존 절 번호를 중복 없이 지정하세요.")
        seen.add(number)
        updated["sections"][number - 1] = row["section"]
    if updated == previous:
        raise author.DraftError("수정 요청을 반영한 절이나 제목이 없습니다.")
    return updated
