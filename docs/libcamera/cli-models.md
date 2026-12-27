# 공개 SDD의 CLI 역할별 모델과 추론 강도

[공개 기본 설정](../../examples/libcamera/sdd.yaml)은 Codex CLI의 `gpt-6.1-terra`와 `high`를 사용합니다. 사용자가 Claude Code 또는 Codex 역할 분담을 선택하면 아래 표에 따라 실행별 설정을 만듭니다. 사내 HAL에서는 승인된 생성·검토 설정을 유지합니다.

| 역할 | Claude Code | Codex CLI 역할 분담 |
|---|---|---|
| 기획, 장 구성, 질문 설계 | `claude-sonnet-5-6` medium | `gpt-6.2-sol` medium |
| 한국어 집필·교정, 그림 초안 | `claude-sonnet-5-6` medium | `gpt-6.2-sol` medium |
| 독자 과제와 답변 | `claude-sonnet-5-6` medium | `gpt-6.2-sol` medium |
| 소스 근거와 그림의 기술 대조 | `claude-sonnet-5-6` medium | `gpt-6.2-sol` high |
| 영어 번역·재번역 | `claude-sonnet-5-6` medium | `gpt-6.1-terra` medium |
| 한영 의미·용어 대조 | `claude-sonnet-5-6` medium | `gpt-6.2-sol` high |
| 독립 최종 설계 검토 | `claude-opus-5-6` medium | `gpt-6.3-astra` high |

Claude Code로 진행할 때 목차만 읽는 독립 검토와 생성기·공개 SDD의 변경 검토도 Opus 5.6 medium에 맡깁니다. Codex 역할 분담 시험에서 Astra high로 확인한 범위는 최종 설계 검토입니다. 두 저장소의 PR 검토까지 같은 모델로 시험했다고 간주하지 않습니다.

## 실행 전 확인

- 생성과 독립 검토의 설정 및 실행 기록을 분리합니다. Claude Code는 `runner: claude`, 명령 `claude`, 인자 `--effort medium`을 씁니다. Codex는 `runner: codex`, 명령 `codex`, 인자 `-c model_reasoning_effort="medium"` 또는 `-c model_reasoning_effort="high"`를 씁니다. 모델은 표의 전체 ID로 지정합니다.
- 선택한 CLI와 실제 응답 모델을 대조합니다. 실패하면 원인과 남은 단계를 기록합니다. 429 또는 사용 한도가 확인되면 신규 호출과 재시도를 중지하고 재개 위치를 저장합니다. 전역 설정은 유지합니다.
- 공개 검증과 사람 승인, 사내 HAL 실장치 검증을 구분합니다.

## 복원 근거

[역할별 실행 집계](records/cli-role-counts.json)는 이전 실행의 time.json에서 returned가 true인 기록을 모델, 추론 강도, 역할별로 묶었습니다. 반환 횟수는 검토 통과 횟수와 다릅니다.

- 공개 libcamera 소스 `9b18b442`의 phase7inc 시험에서 당시 4·11·19장에 총 46회 실행했습니다. Sol medium은 기획 3회, 교정 6회, 독자 시험 9회였습니다. Sol high는 그림 대조 4회, 기술 검토 9회, 한영 대조 6회였습니다. Terra medium은 번역 6회, Astra high는 설계 검토 3회였습니다.
- Claude Code 5.6은 ch8, atlas, editorial에서 집필·번역·대조와 독립 검토를 나눴습니다. [생성기 PR #525](https://github.com/TTolsun/camera-hal-sdd-generator/pull/525)와 [공개 SDD PR #180](https://github.com/TTolsun/libcamera-sdd/pull/180)에도 모델과 강도가 기록돼 있습니다.
- 표는 같은 역할을 맡긴 실행을 연결합니다. 두 모델군의 품질이나 비용이 같다는 결론은 내리지 않습니다. 과거 Claude 5.5 비교 시험과 개별 이슈의 Haiku 설정은 당시 기록으로 보존합니다.
