"""Read review evidence declared by human-authored Markdown pages."""

import re
from pathlib import Path

import yaml
from .validation_stage import parse_yaml


GENERATION_METHODS = {
    "case-note": ("코드 발췌를 읽고 LLM이 작성한 설명", "한 답변에서 확인 순서와 본문을 구성합니다. 실행 관찰과 사람 승인은 별도입니다."),
    "source-question": ("질문과 소스 원문 보기", "동작 설명을 생성하지 않습니다. 질문과 소스 위치를 표시하며 그림 초안의 작성자와 검사 범위는 그림 아래에 따로 기록합니다."),
    "source-bound-contract": ("소스 발췌에 연결한 설계 설명",
                              "설정에 작성된 설명을 발췌 해시와 대조합니다. 해시 일치는 설명의 의미를 승인하지 않습니다."),
    "extracted-structure": ("추출 사실로 만든 구조 설명", "클래스와 관계를 facts에서 구성합니다. 실행 동작을 검증하지 않습니다."),
    "extracted-scenario": ("추출 호출로 만든 시나리오", "주요 호출과 경계를 facts에서 구성하고 전체 추적 기록을 보존합니다. 실행 순서를 추정하지 않습니다."),
    "facts-and-llm": ("추출 사실과 LLM 설명", "표·그림은 facts로 만들고 설명은 LLM이 작성합니다. 인용·문장 및 설정된 구조 검사를 적용합니다."),
    "mixed": ("소스 근거 설명과 LLM 설명의 혼합", "절마다 소스 발췌에 연결한 설명 또는 LLM 설명을 사용합니다."),
    "deterministic": ("추출 사실과 설정으로 생성", "표와 목록을 facts 또는 문서 설정에서 구성합니다. LLM을 호출하지 않습니다."),
    "manual": ("사람이 작성하는 문서", "설계 결정과 실행 관찰을 사람이 작성하고 검토합니다."),
    "dry-run": ("생성 절차 점검용 초안", "LLM을 호출하지 않은 초안입니다. 설명 품질 검사를 통과한 문서가 아닙니다."),
}


# 사이트 상단 배지에 쓰는 짧은 표현이다. 원고에 기록되는 위 문구는 바꾸지 않는다(원고 해시와 승인이 바뀐다).
READER_LABELS = {
    "case-note": "코드 발췌와 모델 설명",
    "source-question": "질문과 소스 원문",
    "source-bound-contract": "코드 발췌와 대조한 설명",
    "extracted-structure": "코드에서 추출한 구조",
    "extracted-scenario": "코드에서 추출한 호출 흐름",
    "facts-and-llm": "추출한 구조와 모델이 쓴 초안",
    "mixed": "코드 대조 설명과 모델이 쓴 초안",
    "deterministic": "코드와 설정에서 만든 목록",
    "manual": "사람이 쓴 문서",
    "dry-run": "점검용 초안",
}


def generation_method(section: dict, agent_kind: str) -> str:
    kind = section.get("kind", "prose")
    if kind == "manual":
        return "manual"
    if kind in ("index", "table"):
        return "deterministic"
    if kind == "per-scenario" and section.get("narration", "facts") == "facts":
        return "extracted-scenario"
    if kind == "per-package" and section.get("narration") == "facts":
        return "extracted-structure"
    topics = (section.get("design_topics") or []) if kind == "prose" else []
    if topics and all(topic.get('narration') == 'facts' for topic in topics):
        return "source-question"
    if topics and all("statements" in topic for topic in topics):
        return "source-bound-contract"
    if kind == "prose" and not topics and section.get("narration") == "facts":
        return "extracted-structure"
    if agent_kind == "dry-run":
        return "dry-run"
    if any("statements" in topic for topic in topics):
        return "mixed"
    return "facts-and-llm"


def generation_info(method: str) -> tuple[str, str]:
    return GENERATION_METHODS.get(method, ("생성 방식 미기록", "기존 원고에 생성 방식이 기록되지 않았습니다. 다시 생성하면 표시됩니다."))


def reader_label(method: str) -> str:
    return READER_LABELS.get(method, "작성 방식 미기록")


def manual_evidence_files(path: Path) -> list[str]:
    """manual 문서 frontmatter 의 evidence_files 목록. 없으면 빈 목록."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return []
    try:
        data = parse_yaml(m.group(1)) or {}
    except yaml.YAMLError:
        return []
    return [str(f).replace("\\", "/") for f in (data.get("evidence_files") or [])]


_FM = re.compile(r"^---\n(.*?)\n---\n", re.S)

def split_frontmatter(text: str) -> tuple[dict, str]:
    m = _FM.match(text)
    if not m:
        return {}, text
    try:
        meta = parse_yaml(m.group(1)) or {}
    except yaml.YAMLError:
        meta = {}
    return meta, text[m.end():]
