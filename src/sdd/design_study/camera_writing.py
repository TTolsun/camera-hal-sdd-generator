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
대표 동작을 먼저 따라간 뒤 결과가 달라지는 조건과 예외를 설명하고, 끝에는 독자가 확인할 반환값·로그·함수를 원문에서 고르세요.
실행 조건과 금지 사항은 첫 지시나 번호 목록보다 먼저 밝히세요. 그림 앞에서만 전제를 설명하지 마세요. 조건이 맞지 않으면 어느 단계를 건너뛰는지 알려 주세요.
“흐름을 제공합니다” 같은 표현은 주체가 무엇을 하는지로 바꾸고, 행동 주체가 달라지면 긴 문장을 나누세요. 대역에서만 가능한 시험은 첫 문장에 그 범위를 명시하세요.
‘시작 성공’, ‘완료 여부 확인’처럼 명사를 잇지 말고 누가 어떤 동작을 했는지 동사로 쓰세요.
‘완료를 확인합니다’에서 멈추지 말고 관찰할 객체와 신호, 결과를 판단할 상태값을 근거가 허용하는 범위에서 밝히세요.
동시에 여러 장치를 쓴다면 어느 장치에서 무엇을 따로 확인하는지 구분하세요. 권장 시험과 실제로 검증한 동작을 구분하세요.
핵심 동작에서 부가 설명이나 확인 방법으로 넘어갈 때 문단을 나누세요. 조건과 그 조건이 적용되는 동작은 함께 두세요. 항목마다 똑같은 소제목을 붙이지 마세요.
정상 동작은 실행 순서대로 쓰고 실패 조건과 결과는 별도 문장으로 묶으세요. 독립된 조건에 순서를 부여하지 마세요.
같은 서술어는 공통 동작을 묶어 한 번만 쓰고, 주어가 겹치면 행위자별로 문장을 나누세요. 상투적인 도입과 절차를 끊는 기초 정의는 덜어내고 판단에 필요한 뜻은 처음 쓰는 동작에 녹이세요.
거절 조건이 많으면 카메라, 요청, 제어 목록, 버퍼처럼 확인할 대상별로 나눠 조건과 해당 오류를 붙여 쓰세요. 명령행 옵션은 대시와 지정값까지, 멤버 변수와 설정 키는 정확한 이름을 백틱으로 감싸세요. 그림 안의 일반 명사도 본문과 맞추세요.
본문의 코드 식별자는 한정 이름과 호출 괄호까지 백틱으로 감싸고 조사는 밖에 쓰세요.
같은 그림 읽기 안내는 첫 그림에 한 번만 두세요. 그림마다 달라지는 조건과 경고는 해당 그림에 남기세요.
같은 어미와 질문형 제목은 피하세요. 요청 접수·상태 변경·완료 신호·기기 동작을 구별하세요.
코드의 분기, 테스트의 기댓값, 실제 관찰을 구분하고 우회 조건만으로 원인을 단정하지 마세요.
제목·본문·그림에서 같은 대상을 같은 이름으로 부르세요. 용어를 일괄 치환하지 마세요.
{PREVIEW.instruction()}
영상과 표시용 뷰(PreviewView)를 구분하세요. API·클래스명과 로그는 대소문자와 띄어쓰기를 보존하세요.
CameraX의 Preview, VideoCapture, ImageAnalysis, ImageCapture를 일반 동작의 이름으로 쓰지 마세요.
Request와 Result, Stream과 Surface를 구별하세요. Android 촬영 문맥에서 반복 요청은 Repeating Request,
개별 요청과 결과는 Capture Request와 Capture Result로 쓰되 클래스명 CaptureRequest는 유지하세요.
다른 플랫폼에 Android 용어를 강제하지 마세요. 화면비, 해상도, 노출 시간, 녹화는 한국어로 쓰세요.
"""
