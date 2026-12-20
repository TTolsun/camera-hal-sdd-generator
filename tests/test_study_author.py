import pytest

from sdd.design_study.author import markdown, write


@pytest.fixture
def draft():
    return dict(title="어떤 결과를 쓸 수 있을까?", plan="검토 전용 메모", sections=[
        dict(heading="완료와 성공", lead="알림이 와도 상태를 확인하세요.", findings=[1],
             nodes=["완료 알림", "결과 확인"], edges=[dict(start=1, end=2, label='상태가 "성공"')],
             visual_reason="경계 표시", explanation="취소된 요청은 제외하세요.")])


def test_reader_view_and_revision(draft):
    def ask(system, payload, schema):
        assert "집필 정책" in system and payload["feedback"] == "조건 추가"
        assert payload["goal"] == "연동" and payload["max_nodes"] == 2
        return draft
    article = markdown(write({"findings": [{}]}, "연동", ask, feedback="조건 추가",
                             style="집필 정책", max_nodes=2))
    assert "검토 전용" not in article and "경계 표시" not in article
    assert article.index("알림이 와도") < article.index("```mermaid") < article.index("취소된")
    assert 'v1 -->|"상태가 #34;성공#34;"| v2' in article


@pytest.mark.parametrize("update", [
    {"lead": "main.cpp:120"}, {"title": "unknown field"}, {"lead": "<script>"},
    {"explanation": "문장\n## 새 제목"}, {"visual_reason": " "}, {"findings": [0]},
    {"findings": [2]}, {"nodes": ["A", "B", "C"]}, {"nodes": ["A", "A"]},
    {"nodes": [], "edges": []}, {"edges": []}, {"edges": [dict(start=1, end=3, label="실패")]},
])
def test_invalid_author_output_fails_closed(draft, update):
    draft["sections"][0].update(update)
    with pytest.raises(ValueError):
        write({"findings": [{}]}, "연동", lambda *_: draft, max_nodes=2)


def test_render_preserves_lower_configured_limit(draft):
    section = draft["sections"][0]
    section["nodes"].append("반환")
    section["edges"].append(dict(start=2, end=3, label="처리 완료"))
    assert "반환" in markdown(draft)
    with pytest.raises(ValueError, match="2개 이하"):
        markdown(draft, max_nodes=2)


def test_cpp_member_access_is_literal_in_body_and_escaped_in_diagram(draft):
    draft["sections"][0].update(lead="camera3Device()->common 주소를 전달합니다.",
                                nodes=["입력", "request->status"])
    result = markdown(draft)
    assert "camera3Device()->common" in result
    assert "request-#62;status" in result


@pytest.mark.parametrize("bad", ["<b>n->id</b>", "n->id > x", "> quote", "x-><script>", "n->id\n# next"])
def test_repair_identifies_exact_section_without_allowing_markup(draft, bad):
    draft["sections"].append(dict(draft["sections"][0], explanation=bad))
    with pytest.raises(ValueError, match="2절"):
        markdown(draft)



def test_literal_hash_is_not_a_retry(draft):
    section = draft["sections"][0]
    section.update(heading="# placeholder", nodes=["# present", "output"])
    section["edges"][0]["label"] = "# found"
    text = markdown(draft)
    assert "## ‘#’ placeholder" in text
    assert all("‘#35;’ " + s in text for s in ("present", "found"))
    for value in ("## injected", "# <script>", "# data\n## injected"):
        section["heading"] = value
        with pytest.raises(ValueError):
            markdown(draft)
