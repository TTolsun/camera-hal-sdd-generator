import pytest

from sdd.design_study.architecture_view import VISUAL_REASON, context, render


@pytest.fixture
def model():
    return dict(
        purpose="정지 중에 남은 작업을 처리합니다.", review="private",
        components=[
            dict(name='입력 "A"', responsibility="접수 | 거절", concepts=[10], evidence=["private"]),
            dict(name="진단", responsibility="오류 기록", concepts=[40]),
            dict(name="처리기", responsibility="계산", concepts=[20]),
            dict(name="출력", responsibility="전달", concepts=[30]),
        ],
        relations=[
            dict(source=1, target=3, contract="작업 전달", condition="접수 성공", concepts=[10, 20]),
            dict(source=3, target=4, contract="처리한 결과를 다음 단계에서 사용할 수 있도록 돌려줍니다.",
                 condition="처리 성공", concepts=[20, 30]),
        ],
        gaps=[dict(question="정지 중에는?", reason="동시 처리 미확인", terms=["private"], concepts=[10]),
              dict(question="어떻게 기록할까?", reason="정보 부족", terms=["private"], concepts=[40])],
    )


def test_numbers_cross_reference_conditions_and_preserve_roles(model):
    text = render(model, 3)
    diagram = text.split("```mermaid")[1].split("```")[0]
    assert 'v1["입력 #34;A#34;"]' in diagram
    assert 'v1 -->|"1. 작업 전달"| v2' in diagram and 'v2 -->|"관계 2"| v3' in diagram
    assert '입력 "A" → 처리기 | 접수 성공 | 작업 전달' in text
    assert "처리기 → 출력 | 처리 성공 | 처리한 결과" in text
    assert "진단" not in diagram and "진단 | 오류 기록" in text
    assert "접수 &#124; 거절" in text and "정지 중에는? | 동시 처리 미확인" in text
    assert "private" not in text and "concepts" not in text and VISUAL_REASON not in text
    with pytest.raises(ValueError, match="노드"):
        render(model, 2)


def test_no_confirmed_edges_means_no_invented_relationships(model):
    model.update(relations=[], gaps=[])
    text = render(model, 3)
    assert "mermaid" not in text and "→" not in text and "더 확인할 질문" not in text
    assert "오류 기록" in text and "역할 표" in VISUAL_REASON


def test_context_keeps_both_endpoints_but_no_unrelated_or_private_data(model):
    assert context(model, [10]) == dict(
        purpose=model["purpose"],
        components=[dict(name='입력 "A"', responsibility="접수 | 거절"), dict(name="처리기", responsibility="계산")],
        relations=[dict(source='입력 "A"', target="처리기", condition="접수 성공", contract="작업 전달")],
        gaps=[dict(question="정지 중에는?", reason="동시 처리 미확인")])
    assert context(model, [40])["components"] == [dict(name="진단", responsibility="오류 기록")]


@pytest.mark.parametrize("bad", [0, True, 3, 5, -1, 1.0])
def test_invalid_endpoint_rejected_in_both_views(model, bad):
    model["relations"][0]["source"] = bad
    with pytest.raises(ValueError):
        context(model, [10])
    with pytest.raises(ValueError):
        render(model, 4)


@pytest.mark.parametrize("bad", ["# 상위 제목", "a.cpp:12", "<script>", "상태\n```", "[x](y)"])
def test_no_markup_or_line_citations_in_table(model, bad):
    model["relations"][0]["condition"] = bad
    with pytest.raises(ValueError):
        render(model, 4)
