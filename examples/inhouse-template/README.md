# 사내 HAL 설정 템플릿

기본 설정으로 `generate --sections vendor-contract`를 실행하면 연동 가이드의 설계 질문, 같은 커밋의 발췌, 답변과 그림을 준비합니다. 제품 소스와 빌드 설정, 승인된 CLI가 필요합니다. [첫 실행과 재개](../../docs/inhouse/02-first-run.md)

[반입 패키지 시작 안내](../../docs/inhouse/package.md)에서 시작 프롬프트·실행 순서·합격 기준·복구 절차를 함께 찾을 수 있습니다.

**이 디렉터리를 생성기 저장소 옆에 `hal-sdd-project/`로 복사하고 파일 안의 제품 경로와 빌드 설정을 채우세요.** [첫 실행](../../docs/inhouse/02-first-run.md) 순서대로 facts를 추출하고 원고를 만듭니다.

| 파일 | 채울 것 |
|---|---|
| `sdd.yaml` | `source_url`(코드 열람 주소), 필요하면 `ndk_build.args`, 모델을 쓸 때 `agent` |
| `sdd.cli.local.example.yaml` | 선택한 CLI의 `runner`·`command`·`model`·`args`. `sdd.local.yaml`로 복사하면 적용됩니다. |
| `config/scenarios.yaml` | `<namespace>`와 실제 시그니처, 대조한 정의 위치 |
| `config/glossary.yaml` | 사내 약어의 뜻과 본문·그림의 공통 표기(`prose_terms`), 강조할 멤버와 설정 키(`inline_identifiers`). `export-site`가 뜻이 없는 약어를 알려 줍니다. |
| `handoff.md` | 단계별 완료·실패·재개 명령과 증거 경로 |
| `config/sections.yaml` | 기존 설계 질문과 직접 지정한 발췌를 유지합니다. 제품별 주제나 클래스 패턴을 추가할 때 수정합니다. |

이 템플릿이 기본으로 켜 둔 것:

1. **ndk-build compile DB 자동 정규화**와 커밋마다 DB 재생성(`ndk_build`의 `project_dir`·`args`를 그대로 씁니다).
2. **구성 요소 색인**(`components` 섹션): 빌드한 모든 클래스·함수를 모델 없이 표로 싣습니다.
3. **Mermaid 동봉**. 사람 승인 없는 문서의 게시 차단(`site.require_approval`)은 첫 실행 뒤 게시 전에 켭니다.
4. **독자 → 수행할 작업 → 문서 메뉴**. `For Vendors`·`For Developers`는 `group`으로 유지하고 작업 소분류는 `config/sections.yaml`의 `nav_section`으로 지정합니다. `generate`·`export-site`가 같은 공통 생성기를 사용하므로 HTML을 따로 편집하지 않습니다.

