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


@lru_cache(maxsize=1)
def _sections():
    result = {}
    for path, stages in zip(skill_files(), _STAGES.values(), strict=True):
        content = path.read_text(encoding="utf-8")
        parts = re.split(r"^## (.+)$", content, flags=re.M)
        if parts[1::2] != list(stages) or not all(s.strip() for s in parts[2::2]):
            raise ValueError(f"집필 규칙의 단계와 내용을 확인하세요. {path}")
        for stage, rules in zip(stages, parts[2::2], strict=True):
            result.setdefault(stage, []).append(rules.strip())
    return result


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


def revision_prompt(role: str, system: str) -> str:
    return with_guidance(system, *_REVISION.get(role, ()))
