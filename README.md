# camera-hal-sdd-generator

소스만 있다면 `python src/sdd/explore.py examples/mini-hal/src --find flush`부터 실행하세요. [빌드 없는 조사와 정밀 분석 선택](docs/inhouse/release-2026-12-19.md)에서 제품 경로로 바꾸는 방법을 설명합니다.

[설계 원리 집필 실험](docs/concepts/design-study.md)에서는 저장소와 커밋을 지정하면 C/C++ 소스를 탐색해 핵심 개념과 목차를 제안합니다. 검토를 통과한 목차에서 원하는 장을 골라 원고를 생성하고 독자 과제를 시험할 수 있습니다.

`--architecture`를 쓰면 여러 곳에서 발견한 개념을 책임별로 묶고, 구성 요소 사이의 동작과 조건이 불분명한 곳을 찾아 소스를 더 읽습니다. [추가 조사와 아키텍처 검토](docs/concepts/design-study.md#구성-요소-사이의-관계를-추가로-조사하기)를 거쳐 목차를 만듭니다.

`--book`에 위 결과 디렉터리를 지정하면 [설계서 전체를 집필하고 검토](docs/concepts/design-study.md#설계서-전체를-집필하고-검토하기)합니다. 여러 장에서 같은 조건을 다르게 설명하거나 중요한 설명을 빠뜨리면 해당 장을 고치고 전권을 다시 읽습니다.

여러 저장소의 develop과 기존 LLM Wiki를 함께 읽으려면 [주간 분석](docs/inhouse/weekly.md)을 참고하세요.

사내에 전달하려면 [12월 19일 릴리스](https://github.com/TTolsun/camera-hal-sdd-generator/releases/tag/inhouse-2026-12-19.3) 링크를 공유하세요. 메일에 ZIP을 첨부할 필요 없이 반입 파일·시작 프롬프트·체크섬·검증 기록을 각각 받을 수 있습니다. [시작 안내](docs/inhouse/package.md)에 실행 순서, 품질 합격 기준과 복구 절차를 모았습니다.

[12월 19일 릴리스 노트](docs/inhouse/release-2026-12-19.md)에서 설계 문제의 추가 탐색과 전권 재집필 방법을 확인하세요. ZIP에 동봉한 `START_PROMPT.txt`에서 Hermes, OpenCode, Claude Code, Codex 중 사용할 CLI를 고르며, 설치·업그레이드는 [스킬 안내](skills/README.md)를 따릅니다.

**사내 Camera HAL에 처음 적용한다면 [1단계: 준비물](docs/inhouse/01-prepare.md)을 여세요.** 전체 문서 지도는 [docs/README.md](docs/README.md)에 있습니다.

**모델 호출은 선택한 CLI를 경유합니다.** Hermes, OpenCode, Claude Code 또는 Codex CLI를 사용하려면 [CLI 선택 안내](docs/inhouse/cli-agents.md)의 `agent.runner`를 설정합니다. 모델·제공자는 선택한 CLI 설정을 사용하며 직접 모델 API로 자동 전환하지 않습니다.

C++ Camera HAL 소스에서 검토용 설계 문서(SDD)를 만들고, 새 커밋이 올라올 때마다 바뀐 부분만 다시 만드는 생성기입니다.

```
compile DB ──▶ 사실 추출(Clang) ──▶ 영향 분석 ──▶ 문서 생성 ──▶ 사이트 검증 ──▶ 게시
                                      │
                                      └─ 문서가 다루지 않는 변경 → 자동 분류 / LLM 판정 / 사람 판단
```

## 지금 할 수 있는 것

| 할 일 | 상태 |
|---|---|
| 클래스·함수·호출 흐름을 소스에서 추출하고, 인용이 소스와 맞는지 검사 | 공개 libcamera(파이프라인 10개, IPA 7개, TU 299개)에서 동작 |
| 커밋마다 영향 받은 문서만 갱신하고, 실패하면 같은 커밋부터 재개 | 공개 libcamera에서 동작 |
| 문서가 다루지 않는 변경을 사람·LLM에게 넘기는 관문 | 공개 libcamera에서 동작 |
| NDK-build·legacy HAL3 소스 | 재현 시험(`tests/test_ndk_hal3.py`)만 통과. **사내 HAL에서는 아직 실행하지 않았습니다.** |

자동 검사의 `ok`·`mapped`, LLM 판정은 사람의 승인이 아닙니다. 승인은 `sdd accept` 기록만 인정합니다. 설명 문장의 의미가 맞는지는 사람이 확인해야 합니다.

## 저장소 역할

| 저장소 | 관리 대상 |
|---|---|
| `camera-hal-sdd-generator` (이 저장소) | 추출, 영향·범위 검사, 문서·그림 생성, 사이트 검증 |
| [libcamera-sdd](https://github.com/TTolsun/libcamera-sdd) | 공개 libcamera로 만든 검증용 문서와 [게시 사이트](https://ttolsun.github.io/libcamera-sdd/) |

사내 소스와 그로부터 만든 facts·원고·프롬프트·로그는 공개 저장소에 올리지 않습니다. 작업 기준은 [AGENTS.md](AGENTS.md)에 있습니다.

## 개발

```bash
uv sync --extra dev
```

```bash
uv run pytest -q
```

CI는 Windows·Ubuntu와 Python 3.11·3.14에서 회귀 테스트를 실행합니다. 코드 구조는 [책임 분리](docs/concepts/code-structure.md), 사이트 디자인은 [DESIGN.md](DESIGN.md)를 따릅니다.

저장소는 MIT 라이선스입니다. 외부 의존: libclang Apache-2.0(LLVM 예외), clang-uml Apache-2.0, Mermaid·PyYAML·pymdown-extensions·mkdocs-material MIT, Markdown BSD-3-Clause.
