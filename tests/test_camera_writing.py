from dataclasses import replace

from sdd.design_study.camera_writing import CAMERA_WRITING, PREVIEW


def test_preview_preference_includes_scope_and_all_exceptions():
    assert PREVIEW.instruction() in CAMERA_WRITING
    assert "'카메라가 실시간으로 보여 주는 영상'에 한해 미리보기, 프리뷰 대신 Preview" in CAMERA_WRITING
    assert "문서·기사·링크·파일·인쇄·페이지" in CAMERA_WRITING
    assert "검토 단서일 뿐" in CAMERA_WRITING
    assert "일괄 치환하지 마세요" in CAMERA_WRITING


def test_rendering_uses_the_preference_not_hardcoded_preview():
    preference = replace(PREVIEW, preferred="Output", alternatives=("출력",),
                         scope="출력 객체", context_hints=("객체",), exceptions=("인쇄",))
    assert "'출력 객체'에 한해 출력 대신 Output" in preference.instruction()
    assert "Preview" not in preference.instruction()


def test_distinguish_platform_api_names_and_observable_results():
    for term in ("PreviewView", "Repeating Request", "Capture Request", "Capture Result",
                 "CaptureRequest", "대소문자와 띄어쓰기", "테스트의 기댓값", "실제 관찰"):
        assert term in CAMERA_WRITING
    assert "다른 플랫폼에 Android 용어를 강제하지" in CAMERA_WRITING
