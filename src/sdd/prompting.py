"""Prompt policy independent of generation orchestration."""
import re
from .config import Config
from .editorial import expand_writing_prompt, guidance

_YAML_FRONTMATTER = re.compile(r"^---\n.*?\n---\n", re.S)

ENGLISH_TRANSLATION_STYLE = guidance("번역")

def style_rules(readme_text: str) -> str:
    """style/README.md 에서 번호 붙은 규칙만 뽑는다.

    README 전체(출처 링크, brief.mjs 설명)를 넣으면 소형 모델이 그 문서를 그대로 되풀이하는 일이 있었다.
    번호 붙은 집필 규칙만 넣어 출처 설명의 재출력을 피하고 프롬프트를 짧게 유지한다."""
    rules = [l.strip() for l in readme_text.splitlines() if re.match(r"^\s*\d+\.\s", l)]
    return "개발자 가이드 집필 규칙:\n" + "\n".join(rules) if rules else readme_text.strip()

def compose_system_prompt(cfg: Config, *, structured: bool = False) -> str:
    """Use compact document rules by default. Never import chat persistence instructions."""
    prompt = cfg.prompts_dir / "system.md"
    if structured and (cfg.prompts_dir / "design-system.md").exists():
        prompt = cfg.prompts_dir / "design-system.md"
    parts = [expand_writing_prompt(prompt.read_text(encoding="utf-8").strip())]
    readme = cfg.style_dir / "README.md"
    if readme.exists():
        parts.append(style_rules(readme.read_text(encoding="utf-8")))
    if cfg.agent.full_style_guides:
        p = cfg.style_dir / "fluent-korean.md"
        if p.exists():
            prose = p.read_text(encoding="utf-8").partition("## 추가 사항")[0]
            parts.append(_YAML_FRONTMATTER.sub("", prose, count=1).strip())
    from .terminology import instruction
    return "\n\n---\n\n".join(parts) + instruction(cfg)
