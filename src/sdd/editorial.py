"""Load only the SDD instructions needed for a given model call."""
from functools import lru_cache
from pathlib import Path
import re

# A wheel contains the same four skill bundles under the package. Source checkouts and
# import kits use the repository's skills directory, never the user's home.
_ROOT = Path(__file__).resolve().parent
_SKILLS = _ROOT / "reading_skills"
if _ROOT.parent.name == "src" and not _SKILLS.is_dir():
    _SKILLS = _ROOT.parent.parent / "skills"

_STAGES = {
    "design-storytelling": ("기획", "조사", "진입점", "집필", "설계", "단문"),
    "technical-writing": ("진입점", "집필", "기술", "설계", "단문", "교정"),
    "korean-editor": ("진입점", "집필", "독자", "단문", "교정"),
    "reader-experience": ("그림", "진입점", "집필", "독자", "설계", "번역", "영문 대조", "단문"),
}


def _bundle(name):
    return _SKILLS / name / "SKILL.md", _SKILLS / name / "references/cases.md"


def skill_files():
    return tuple(path for name in _STAGES for path in _bundle(name))


READER_GOALS = {
    "value": "익숙한 장면에서 제품이 어떤 어려움을 덜고 고객사에 무엇이 남는가?",
    "structure": "전체 구조에서 누가 무엇을 맡고 누구에게 넘기는가?",
    "frame": "같은 한 프레임의 요청·버퍼가 어떻게 처리되고 결과가 앱에 돌아와 재사용되거나 반환되는가?",
    "design": "어떤 문제를 책임 분담으로 풀며 효과와 한계는 무엇인가?",
    "newcomer": "한국인 신입이 용어의 역할을 우리말로 이해하고 다음 코드나 행동을 찾는가?",
}

READING_FLOW = (
    "점검은 선행 조건과 분기별 첫 행동을 구분합니다. 독립된 점검에 근거 없는 순서를 붙이지 않습니다. "
    "처음 쓰는 개념은 역할을 짚고 사례를 설명합니다. 그림 앞 등 이웃 문단의 같은 판단만 합칩니다. "
    "각 장을 따로 읽거나 그림을 해석할 때 필요한 정의·전제·분기·안전·중단·복구 조건은 반복해도 남깁니다."
)

FLOW_REVIEW = (
    "같은 상황에 첫 점검이 충돌하는지, 역할 설명이 사례보다 늦어 독자가 되짚었는지, "
    "그림 앞 등 이웃 문단이 조건을 더하지 않고 같은 판단을 반복하는지 원문과 대조하세요. "
    "서로 다른 분기의 첫 단계, 장마다 필요한 정의와 안전 조건, 그림 해석에 필요한 요약은 중복이 아닙니다. "
    "그림끼리 겹치거나 멀리 떨어진 절의 유사점은 이웃 문단 중복으로 보지 마세요. "
    "되짚었다는 이유만으로 실패 처리하지 마세요. 과업에 지장이 없는 표현과 반복은 wording 또는 repetition, "
    "실제로 판단을 못 하면 blocked_task, 동작 순서가 틀리면 false_behavior로 기록하세요."
)

READER_RULES = (
    "한국인 신입에게 용어를 풀고 제품이 덜어 주는 일, 전체 구조, 한 프레임의 인계, 설계 효과와 한계 중 "
    "이 장의 과업에 답하세요. 의도는 근거로만 쓰고 성공 범위와 실패 상태를 구분하세요. 중복은 합치고 군말은 빼세요. "
    "대표 흐름은 결과를 받는 쪽의 첫 함수와 다음 행동까지 잇습니다. 담당자가 바뀌면 무엇을 넘기며 "
    "그 경계가 어떤 문제를 푸는지 근거로 설명합니다. 장 수나 분량에 맞추려고 필수 연결을 생략하지 마세요. "
    + READING_FLOW
)


def expand_writing_prompt(template: str) -> str:
    """Custom and archived prompts remain exact unless they opt in."""
    return (template.replace("{{sdd_short_prose}}", guidance("단문").strip())
            .replace("{{sdd_reader_tasks}}", READER_RULES))


