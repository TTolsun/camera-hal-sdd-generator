"""Literal text in quoted Mermaid flowchart labels, separate from HTML escaping."""
import html

_ENTITIES = {char:'#'+str(ord(char))+';' for char in '&"\'<>#\\|`*_~[]()!='}


def review_hint(article):
    """Explain only the renderer escapes actually used, leaving the evidence intact."""
    if "```mermaid" not in article:
        return ""
    pairs = [f"{entity} → {char}" for char, entity in _ENTITIES.items() if entity in article]
    if not pairs:
        return ""
    return ("\nMermaid 그림의 따옴표 안에서 다음 표기는 화면에 오른쪽 문자로 표시됩니다. "
            "표시된 문자를 기준으로 식별자와 의미를 검토하세요. " + ", ".join(pairs))


def label(value):
    # Mermaid uses #number; (without &) inside its grammar. HTML escaping is
    # applied separately when the complete source is placed in a <pre>.
    return ''.join(_ENTITIES.get(char, char) for char in value)


def wrapped_html_label(value):
    """Convert escaped wrapper output, preserving only its generated breaks."""
    return '<br/>'.join(label(html.unescape(part)) for part in value.split('<br/>'))
