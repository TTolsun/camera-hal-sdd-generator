from hashlib import sha256
from xml.etree.ElementTree import fromstring

import pytest

from sdd.full_document import to_markdown
from sdd.process_views import render_view
from sdd.site_markdown import _render

SOURCE = '''flowchart TB
  v1["버퍼"]
  v2["반환"]
  v1 -->|"완료"| v2'''
MD = f"```mermaid\n{SOURCE}\n```"


def spec(kind):
    a = dict(refs="v1", label="버퍼", detail="소유자 확인")
    b = dict(refs="v2 v1>v2", label="반환", detail="<script> & 종료")
    rows = {
        "sequence": [{**a, "from": "left"}, {**b, "from": "right"}],
        "timeline": [dict(phase="시작", items=[a]), dict(phase="종료", items=[b])],
        "state": [dict(items=[a]), dict(items=[b])],
        "branch": [dict(items=[a]), dict(items=[b])],
        "swimlane": [dict(left=a, right=b, transfer=True)],
    }
    return dict(kind=kind, sha256=sha256(SOURCE.encode()).hexdigest(), title="반환 시점",
                summary="호출자는 <완료> 신호를 기다립니다.", note="작업이 끝나면 반환합니다.", lanes=["소유자", "작업자"], rows=rows[kind])


@pytest.mark.parametrize("kind", ["sequence", "state", "branch", "timeline", "swimlane"])
def test_reviewed_figure_roundtrip(kind):
    views = [spec(kind)]
    fragment = _render(MD, "a.md", set(), None, "", "", figure_views=views)[0]
    assert '<script>' not in fragment and '&lt;script&gt;' in fragment
    assert f'data-view="{kind}"' in fragment
    assert "&lt;완료&gt;" in fragment
    assert fragment.count('class="node"') == 2
    assert to_markdown(fragment).strip() == MD
    assert fragment == _render(MD, "a.md", set(), None, "", "", figure_views=views)[0]
    assert fromstring(render_view(SOURCE, views[0])).attrib["role"] == "img"


def test_binding_is_complete_and_source_specific():
    view = spec("sequence")
    for text in [SOURCE + '\n  v2 --> v1', SOURCE.replace('완료', '취소')]:
        with pytest.raises(ValueError, match="source changed"):
            render_view(text, view)
    for refs in ["v2", "v2 v1>v2 v1", "v2 v2>v1"]:
        view["rows"][1]["refs"] = refs
        with pytest.raises(ValueError, match="reference|exactly once"):
            render_view(SOURCE, view)
    for views in [[], [spec("state")]*2]:
        with pytest.raises(ValueError, match="figure view"):
            _render(MD, "a.md", set(), None, "", "", figure_views=views)


def test_repeated_match():
    source = SOURCE + '\n  v2 -->|"재시도"| v1'
    view = spec("branch")
    view.update(sha256=sha256(source.encode()).hexdigest())
    view["rows"][1]["items"][0].update(refs="v2 v1>v2 v2>v1", detail="성공하면 반환, 아니면 재시도")
    view["rows"][0]["loop"] = "start"
    with pytest.raises(ValueError, match="Unclosed loop"):
        render_view(source, view)
    view["rows"][1]["loop"] = "end"
    assert "재시도" in render_view(source, view)


def test_nested_retries_have_distinct_return_paths():
    source = SOURCE + '\n  v3["재시도"]\n  v4["다음 후보"]\n  v3 -->|"다시"| v2\n  v4 -->|"다음"| v1'
    view = spec("branch")
    view.update(sha256=sha256(source.encode()).hexdigest())
    for row in view["rows"]:
        row["loop"] = "start"
    for refs in ("v3 v3>v2", "v4 v4>v1"):
        view["rows"].append(dict(loop="end", items=[dict(refs=refs, label="반복", detail="다시 확인")]))
    svg = render_view(source, view)
    assert svg.index("H747V") < svg.index("H762V")
    view["rows"][2]["loop"] = "start"
    with pytest.raises(ValueError, match="Invalid loop start"):
        render_view(source, view)
