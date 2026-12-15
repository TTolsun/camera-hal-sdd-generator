"""Reader view and chapter-scoped writing context for the architecture model."""
from .author import _figure, _plain


VISUAL_REASON = (
    "근거가 있는 관계만 그림에 표시하고 번호로 조건 표와 연결합니다. "
    "관계가 확인되지 않은 구성 요소는 역할 표에서만 다룹니다. "
    "열린 질문은 확인할 이유와 짝지어 읽으면 충분해 별도 그림을 생략합니다."
)


def _table(headers, rows):
    def row(values):
        return "| " + " | ".join(_plain(value).replace("&", "&amp;").replace("|", "&#124;")
                                 for value in values) + " |"

    return "\n".join([row(headers), row(["---"] * len(headers)), *(row(values) for values in rows)])


def _pair(relation, names):
    pair = relation["source"], relation["target"]
    if pair[0] == pair[1] or any(type(i) is not int or i not in names for i in pair):
        raise ValueError("관계의 양 끝에 서로 다른 구성 요소를 지정하세요.")
    return pair


def render(model: dict, max_nodes: int) -> str:
    """Number contracts across the diagram and table, without implying execution order."""
    if type(max_nodes) is not int or max_nodes < 2:
        raise ValueError("설계 그림의 노드 한도는 2 이상의 정수여야 합니다.")
    components = model["components"]
    names = {i: _plain(c["name"]) for i, c in enumerate(components, 1)}
    if not names or len(names) != len(set(names.values())):
        raise ValueError("서로 구분되는 구성 요소가 필요합니다.")
    blocks = ["# 시스템은 어떻게 일을 나눌까요?", _plain(model["purpose"])]
    positions, edges, contracts = {}, [], []
    for i, relation in enumerate(model["relations"], 1):
        source, target = _pair(relation, names)
        for node in (source, target):
            positions.setdefault(node, len(positions) + 1)
        action = _plain(relation["contract"])
        label = f"{i}. {action}" if len(action) <= 20 else f"관계 {i}"
        edges.append(dict(start=positions[source], end=positions[target], label=label))
        contracts.append((str(i), f"{names[source]} → {names[target]}", relation["condition"], action))
    if edges:
        diagram = _figure(dict(nodes=[names[i] for i in positions], edges=edges), max_nodes)
        blocks.extend(["화살표는 확인한 관계를 보여 줍니다. 각 번호는 표에서 조건을 찾을 때 씁니다. "
                       "실행 순서는 이 그림만으로 알 수 없습니다.",
                       diagram, _table(("번호", "관계", "적용 조건", "동작"), contracts)])
    roles = [(c["name"], c["responsibility"]) for c in components]
    blocks.extend(["## 각 구성 요소가 맡은 일", _table(("구성 요소", "책임"), roles)])
    if model["gaps"]:
        questions = [(g["question"], g["reason"]) for g in model["gaps"]]
        blocks.extend(["## 더 확인할 질문", _table(("질문", "확인이 필요한 이유"), questions)])
    return "\n\n".join(blocks) + "\n"


def context(model: dict, concept_ids: list[int]) -> dict:
    """Select related concepts, plus both ends of each included relationship."""
    if not concept_ids or any(type(i) is not int or i < 1 for i in concept_ids):
        raise ValueError("장에 배정한 개념 번호를 확인하세요.")
    selected = set(concept_ids)
    names = {i: c["name"] for i, c in enumerate(model["components"], 1)}
    endpoints = set()
    relations = []
    for r in model["relations"]:
        if selected.isdisjoint(r["concepts"]):
            continue
        endpoints.update(_pair(r, names))
        relations.append(dict(source=names[r["source"]], target=names[r["target"]],
                              condition=r["condition"], contract=r["contract"]))
    components = [dict(name=c["name"], responsibility=c["responsibility"])
                  for i, c in enumerate(model["components"], 1)
                  if i in endpoints or not selected.isdisjoint(c["concepts"])]
    gaps = [dict(question=g["question"], reason=g["reason"])
            for g in model["gaps"] if not selected.isdisjoint(g["concepts"])]
    return dict(purpose=model["purpose"], components=components, relations=relations, gaps=gaps)
