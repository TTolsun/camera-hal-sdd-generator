"""Prepare readable review copies. Preserve code, figures and substantive text."""
import re

_IDENT = re.compile(
    r"\b(?:[A-Za-z_]\w*(?:::\w+)+|[a-z]+[A-Z]\w*|[A-Z][a-z]+\w*[A-Z]\w*|"
    r"[a-z]\w*_\w*|[A-Za-z_]\w*(?=\(\)))\b(?:\(\))?", re.ASCII)

READER_TASKS = dict(customer="이 조건에서 사용자가 기대할 결과와 지원이 달라지는 경계는 무엇인가?",
                    developer="기대와 다르면 어떤 동작을 먼저 관찰하고 어디에서 확인할 수 있는가?")


def reader_probe(lead):
    """Keep technical details in the article. Mask them in a separate reading exercise."""
    names = list(dict.fromkeys(_IDENT.findall(lead)))
    aliases = {name: f"〈{i}〉" for i, name in enumerate(names, 1)}
    masked = _IDENT.sub(lambda m: aliases[m[0]], lead)
    return dict(masked=masked, identifiers=names)


_LIMIT = re.compile(r"발췌|제공된 (?:소스|자료|원문)|이 자료에서")
_TRANSITION = re.compile(r"하지만|반면|따라서|다만|그런데|이때|예를|만약|이 경우|또한|실제로|반대로")


def paragraphs(line):
    """Separate Korean prose at sentence boundaries without breaking markup."""
    if (len(line) < 400 or not re.match(r"^[가-힣A-Za-z]", line)
            or any(c in line for c in r"[]<>*_\\|~" + chr(96))):
        return line
    sentences = re.split(r"(?<=[다요][.!?]) (?=\S)", line)
    blocks = []
    for sentence in sentences:
        if (not blocks or len(blocks[-1]) + len(sentence) >= 399
                or len(blocks[-1]) >= 125 and _TRANSITION.match(sentence)):
            blocks.append(sentence)
        else:
            blocks[-1] += " " + sentence
    return "\n\n".join(blocks)


def prepare(text):
    lines = text.split("\n")
    fence = None
    notes = {}
    heading = ""
    first = True
    for i, line in enumerate(lines):
        if line.startswith("## ") and not fence:
            heading, first = line[3:], True
        if fence:
            if fence.fullmatch(line):
                fence = None
            continue
        if marker := re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            run = marker[1]
            fence = re.compile(r" {0,3}" + run + run[0] + r"*[ \t]*")
            continue
        if not heading or not line.strip() or line.startswith(("#", "|", "-", " ")):
            continue
        warnings = []
        if first and len(reader_probe(line)["identifiers"]) >= 2:
            warnings.append("코드 이름 없이 먼저 독자에게 미치는 결과를 설명할 수 있는지 확인")
        if _LIMIT.search(line):
            warnings.append("조사 과정과 실제 지원 제약 구분")
        if len(line) >= 400:
            warnings.append("조건·사례·실패 결과를 의미 단위로 분리")
        if warnings:
            notes.setdefault(heading, []).extend(warnings)
        first = False
        if not lines[i - 1].strip() and (i + 1 == len(lines) or not lines[i + 1].strip()):
            lines[i] = paragraphs(line)
    return "\n".join(lines), notes
