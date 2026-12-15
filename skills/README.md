# 에이전트 스킬

사내 LLM 에이전트가 생성기를 운영할 때 따르는 절차를 [Agent Skills](https://agentskills.io) 형식(`SKILL.md`)으로 둡니다.

| 스킬 | 용도 |
|---|---|
| [camera-hal-sdd](camera-hal-sdd/SKILL.md) | 실제 제품 빌드를 설정하고 Vendor·Developer 계약을 작성한 뒤 SDD를 생성·검증·갱신합니다. |

## 설치

1. [GitHub Releases](https://github.com/TTolsun/camera-hal-sdd-generator/releases/latest)에서 반입 ZIP을 받아 [무결성 검사](../docs/inhouse/package.md#반입-확인과-설치)를 먼저 수행합니다. 생성기 저장소 전체를 직접 반입한다면 커밋을 고정하고 반입 패키지를 만듭니다. `skills/`만 복사하면 연결된 가이드·집필 규칙·예제와 CLI가 없습니다.
2. 스킬을 설치하지 않을 때는 에이전트에게 `<생성기 루트>/skills/camera-hal-sdd/SKILL.md`를 직접 읽도록 지시합니다. [전달용 지시문](../docs/inhouse/agent.md#전달할-지시문)을 사용할 수 있습니다.
3. 반복 사용 시 `camera-hal-sdd/`를 사용하는 에이전트의 스킬 경로에 복사합니다. 경로는 사내에 설치된 에이전트의 문서를 따릅니다. 생성기 저장소 절대 경로도 함께 전달합니다.
4. 복사한 스킬의 링크는 생성기 루트에서 해석합니다. 가이드는 생성기 저장소에서만 관리하며 설치된 스킬에 따로 복제하지 않습니다. 생성기 버전을 갱신할 때 스킬도 같은 커밋의 것으로 갱신합니다.

반입본의 `START_PROMPT.txt`를 사용하면 스킬 설치 없이 같은 절차로 시작할 수 있습니다. Hermes를 사용하려면 이 파일의 문서 생성·번역 CLI 입력란에 `hermes`를 적습니다. `metadata.version`은 스킬 개정 번호이고 정확한 패키지 버전은 `IMPORT-MANIFEST.json`의 `source_commit`입니다.

[12월 16일 반입본](https://github.com/TTolsun/camera-hal-sdd-generator/releases/tag/inhouse-2026-12-16)은 같은 커밋의 스킬·생성기·가이드·템플릿과 네 CLI에서 함께 쓰는 시작 프롬프트를 포함합니다. [첫 실행](../docs/inhouse/02-first-run.md)에서 `generate --sections vendor-contract`를 실행하면 생성기가 빈 LLM 주제의 질문과 발췌를 준비하고 이미 지정한 근거는 유지합니다. 이어서 [전권 집필과 설계 배경 조사](../docs/inhouse/release-2026-12-16.md)를 진행할 수 있습니다. [설계 이유 연결 절차](../docs/inhouse/design-rationale.md)도 그대로 포함합니다. 기존 반입본에 스킬만 덮어쓰지 말고 새 ZIP을 별도 폴더에 풀어 검증한 뒤 생성기와 스킬 경로를 함께 갱신합니다. 기존 릴리스의 첨부 파일과 검증 기록은 보존합니다.

스킬은 터미널에서 `uv run sdd ...`를 실행할 수 있는 에이전트를 전제로 합니다. 문서 생성 CLI는 [선택 안내](../docs/inhouse/cli-agents.md)에 따라 Hermes, OpenCode, Claude Code 또는 Codex로 지정합니다. `sdd automate`가 부르는 검토 CLI는 선택한 실행기의 도구 제한을 적용한 별도 실행이므로, 이 스킬과 같은 작업 권한을 주지 않습니다([예약 게시 절차](../docs/inhouse/03-update-system.md)).

## 참고한 스킬

공개 스킬 세 개를 읽고 필요한 원칙만 옮겼습니다. 설치하거나 내용을 복사하지 않았습니다.

| 스킬 | 가져온 것 | 가져오지 않은 것 |
|---|---|---|
| [anthropics/skills · skill-creator](https://skills.sh/anthropics/skills/skill-creator) | 사용 상황을 description에 넓게 적기, 금지 규칙에 이유 붙이기, 입력·출력 예시, 본문 500줄 이하 | 평가 실행·description 최적화 절차 (사내 모델에서 따로 수행) |
| [addyosmani/agent-skills · documentation-and-adrs](https://skills.sh/addyosmani/agent-skills/documentation-and-adrs) | 코드가 아니라 결정과 이유를 기록하기, 기존 작성 방식을 먼저 따르기 | ADR 템플릿 (SDD 설정 형식이 이미 있음) |
| [riekelt/technical-writer · documenting-legacy-codebases](https://skills.sh/riekelt/technical-writer/documenting-legacy-codebases) | 근거 신뢰 순서, 이상한 동작은 실제대로 쓰고 결함 판정은 담당자에게 넘기기 | 산문에서 코드 위치를 빼는 규칙 (이 생성기는 `파일:줄` 인용으로 근거를 검사함), 다중 에이전트 진행 방식 |

## 수정할 때

- 스킬의 명령, 확인 문구, 종료 코드는 생성기 코드와 같아야 합니다. CLI 출력 문구를 바꾸면 스킬과 [NDK·HAL3 가이드](../docs/inhouse/02-first-run.md)도 함께 고칩니다.
- 사내 클래스명이나 경로는 넣지 않습니다. 이 저장소는 공개 저장소이며, 사내 값은 사내 설정에 둡니다.
