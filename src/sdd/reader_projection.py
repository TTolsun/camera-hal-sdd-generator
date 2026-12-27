"""Project selected Markdown sections and their paired illustrations into reader pages."""
from dataclasses import dataclass
import json
import re


@dataclass(frozen=True)
class Section:
    text: str
    views: list
    english: list


def split_sections(markdown, views, english):
    """Keep graphs in source order within each named block, even when blocks move."""
    result = {}
    offset = 0
    lead, *blocks = re.split(r'(?m)(?=^## )', markdown)
    for block in blocks:
        anchor = re.search(r'\{#([\w-]+)\}\s*$', block.splitlines()[0])
        if not anchor or anchor[1] in result:
            raise ValueError(f'Invalid section: {block.splitlines()[0]}')
        end = offset + len(re.findall(r'(?m)^(?:~~~|```)mermaid\s*$', block))
        result[anchor[1]] = Section(block.strip(), views[offset:end], english[offset:end])
        offset = end
    if offset != len(views) or offset != len(english):
        raise ValueError('Unpaired illustrations')
    return lead, result


def forward_page(language, target, anchors, default):
    """Keep published page and fragment links usable after a chapter merge."""
    if (language not in ('ko', 'en') or not re.fullmatch(r'[\w-]+\.html', target)
            or not all(re.fullmatch(r'[\w-]+', key)
                       for key in [default, *anchors, *anchors.values()])):
        raise ValueError('Invalid local route')
    label = '이동한 절 보기' if language == 'ko' else 'Open the relocated section'
    return (f'<!doctype html><html lang="{language}"><meta charset="utf-8">'
            f'<title>{label}</title><a href="{target}#{default}">{label}</a>'
            f'<script>const routes = new Map({json.dumps(list(anchors.items()))});'
            f'location.replace("{target}#"+(routes.get(location.hash.slice(1))||"{default}"));'
            '</script></html>')
