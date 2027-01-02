# #297 실제 Pages 후속 검증

같은 Pages 빌드에서 질문을 하나씩 읽은 후속 결과는 [질문별 독립 읽기 재검증](split-reader.md)에 기록했습니다.

공식 libcamera `da6a6ed33ed0ab305f10b6f8b44736150d39cef4`에서 요청 준비 300ms, 명시적 요청 완료, FIFO 반환과 공개 stop 계약을 해당 그림 바로 아래에 표시했습니다. 정지 시나리오에는 두 요청 큐의 검사와 순번 초기화를 표시했습니다. 영향받은 한영 항목 20개를 다시 검토했고 800개의 기존 판정을 재사용했습니다. [생성기 PR #310](https://github.com/TTolsun/camera-hal-sdd-generator/pull/310) · [공개 SDD PR #112](https://github.com/TTolsun/libcamera-sdd/pull/112)

Pages 빌드 `48c4f23e4b9c3246b3d365d07ddbf032944450cf5a133e3dcec1824b248055d3`의 루트 산출물 487개와 ColourTemperature 하위 사이트 산출물 92개의 해시를 확인했습니다. 한영 HTML 62개의 내부 링크 검사도 통과했습니다. 기존 계약 보고서의 원본 CLI 영수증을 검증하는 `13facb30acde25ba0151af1474a4f683dee64b03` 렌더러에 새 설정을 적용해 조립하고 병합된 생성기의 사이트 검증 명령으로 출력을 확인했습니다. [배포 기록](https://github.com/TTolsun/libcamera-sdd/actions/runs/43296145459) · [실제 manifest](https://ttolsun.github.io/libcamera-sdd/site-manifest.json)

| 질문 | 실제 문서 근거 판정 | 독립 읽기 판정 | 독립 답변의 남은 공백 |
| --- | --- | --- | --- |
| Q1 완료·소유권·재사용 | 6/6 충족 | 2/6 충족 | 요청·프레임의 실패와 취소 상태, 앱의 요청 소유와 raw 포인터 수명 |
| Q2 완료 누락 진단 | 6/6 충족 | 1/6 충족 | 같은 제출 회차의 파이프라인 진입과 dispatch, 준비 타임아웃·사전 취소, `VIDIOC_QBUF`의 핵심 코드 행 |
| Q3 정지·취소 변경 | 6/6 충족 | 4/6 충족 | 회차별 버퍼·요청 콜백의 횟수와 순서, stop 뒤 큐·상태 확인, 상태 변경 호출의 동기화 |

배포 후 첫 근거 검토가 Q3의 상위 절만 읽어 UVC 실패 경계를 놓쳤습니다. 하위 그림과 그 본문을 다음 검토에 포함해 `STREAMOFF` 실패의 조기 반환과 UVC가 반환값을 검사하지 않는 경계를 확인했습니다. 독립 읽기 재시도에서 실제 GitHub 링크는 모두 열렸습니다. 읽기 모델은 세 질문의 종료 표식 중 마지막 것만 받았다고 보고했으며 Q1·Q2의 일부 코드 창을 확인하지 못했습니다. Q3는 코드에 도달했지만 변경 후 검증 계획이 불완전했습니다. 원래 여섯 기준으로 완전히 통과한 독립 답변은 0개입니다. [요청 수명 문서](https://ttolsun.github.io/libcamera-sdd/request-lifecycle.html) · [UVC 실패 경계 그림](https://ttolsun.github.io/libcamera-sdd/request-lifecycle.html#uvc-정지의-정상-경로와-실패-경계-그림)

### 실행 비용과 남은 검증

- 기준 및 배포 후 평가, 캡션 생성, 시각화 근거 검토를 합해 CLI 16회 중 15회가 응답을 남겼습니다. 측정된 입력과 출력은 총 1,676,451토큰으로 사전 점검선 160만을 넘었습니다. 모델 실행 전에 실패한 Q1 기준 호출의 토큰은 미측정입니다.
- 독립 읽기 재시도는 57.985초와 52,575토큰을 사용했고, 마지막 독립 소스 검토는 47.328초와 71,669토큰을 사용했습니다. 각 실행이 Q1~Q3를 함께 처리했으므로 이 수치는 세 질문의 공통 비용입니다. 두 실행은 별도 Codex CLI 프로세스에서 `gpt-6.1-terra` / `high`로 수행했습니다. 기준과 배포 후 탐색 방식이 달라 비용 절감률은 계산하지 않았습니다.
- 이번 결과는 공개 libcamera의 자동 평가에 한정합니다. 실제 사람의 독해·생산성, 실기기 재현과 사내 HAL은 측정 범위 밖입니다. 문서 보완은 배포를 확인했습니다. 독립 읽기의 코드 전달과 필수 판단 누락은 후속 범위에 남습니다. [기술 보완 #252](https://github.com/TTolsun/camera-hal-sdd-generator/issues/252)
- [실행 증거](https://github.com/TTolsun/camera-hal-sdd-generator/blob/2e07f51d1205216835fa2026ff4c7cf55579bf7c/docs/libcamera/records/issue297/pages-followup.zip)는 질문, 소스 창, Pages manifest, 탐색 로그, 원본 판정, 실행별 사용량을 보존합니다. 소스 근거 검토는 원래 판정 기준과 공식 저장소의 고정 소스 창으로 수행했습니다. 링크에서 받아 독해에 전달한 파일 바이트도 공식 저장소와 대조했습니다.