# Only the two marked lines (example and rule) are executable.
_CASES = {
    "design-storytelling": {
        "purpose": r"제목과 (?:본문|도입)|장의 (?:취지|목적|범위)|도입부 맥락|주제 이탈",
        "impact": r"선택 필드|이전 호출|버전 호환|기본값 변경",
        "boundary": r"공통 계약|공통 구현|적용 범위|일반화",
        "cause": r"원인으로 단정|(?<![가-힣])인과(?:관계| 방향|가|를|성|$|\s)|우회 경로|실측 근거",
        "tradeoff": r"설계 의도|대안|트레이드오프|설계 이유",
    },
    "technical-writing": {
        "race": r"경합|등록 해제|재진입|취소와 완료|동기화 근거",
        "transition": r"\(visual\)|화살표|흐름도|상태 전이|그림.{0,60}(?:노드|간선|분기|경로)|소유권 (?:이전|반환|누락)|완료 통지 시점",
        "measure": r"분모|단위 (?:오류|누락|변환)|경계값|실측값|부호 반전",
        "term": r"식별자 오류|용어 혼동|약어|클래스명 오류",
    },
    "korean-editor": {
        "qualifier": r"한정 표현|보조사|조사 누락|조건절",
        "modality": r"부정 표현|확실성|가능성을|단정(?!하지 않|할 수 없)|금지 조건|의무",
        "actor": r"주체|주어|목적어|지시어|피동|명사 나열",
        "rhythm": r"번역투|상투|반복|접속|어색",
    },
    "reader-experience": {
        "navigation": r"중간 진입|장 사이|다른 장|앞 장에만",
        "entry": r"첫 행동|첫 단계|진입점|도입부",
        "branches": r"긴 목록|나열식|예외 누락|가독성",
        "scope": r"하나만|수량|한도|개수|수식|범위|미확인|부정|\b(?:only|unknown|negation|negative|quantifier|unconfirmed|exact count)\b",
    },
}
_STORY = _CASES["design-storytelling"]
_TECH = _CASES["technical-writing"]
_KO = _CASES["korean-editor"]
_TARGETS = {
    "plan": (*_STORY, "transition"),
    "write": (*_TECH, *_STORY, *_KO, "entry", "branches", "navigation"),
    "copyedit": tuple(_KO),
    "translation": ("scope",),
}


def _read_rules():
    result, hints = {}, {}
    for name, stages in _STAGES.items():
        path, reference = _bundle(name)
        content = path.read_text(encoding="utf-8")
        parts = re.split(r"^## (.+)$", content, flags=re.M)
        if parts[1::2] != list(stages) or not all(s.strip() for s in parts[2::2]):
            raise ValueError(f"집필 규칙의 단계와 내용을 확인하세요. {path}")
        for stage, rules in zip(stages, parts[2::2], strict=True):
            result.setdefault(stage, []).append(rules.strip())
        examples = reference.read_text(encoding="utf-8")
        cases = re.split(r"^### (\w+) .+$", examples, flags=re.M)
        if sorted(cases[1::2]) != sorted(_CASES[name]) or re.search(r"^## ", examples, re.M):
            raise ValueError(f"적용 사례의 이름과 개수를 확인하세요. {reference}")
        for key, body in zip(cases[1::2], cases[2::2], strict=True):
            parts = body.strip().split("\n> ")
            if len(parts) != 3 or not parts[0].strip():
                raise ValueError(f"적용 사례의 본문과 예시, 지침을 확인하세요. {reference} {key}")
            _, example, line = parts
            if ("\n" in example + line or not line.strip() or len(line) > 100 or len(example) > 72
                    or example.count(" → ") != 1 or not all(x.strip() for x in example.split(" → "))):
                raise ValueError(f"적용 사례의 전후 예시와 지침을 확인하세요. {reference} {key}")
            hints[key] = (re.compile(_CASES[name][key], re.I), line, example)
    return result, hints


_load = lru_cache(maxsize=1)(_read_rules)


def policy_inputs():
    """Fingerprint executable rules, not reference prose, descriptions or attribution."""
    stages, hints = _read_rules()
    return stages, {key: (line, example) for key, (_, line, example) in hints.items()}


def _sections():
    return _load()[0]


