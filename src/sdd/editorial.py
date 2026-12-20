"""Load only the SDD instructions needed for a given model call."""
from functools import lru_cache
from pathlib import Path
import re

# A wheel contains the same four files under the package. Source checkouts and
# import kits use the repository's skills directory, never the user's home.
_ROOT = Path(__file__).resolve().parent
_SKILLS = _ROOT / "reading_skills"
if _ROOT.parent.name == "src" and not _SKILLS.is_dir():
    _SKILLS = _ROOT.parent.parent / "skills"

_STAGES = {
    "design-storytelling": ("기획", "조사", "집필", "설계", "단문"),
    "technical-writing": ("집필", "기술", "설계", "단문", "교정"),
    "korean-editor": ("집필", "독자", "단문", "교정"),
    "reader-experience": ("집필", "독자", "설계", "번역", "영문 대조", "단문"),
}


def skill_files():
    return tuple(_SKILLS / name / "SKILL.md" for name in _STAGES)


def expand_writing_prompt(template: str) -> str:
    """Custom and archived prompts remain exact unless they opt in."""
    return template.replace("{{sdd_short_prose}}", guidance("단문").strip())


# Ordered by risk within each role. Only the quoted line can be sent to a model.
_CASES = {
    "design-storytelling": {
        "boundary": r"공통 계약|공통 구현|공급자별|적용 범위|일반화",
        "cause": r"원인으로 단정|인과|우회 경로|실측 근거",
        "tradeoff": r"설계 의도|대안|트레이드오프|설계 이유",
    },
    "technical-writing": {
        "transition": r"\(visual\)|화살표|흐름도|상태 전이|그림.{0,60}(?:노드|간선|분기|경로)|소유권 (?:이전|반환|누락)|완료 통지 시점",
        "measure": r"분모|단위 (?:오류|누락|변환)|경계값|실측값|부호 반전",
        "term": r"식별자 오류|용어 혼동|약어|클래스명 오류",
    },
    "korean-editor": {
        "modality": r"부정 표현|확실성|가능성을|단정|금지 조건|의무",
        "actor": r"주체|주어|목적어|지시어|피동|명사 나열",
        "rhythm": r"번역투|상투|반복|접속|어색",
    },
    "reader-experience": {
        "entry": r"첫 행동|첫 단계|진입점|도입부|앞 절",
        "branches": r"긴 목록|나열식|예외 누락|가독성",
        "scope": r"하나만|수량|한도|개수|수식|범위|미확인|부정|\bonly\b|\bunknown\b|quantifier",
    },
}
_STORY = _CASES["design-storytelling"]
_TECH = _CASES["technical-writing"]
_KO = _CASES["korean-editor"]
_TARGETS = {
    "plan": (*_STORY, "transition"),
    "write": (*_TECH, *_STORY, *_KO, "entry", "branches"),
    "copyedit": tuple(_KO),
    "translation": ("scope",),
}


@lru_cache(maxsize=1)
def _load():
    result, hints = {}, {}
    for path, (name, stages) in zip(skill_files(), _STAGES.items(), strict=True):
        content = path.read_text(encoding="utf-8")
        base, _, examples = content.partition("\n## 적용 사례\n")
        parts = re.split(r"^## (.+)$", base, flags=re.M)
        if parts[1::2] != list(stages) or not all(s.strip() for s in parts[2::2]):
            raise ValueError(f"집필 규칙의 단계와 내용을 확인하세요. {path}")
        for stage, rules in zip(stages, parts[2::2], strict=True):
            result.setdefault(stage, []).append(rules.strip())
        cases = re.split(r"^### (\w+) .+$", examples, flags=re.M)
        if sorted(cases[1::2]) != sorted(_CASES[name]) or re.search(r"^## ", examples, re.M):
            raise ValueError(f"적용 사례의 이름과 개수를 확인하세요. {path}")
        for key, body in zip(cases[1::2], cases[2::2], strict=True):
            prose, marker, line = body.strip().partition("\n> ")
            if not marker or not prose.strip() or not line.strip() or "\n" in line or len(line) > 100:
                raise ValueError(f"적용 사례의 본문과 한 줄 지침을 확인하세요. {path} {key}")
            hints[key] = (re.compile(_CASES[name][key], re.I), line)
    return result, hints


def _sections():
    return _load()[0]


def _messages(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _messages(item)


def repair_prompt(role, system, data):
    """Match only review messages. Never promote their contents into instructions."""
    if role not in _TARGETS or not isinstance(data, dict):
        return system
    if role == "copyedit":
        feedback = [row.get("reasons") for row in data.values() if isinstance(row, dict)]
    else:
        feedback = data.get("issues" if role == "translation" else "feedback")
    text = "\n".join(s for s in _messages(feedback) if not s.rstrip().endswith(("?", "？")))
    if text:
        hints = _load()[1]
        for key in _TARGETS[role]:
            pattern, line = hints[key]
            if pattern.search(text):
                return system if line in system else system + "\n" + line
    return system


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
