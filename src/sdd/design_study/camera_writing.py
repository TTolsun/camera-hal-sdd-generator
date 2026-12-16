"""Camera SW writing guidance for Korean manuscripts, never a text filter."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TermPreference:
    preferred: str
    alternatives: tuple[str, ...]
    scope: str
    context_hints: tuple[str, ...]
    exceptions: tuple[str, ...]

    def instruction(self) -> str:
        return (
            f"'{self.scope}'에 한해 {', '.join(self.alternatives)} 대신 {self.preferred}를 쓰세요. "
            f"{'·'.join(self.exceptions)} 자체를 가리킬 때는 원래 표현을 유지하세요. "
            f"{', '.join(self.context_hints)} 등은 검토 단서일 뿐입니다. "
            "주변 단어가 아니라 해당 표현이 가리키는 대상으로 판단하세요."
        )


# Reader preference from camera-sw-writing. See docs/concepts/camera-writing.md.
PREVIEW = TermPreference(
    preferred="Preview",
    alternatives=("미리보기", "프리뷰"),
    scope="카메라가 실시간으로 보여 주는 영상",
    context_hints=("카메라", "Camera", "녹화", "촬영", "ImageAnalysis", "VideoCapture", "SurfaceView", "Preview"),
    exceptions=("문서", "기사", "링크", "파일", "인쇄", "페이지"),
)

CAMERA_WRITING = f"""
한국어 설계서 집필·검토 기준 (camera-sw-writing)
편집 대상 안에서만 적용하세요. 아래 예시는 원고의 근거가 아닙니다.
첫 문단에서 동료가 겪을 증상이나 결정할 문제와 결과가 달라지는 조건을 짚으세요.
제목에는 그 단서를 남기고, 같은 어미나 질문 형식을 반복하지 마세요.
낯선 이름을 가리고도 누가 어떤 입력을 처리하고 무엇을 기다리는지 설명할 수 있게 쓰세요.
객체가 여럿이면 하나의 입력을 따라가며 처음 등장하는 객체의 역할부터 설명하세요.
요청 접수, 상태 변경, 완료 신호, 기기 동작 중 어디까지 확인했는지 구별하세요.
코드의 분기, 테스트의 기댓값, 실제 관찰을 구분하고 우회 조건만으로 원인을 단정하지 마세요.

제목·본문·그림에서 같은 대상을 같은 이름으로 부르세요. 용어를 일괄 치환하지 마세요.
{PREVIEW.instruction()}
영상과 표시용 뷰(PreviewView)를 구분하세요. API·클래스명과 로그는 대소문자와 띄어쓰기를 보존하세요.
CameraX의 Preview, VideoCapture, ImageAnalysis, ImageCapture를 일반 동작의 이름으로 쓰지 마세요.
Request와 Result, Stream과 Surface를 구별하세요. Android 촬영 문맥에서 반복 요청은 Repeating Request,
개별 요청과 결과는 Capture Request와 Capture Result로 쓰되 클래스명 CaptureRequest는 유지하세요.
다른 플랫폼에 Android 용어를 강제하지 마세요. 화면비, 해상도, 노출 시간, 녹화는 한국어로 쓰세요.

마지막에 정한 용어를 유지하며 조사와 어순을 다듬고 번역투, 명사 나열, 반복을 덜어내세요.
동작은 'Session을 연다'처럼 한국어 동사로 풀어 쓰세요. 수치와 단위, 조건과 예외, 부정,
인과관계, 순서, 소유권과 검증 상태가 원래 근거와 같은지 다시 확인하세요.
"""