NDK-build가 아닌 제품의 설정은 [환경별 선택](../../docs/inhouse/agent.md#1-환경과-데이터-경계)을 따릅니다.

## PDF 다운로드 준비

PDF 메뉴는 현재 페이지나 전체 문서를 인쇄용 HTML로 열고 글꼴과 그림이 준비되면 인쇄 창을 띄웁니다. 독자가 PDF로 저장할 수 있습니다. 서버는 PDF를 만들거나 보관하지 않습니다.

[폐쇄망 설치 절차](../../docs/inhouse/package.md#반입-확인과-설치)에 따라 Python 환경을 준비합니다. 생성기 루트에서 승인된 Mermaid 배포본을 한 번 풀고, 원고를 준비한 뒤 사이트를 빌드합니다. 예시의 경로를 실제 반입 위치와 웹 서버의 전용 폴더로 바꾸세요.

~~~bash
python tools/run_sdd.py --config ../hal-sdd-project/sdd.yaml fetch-mermaid --tarball ../mermaid-11.12.0.tgz
python tools/run_sdd.py --config ../hal-sdd-project/sdd.yaml export-site
python tools/run_sdd.py --config ../hal-sdd-project/sdd.yaml deploy-site --dest /srv/www/hal
~~~

[배포와 검사](../../docs/concepts/site.md#git에-파일을-올리지-않고-배포하기)는 외부 서비스 없이 실행할 수 있습니다. 게시 경로는 Git 밖에 둡니다. 한영판은 `--bilingual`을 추가합니다. `--browser`로 화면과 인쇄 레이아웃까지 검사할 때만 Playwright Chromium을 준비합니다.

## 사내 CLI 선택

[기존 LLM Wiki와 여러 develop 저장소를 주 단위로 분석하는 절차](../../docs/inhouse/weekly.md)는 weekly.yaml을 사용합니다.

사용자가 선택한 Hermes, OpenCode, Claude Code 또는 Codex CLI를 사용합니다. 생성 및 독립 검토 템플릿은 각각 `opencode-perm run --format json`을 사용합니다. 모델과 인증은 사내 CLI 설정을 따릅니다. 표준 입력과 OpenCode JSON 이벤트를 지원하는지 확인하세요. 실행기가 없으면 중단합니다. 사내에서 Hermes를 사용할 때는 `sdd.cli.local.example.yaml`을 `sdd.yaml` 옆의 `sdd.local.yaml`로 복사합니다. 다른 CLI는 예시의 `runner`를 `opencode`, `claude`, `codex`로 바꾸고 해당 CLI의 모델·인자를 설정합니다. 기존 로컬 파일이 있으면 다른 설정을 보존하고 `agent`만 병합합니다.

`model: ""`, `args: []`, `command: []`는 상속된 모델·인자·실행 경로를 지우고 선택한 CLI의 설정과 PATH를 사용하게 합니다. 로컬 파일에서 키를 생략하는 것만으로는 기본 설정의 값이 제거되지 않습니다. 인증·제공자·모델은 승인된 CLI 설정에서 준비하고 [CLI 선택 안내](../../docs/inhouse/cli-agents.md)에 따라 `doctor`와 실제 호출을 구분해 검증합니다. 호출 없는 점검은 명시적으로 `kind: dry-run`을 지정하며 LLM 생성 성공으로 기록하지 않습니다.

`build/`와 `sdd.local.yaml`만 Git에서 제외합니다. 원고, 승인 장부, Mermaid 사본은 커밋해야 다른 작업 공간에서도 승인과 그림이 유지됩니다.

이 디렉터리를 복사한 사내 저장소에는 사내 클래스명과 설명이 들어가므로, 공개 저장소에 올리지 않습니다.

## 문서 품질을 옮기는 방법

템플릿은 Vendor의 제품 개요·지원 범위와 검증을 **도입 판단**, 연동 가이드를 **연동 구현**으로 묶습니다. Developer는 **구조 이해·코드 탐색·동작 추적과 문제 진단·변경 검토**로 나눕니다. 작업과 문서의 순서는 설정에서 처음 나온 순서를 따릅니다. 장치별 구현 문서는 실제 근거가 있을 때 해당 작업 소분류에 추가하며, libcamera의 장치 이름이나 문서를 사내 기본값으로 복사하지 않습니다. 기존 사내 설정에는 이 항목을 명시적으로 옮겨야 하며 생성기를 교체하는 것만으로 기존 YAML을 자동 수정하지 않습니다.

기본 템플릿의 `first_run_inputs: true`는 비어 있는 LLM 주제에 적용됩니다. `build/first-run-inputs.json`에서 구체화한 질문과 선택된 발췌를 확인하세요. 생성 결과를 읽을 때는 독자가 어떤 상태를 확인하고 다음에 어떤 행동을 할 수 있는지 대조합니다. 직접 설정한 주제와 고정 계약은 [계약 작성 절차](../../docs/inhouse/contract-authoring.md)를 따릅니다.

[공통 품질 기준과 읽기 검증](../../docs/concepts/reader-quality.md), [완성된 작은 HAL 예제](../mini-hal/config/reader-sections.yaml)를 따라 작성하세요. 소스 근거 고정과 필수 질문 검사는 libcamera와 같은 생성기를 사용합니다. 실제 사내 HAL의 동작과 설명은 사내 독자가 별도로 검토해야 합니다.
