"""Static process diagrams keep the exact editable source for export."""
import xml.etree.ElementTree as ET

import pytest

from sdd.full_document import to_markdown
from sdd.process_svg import process_svg
from sdd.site_markdown import _render

FLOW = """flowchart TB
  v1["요청#95;ID"]
  v2["대기<br/>해제"]
  v3["#60;script#62;"]
  v1 -->|"완료"| v2
  v1 -->|"거부"| v3"""


def test_static_drawing_roundtrip():
    expected = f"```mermaid\n{FLOW}\n```"
    fragment = _render(expected, "test.md", set(), None, "", "")[0]
    assert 'class="sdd-process"' in fragment and "<script>" not in fragment
    assert "요청_ID" in fragment and "&lt;script&gt;" in fragment
    assert to_markdown(fragment).strip() == expected
    svg = ET.fromstring(process_svg(FLOW))
    assert len(svg.findall('.//*[@class="node"]')) == 3
    assert len(svg.findall('.//{*}path')) == 2


def test_short_strip():
    svg = ET.fromstring(process_svg(FLOW.replace('v1 -->|"거부"', 'v2 -->|"거부"')))
    assert len({n.get("y") for n in svg.findall('.//{*}rect')}) == 1


@pytest.mark.parametrize("extra", ['  v2 --> v1', '  v2 --> v3', '  v2 --> v4',
                                   '  v1["again"]', '  click v1 "url"'])
def test_unsupported_graph_keeps_all_source(extra):
    assert not process_svg(FLOW + "\n" + extra)