def _messages(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _messages(item)


# Split at sentence boundaries, not decimal points or identifier punctuation.
_BREAK = re.compile(r"[\r\n]+|(?<=[.!?。？])\s+|,\s+(?=다만|하지만|그러나)")
_AFFIRMED = re.compile(
    r"(?:(?<!안 )맞습니다|맞지만|(?<!부)정확합니다|문제없|문제가 없|오류가 없|혼동은 없|유지하세요|"
    r"\bis correct\b|\bno issues?\b)", re.I)
_DEFECT = re.compile(r"누락|빠졌|틀렸|잘못|수정|보완|고치|복원|오류|빠진|틀린|추가하|반영하|missing|incorrect|restore", re.I)


def repair_keys(role, data):
    """One hint per distinct finding, at most two. Keep the feedback itself intact."""
    if role not in _TARGETS or not isinstance(data, dict):
        return ()
    if role == "copyedit":
        feedback = [row.get("reasons") for row in data.values() if isinstance(row, dict)]
    else:
        feedback = data.get("issues" if role == "translation" else "feedback")
        if role == "write" and not feedback:
            feedback = data.get("edits")
    hints = _load()[1]
    found = {}
    for message in _messages(feedback):
        for clause in _BREAK.split(message):
            clause = clause.strip()
            if not clause or (clause.endswith(("?", "？")) and not _DEFECT.search(clause)):
                continue
            praise = _AFFIRMED.search(clause)
            if praise:
                clause = clause[praise.end():]
            for rank, key in enumerate(_TARGETS[role]):
                if hints[key][0].search(clause):
                    priority = (not _DEFECT.search(clause), rank)
                    found[key] = min(priority, found.get(key, priority))
                    break
    ordered = sorted(found, key=found.get)
    # Do not double the prompt for a second passing mention.
    return tuple(k for i, k in enumerate(ordered[:2]) if i == 0 or not found[k][0])


# Only an explicit writing goal can select a first-draft example. Never search
# the source bundle, prior manuscript, Wiki or a blind reader's answer.
_TOPICS = {
    "race": r"경합|재진입|동시성|등록 해제|\brace condition\b",
    "tradeoff": r"설계 (?:이유|선택)|대안|먼저 끝|순서 보장|trade.?off",
    "impact": r"하위 호환|버전 호환|선택 필드|optional field",
    "transition": r"소유권|반납|회수|재사용|보유|자원 수명|버퍼 반환|취소|ownership|cancell?ation",
    "boundary": r"공급자|지원 범위|후보 선택|협상|구현별|크기 조정|compatibility",
    "measure": r"비율|분모|측정|실패율|처리량|경계값|throughput",
    "branches": r"실패|오류|재시도|타임아웃|timeout|retry|failure",
    "navigation": r"아키텍처|도입|구조|architecture",
    "purpose": r"책임 분담|역할 분담|사용권 획득",
    "entry": r"첫 실행|시작하기|진입점|getting started",
}


def _example(key):
    label = "Fictional example only. " if key == "scope" else "표현 예시(가상, 사실 인용 금지) "
    return label + _load()[1][key][2]


def writing_prompt(system, goal, feedback=None):
    if feedback:
        return repair_prompt("write", system, {"feedback": feedback})
    if isinstance(goal, str) and goal.strip():
        goal = goal.strip().splitlines()[0]
        for key, pattern in _TOPICS.items():
            if re.search(pattern, goal, re.I):
                example = _example(key)
                if example not in system:
                    return system + "\n" + example
                break
    return system


def repair_prompt(role, system, data):
    """Keep the two most relevant rules and illustrate only the first."""
    keys = repair_keys(role, data)
    for key in keys:
        line = _load()[1][key][1]
        if line not in system:
            system += "\n" + line
    if keys and role in ("write", "copyedit", "translation"):
        example = _example(keys[0])
        if example not in system:
            system += "\n" + example
    return system


def is_example(line):
    return " → " in line and any(line == _example(key) for key in _load()[1])


def guidance(stage: str) -> str:
    return "\n" + "\n".join(_sections()[stage])


def with_guidance(system: str, *stages: str) -> str:
    """Keep field/schema instructions local and add each editorial rule once."""
    for stage in stages:
        for rule in _sections()[stage]:
            if rule not in system:
                system += "\n" + rule
    return system


_REVISION = {"copyedit": ("교정",), "plan": ("기획", "조사"), "write": ("집필",), "graph-check": ("기술",),
             "scope": ("기술",), "design": ("설계",)}


def revision_prompt(role: str, system: str, data=None) -> str:
    return repair_prompt(role, with_guidance(system, *_REVISION.get(role, ())), data)
