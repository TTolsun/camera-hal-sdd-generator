"""Source-independent retention and branch checks for a chapter revision."""
import re

from .author import _object, _TEXT

_LIMIT = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:ms|µs|us|ns|Hz|MB|GB|KiB|MiB|%|초|분|개|회|장|배)?(?![a-zA-Z0-9_])")
_CONDITION = re.compile(r"이후|이전|전까지|경우에만|때만|한 뒤|한 후|등록.{0,18}뒤|실패|거부|반환할 때|해제될 때|소유권|경우에는|-[A-Z]{2,}|\b(?:only if|until|before|after)\b", re.I)


def check_copyedit(before, after):
    # A confirmed source correction must go through the evidence path.
    if _LIMIT.findall(before) != _LIMIT.findall(after):
        raise ValueError("표현 교정 중 수치 또는 단위 변경")


def _prose(draft):
    for i, row in enumerate(draft["sections"], 1):
        if i == 1 and draft.get("opening"):
            yield i, draft["opening"]
        yield i, row["lead"] + " " + row["explanation"]


def contract(original, revised=None):
    """Keep conditional statements in the prior prose, once per chapter."""
    retained = set()
    if revised:
        for _, text in _prose(revised):
            retained.update(re.split(r"(?<=[.!?])\s+", text))
    conditions = {}
    for i, text in _prose(original):
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if sentence not in retained and (_LIMIT.search(sentence) or _CONDITION.search(sentence)):
                conditions.setdefault(sentence, i)
    return {str(j): [i, s] for j, (s, i) in enumerate(conditions.items(), 1)}


def schema(conditions, draft):
    # Each edge is accounted for, in the exact order in the rendered diagram.
    branch = {"type": "string", "enum": ["consistent", "conflict", "unsupported"]}
    return dict(
        retention=_object(**{k: _object(quote=_TEXT, problem=_TEXT) for k in conditions}),
        branches=_object(**{str(i): dict(type="array", items=branch,
                                        minItems=len(row["edges"]), maxItems=len(row["edges"]))
                            for i, row in enumerate(draft["sections"], 1)}))


def problems(conditions, draft, result):
    prose = [text for _, text in _prose(draft)]
    for key, (section, sentence) in conditions.items():
        item = result["retention"][key]
        quote, problem = item["quote"].strip(), item["problem"].strip()
        matches = quote and any(quote in p for p in prose)
        missing = set(_LIMIT.findall(sentence)) - set(_LIMIT.findall(quote))
        if problem or not matches or missing:
            reason = problem or ("수치 확인 필요 " + ", ".join(sorted(missing)) if missing else "본문 인용 누락")
            yield dict(section=section, change_graph=False, reason=f"{reason} · {sentence}")
    for key, edges in result["branches"].items():
        for n, state in enumerate(edges, 1):
            if state != "consistent":
                yield dict(section=int(key), change_graph=state == "conflict",
                           reason=f"그림의 {n}번째 화살표와 본문의 조건·결과를 대조하세요. {state}")
