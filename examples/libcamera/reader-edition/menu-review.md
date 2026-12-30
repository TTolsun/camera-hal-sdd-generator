# 1~17장 독립 메뉴 검토

공개 libcamera 9b18b442에서 한영 목차만 읽은 검토와 본문 대조를 나눠 진행했다. 고객사 개발자는 제품에서 구현하거나 설정할 위치를 찾고, 신입은 첫 코드에서 다음 책임으로 이어지는 흐름을 추적한다. 두 과업이 달라도 기존 장에서 마칠 수 있으면 그 장에 합쳤다.

## 통합 대안과 판정

장 번호는 개발자용 주제 순서다. 같은 고객사 메뉴가 여러 행에 나오면 한 장에서 여러 과업을 다룬다.

| 장 | 고객사 도착점 | 신입 도착점 | 검토한 대안 | 통합하면 잃는 내용 또는 진입점 | 판정 |
|---|---|---|---|---|---|
| 1 | [제품 구조와 첫 프레임](https://ttolsun.github.io/libcamera-sdd/first-camera-check-vendors.html) | [카메라 발견](https://ttolsun.github.io/libcamera-sdd/first-camera-check-developers.html) | 고객사 장을 index.md#first-steps에 합치기 | handler 기재 범위, 설정 실패 구분, 출력별 후속 조치 표가 설치 안내에 묻힘. index에는 세 성공 기준의 요약만 있음 | 양쪽 유지. 빈 목록 설명은 판정(고객사)과 내부 분기(개발자)로 과업이 다름 |
| 2 | [새 보드·핸들러·IPA](https://ttolsun.github.io/libcamera-sdd/pipeline-factory-handler-lifetime-vendors.html) | [핸들러 선택](https://ttolsun.github.io/libcamera-sdd/pipeline-factory-handler-lifetime-developers.html) | 고객사 장을 개발자 2장의 한 절로 합치기 | 보드 확장 진입점, 선호 목록 시험 명령, 카메라 ID 합격 기준이 내부 수명 설명에 묻힘 | 양쪽 유지. 고객사 장 후반의 경로 원리는 개발자 6장 상세로 축약 |
| 3 | [Android 알림과 열기](https://ttolsun.github.io/libcamera-sdd/hotplug-exclusive-access-vendors.html) | [연결 알림과 사용권](https://ttolsun.github.io/libcamera-sdd/hotplug-exclusive-access-developers.html) | 개발자 장을 고객사 장의 내부 동작 절로 합치기 | 교착·재진입, null 콜백 역참조, rotation 변환, 통합 시험 목록의 추적 위치 | 양쪽 유지. 분류·알림·오류 코드의 반복은 고객사 판정에 필요한 전제 |
| 4 | [출력 조합과 스트림](https://ttolsun.github.io/libcamera-sdd/stream-candidates-pipeline-limits-vendors.html) | [스트림 후보와 경로](https://ttolsun.github.io/libcamera-sdd/stream-candidates-pipeline-limits-developers.html) | 고객사 제약표를 개발자 4장에 합치기 | 제품 동시 출력 가능 여부와 적용 중단 기준을 메뉴에서 찾기 어려움 | 양쪽 유지. 개발자 장 후반의 cam 요청 순환과 imx8-isi 부분 실패는 고유 사례이므로 삭제하지 않음 |
| 5 | [센서 연결과 튜닝](https://ttolsun.github.io/libcamera-sdd/sensor-configuration-validation-vendors.html) | [센서 모드](https://ttolsun.github.io/libcamera-sdd/sensor-configuration-validation-developers.html) | 고객사 장을 고객사 2장에 합치기 | 보드는 두고 센서만 바꾸는 진입점이 사라짐. IPA를 흡수하는 2장도 과밀해짐 | 양쪽 유지. 프레임 시간은 예시 수치와 용도(실측 대조/구현 이해)가 다름 |
| 6 | [새 보드·핸들러·IPA](https://ttolsun.github.io/libcamera-sdd/pipeline-factory-handler-lifetime-vendors.html) | [미디어 링크와 포맷](https://ttolsun.github.io/libcamera-sdd/media-links-format-negotiation-developers.html) | 개발자 4장 또는 5장에 합치기 | imx8-isi·rkisp1·simple의 링크 전환과 부분 실패 비교가 끊김 | 개발자 유지. 경로 원리의 상세 위치 |
| 7 | [외부 버퍼와 Fence](https://ttolsun.github.io/libcamera-sdd/buffer-planes-import-vendors.html) | [버퍼 할당과 등록](https://ttolsun.github.io/libcamera-sdd/buffer-planes-import-developers.html) | 고객사 장을 고객사 4장의 메모리 절로 합치기 | 외부 메모리 공급자의 배치·소유권 계약이 영상 조합 판정에 묻힘 | 양쪽 유지 |
| 8 | [외부 버퍼와 Fence](https://ttolsun.github.io/libcamera-sdd/buffer-planes-import-vendors.html) | [Fence 대기와 회수](https://ttolsun.github.io/libcamera-sdd/fence-ownership-developers.html) | 개발자 7장 또는 9장에 합치기 | 비동기 소유권 흐름과 FenceTest 미도달 분기가 버퍼·완료 순서 설명에 묻힘 | 개발자 유지 |
| 9 | [Request 처리와 복구](https://ttolsun.github.io/libcamera-sdd/request-queue-completion-vendors.html) | [Request 제출과 완료](https://ttolsun.github.io/libcamera-sdd/request-queue-completion-developers.html) | 고객사 장을 고객사 7장의 완료 버퍼 절에 합치기 | 촬영 회차 정책, 복구 분기, 안전 시험의 진입점 | 양쪽 유지. B 선완료 그림은 고객사가 이미 개발자 그림으로 연결함 |
| 10 | [Request 처리와 복구](https://ttolsun.github.io/libcamera-sdd/request-queue-completion-vendors.html) | [Request 취소와 재사용](https://ttolsun.github.io/libcamera-sdd/request-cancel-reuse-developers.html) | 개발자 9장의 중지 절에 합치기 | 정상 완료와 다른 정리 순서, 늦은 콜백 사례를 따로 추적하기 어려움 | 개발자 유지 |
| 11 | [Request 처리와 복구](https://ttolsun.github.io/libcamera-sdd/request-queue-completion-vendors.html) | [재설정 실패](https://ttolsun.github.io/libcamera-sdd/reconfigure-request-validation-developers.html) | 개발자 10장의 재사용 절에 합치기 | activeStreams_ 잔존, Stream 객체와 설정 차이 비교, S_FMT 실패 뒤 QBUF 비정상 종료 사례가 취소·재사용 과업에 묻힘 | 개발자 유지. 본문에 고유 분기와 사례가 확인되어 조건부 판정을 해소 |
| 12 | [V4L2 앱 연결](https://ttolsun.github.io/libcamera-sdd/v4l2-buffer-request-pool-vendors.html) | [파일별 제어 권한과 공유 풀](https://ttolsun.github.io/libcamera-sdd/v4l2-buffer-request-pool-developers.html) | 고객사 장을 index.md#key-features에 합치기 | 지원 ioctl 표, 캡처 순서, 오류별 앱 조치를 둘 곳이 없음 | 양쪽 유지 |
| 13 | [새 보드·핸들러·IPA → 공급사 IPA의 구현과 탑재](https://ttolsun.github.io/libcamera-sdd/pipeline-factory-handler-lifetime-vendors.html#vendor-ipa) | [IPA 선택과 격리](https://ttolsun.github.io/libcamera-sdd/ipa-loading-isolation-developers.html) | 고객사 13장을 고객사 2장의 구현·탑재 절로 흡수 | IPA 전용 메뉴 표시만 사라짐. 2장 메뉴명에 IPA를 넣고 조건·표·그림을 옮기면 내용 손실 없음 | 고객사 흡수, 상세는 개발자 13장 |
| 14 | [센서 연결과 튜닝 → 제어 지연 시험](https://ttolsun.github.io/libcamera-sdd/sensor-configuration-validation-vendors.html#vendor-control-delay) | [제어 적용 지연](https://ttolsun.github.io/libcamera-sdd/frame-control-history-developers.html) | 센서 설정(5장), 요청 완료(9장), IPA 선택(13장)에 통합 | 세 장의 메뉴에서는 스트리밍 중 두 제어를 다른 시점에 쓰는 이유와 장치 순번이 건너뛴 뒤 이력과 쓰기 결과를 대조할 위치를 찾기 어렵다. 고객사는 기존 센서 장에서 지연값과 제품 시험 기준을 함께 찾을 수 있다. | 고객사 5장에 통합하고 개발자 14장에서 이력을 설명 |
| 15 | [새 보드·핸들러·IPA → 결과 반환 시험](https://ttolsun.github.io/libcamera-sdd/pipeline-factory-handler-lifetime-vendors.html#vendor-ipa-results) | [ISP 완료 조건](https://ttolsun.github.io/libcamera-sdd/isp-completion-conditions-developers.html) | 요청 완료(9장), 취소(10장), IPA 선택(13장), 제어 지연(14장)에 절과 링크로 통합 | 9장의 요청 버퍼 목록에는 내부 파라미터와 통계 버퍼가 없다. 나머지 세 장에서도 실행 중인 한 요청의 미충족 조건을 반환 콜백과 연결해 취소 반환과 미도착을 구분할 수 없다. | 고객사는 기존 구현 위치에서 반환 시험까지 마친다. 신입은 15장에서 프레임별 조건과 해제 순서를 함께 추적한다. |
| 16 | [센서 연결과 튜닝 → 노출·게인 전환 시험](https://ttolsun.github.io/libcamera-sdd/sensor-configuration-validation-vendors.html#vendor-exposure-tests) | [자동 노출 값 결정](https://ttolsun.github.io/libcamera-sdd/auto-exposure-isp-features-developers.html) | 센서 설정(5장), IPA 선택(13장), 적용 지연(14장), ISP 완료(15장)에 절과 링크로 통합 | 설정과 모듈 선택은 촬영 전의 준비를, 지연과 완료는 이미 정해진 값의 전달과 결과 도착을 다룬다. 이 네 곳에 나누면 신입이 값 없이 수동으로 바꾼 한 요청에서 모드 기록과 값 확정, 다음 자동 계산을 이어 읽고 현재 메타데이터의 출처를 가릴 수 없다. | 고객사는 센서 설정을 확인한 자리에서 제품 시험을 마친다. 신입은 16장에서 값의 결정 과정을 추적한다. |
| 17 | [제품 구조와 첫 프레임 → 통합 언어·버전과 저장 시험](https://ttolsun.github.io/libcamera-sdd/first-camera-check-vendors.html#vendor-save-test) | [cam 호출과 파일 저장](https://ttolsun.github.io/libcamera-sdd/native-app-cam-output-developers.html) | 카메라 발견(1장), 스트림 설정(4장), 버퍼 할당(7장), 요청 완료(9장), 취소와 재사용(10장)에 절과 링크로 분산 | 9장의 완료 통지에서 설명을 마치면 파일을 열지 못해도 버퍼가 반환되는 이유를 찾을 수 없다. 4장과 7장은 요청을 준비할 때, 10장은 중지 후 재사용할 때 읽는 장이라 촬영 중 파일 이름과 쓰기 오류를 확인할 위치가 사라진다. | 고객사는 첫 프레임을 받은 자리에서 저장 시험을 마친다. 신입은 요청 완료 다음에 앱의 출력 경로를 따라간다. |

## 본문을 확인한 뒤 달라진 판단

- 고객사 2장에는 보드의 합격 조건과 재조회 순서를 남겼다. 패드와 라우트의 정의, 포매터 A/B 그림과 후보 선택 원리는 개발자 6장에 모았다. 고객사에서만 설명하던 알 수 없는 코드의 RGB 처리도 이곳으로 옮겼다.
- Android 열기 오류와 Fence 회수 조건은 현장에서 결과를 판정할 때도 필요하다. 개발자에게는 잠금과 재진입, 감시자와 타이머의 코드 흐름을 찾을 독립 진입점이 필요하다. 개발자 4장의 부분 전달 실패와 cam 재제출 사례는 9·10장에서 대신할 수 없었다.
- 고객사 13장의 독립 메뉴를 없앴다. 제품 탑재에 필요한 인터페이스, 빌드, 서명 시점 그림과 합격 기준은 새 보드 장에 두었다. 모듈 탐색, 격리 분기, 실패 로그 해석은 개발자 13장에서 설명한다. 이전 고객사 주소와 절 링크는 새 보드 장으로 이동한다.

- 14장의 고객사 시험은 노출이나 게인을 바꾼 뒤 영상과 메타데이터를 대조하는 절차다. 5장의 프레임 시간 계산만으로는 새 값이 보이는 프레임을 알 수 없다. D14에서는 같은 값이 연속 순번과 건너뛴 순번에서 어떻게 달라지는지 두 그림으로 추적한다. 센서의 실제 반영 시점은 장치 시험으로 확인해야 한다.
