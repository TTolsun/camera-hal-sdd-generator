# sdd.yaml 설정 참조

**설정 키의 뜻과 기본값은 이 문서 한 곳에만 적습니다.** 다른 문서는 키 이름만 쓰고 이 문서로 연결합니다.

- 상대 경로는 설정 파일이 있는 디렉터리 기준입니다.
- 같은 이름의 `*.local.yaml`(예: `sdd.local.yaml`)이 있으면 그 값으로 덮어씁니다. 로컬 파일은 Git에서 제외합니다.
- 명령은 셸 문자열이 아니라 인자 목록(`["ndk-build", "compile_commands.json"]`)으로 적습니다.

| 지금 확인할 내용 | 이동할 절 |
|---|---|
| 소스와 compile DB를 지정합니다. | [source](#source) |
| 출력 위치와 공용 자산 위치를 바꿉니다. | [output과 paths](#output과-paths) |
| 추출 방식을 정합니다. | [facts와 tools](#facts와-tools) |
| 설명 모델과 검사 정책을 정합니다. | [agent](#agent), [review](#review) |
| 문서 분량·그림·사이트를 정합니다. | [documentation](#documentation), [diagrams](#diagrams), [site](#site) |
| 커밋마다 갱신하고 게시합니다. | [update](#update), [automation](#automation) |

## first_run_inputs

최상위 불리언 설정입니다. 기본값은 `false`이고, 새 사내 템플릿은 `true`로 설정합니다. 켜면 `generate`가 선택한 섹션에서 근거가 비어 있는 기본 LLM 주제를 찾아, 같은 커밋의 추출 위치와 Git 원문을 승인된 생성 CLI에 제공합니다. CLI는 실제 발췌 후보에서 근거를 고르고 독자가 판단할 질문을 구체화합니다. 설정에 직접 지정한 근거와 고정 계약은 우선합니다.

`--plan-only`는 모델을 호출하지 않고 준비할 주제를 보여 줍니다. 실제 실행의 질문과 선택자는 `build/first-run-inputs.json`에 남습니다. 입력 준비와 본문 생성은 같은 호출·시간 한도를 사용합니다. 사용할 근거가 없거나 지정된 한도 안에 담지 못하면 해당 주제와 중단 사유를 확인할 수 있습니다. [사내 첫 실행](../inhouse/02-first-run.md)

사내 템플릿의 연동 가이드는 완료 주제의 본문과 요청 흐름·실패 분기 그림을 작성할 때 생성 CLI를 한 번씩 더 호출해 초안을 원문과 대조합니다. 제출의 반환 결과, 접수된 요청의 완료 통지, 오류 상태에서 각 필드의 유효 범위가 이 단계의 확인 대상입니다. 적용 단위와 지시는 [주제 설정](sections.md)에서 확인할 수 있습니다.

## source

| 키 | 기본값 | 뜻 |
|---|---|---|
| `root` | `../hal-camera` | 분석할 소스 저장소. `sdd update`가 커밋마다 체크아웃하므로 분석 전용 체크아웃을 씁니다. |
| `compile_commands` | `../hal-camera/compile_commands.json` | compile DB 경로. |
| `exclude` | `[]` | 사실에서 뺄 소스 루트 상대 glob. 예: `third_party/**`. |
| `ndk_build.enabled` | `false` | `true`이면 `ndk-build compile_commands.json`으로 DB를 만들고 자동 정규화합니다. |
| `ndk_build.project_dir` | 소스 루트 | `jni/`의 부모(`NDK_PROJECT_PATH`). |
| `ndk_build.args` | `[]` | ndk-build 추가 인자. 예: `["APP_ABI=arm64-v8a"]`. |
| `ndk_build.clang` | DB의 컴파일러 | 내장 헤더 위치를 물을 NDK clang. DB의 컴파일러 이름이 clang이 아니거나 이 머신에 없을 때만 적습니다. |
| `simple_compdb.compiler` | `clang++` | 빌드 시스템 없이 DB를 만들 때의 컴파일러. |
| `simple_compdb.flags` | `[]` | 모든 `.cpp`에 같은 플래그를 붙입니다. 실제 빌드와 `-D`가 다르면 다른 분기를 문서화하므로 시험용으로만 씁니다. |

정규화 동작(상대 경로, `ccache`, `-resource-dir`)은 [첫 실행](../inhouse/02-first-run.md#compile-db가-어떻게-바뀌는가)에 있습니다.

## output과 paths

| 키 | 기본값 | 뜻 |
|---|---|---|
| `output.facts_dir` | `build/facts` | `facts.json` 위치. |
| `output.sdd_dir` | `sdd` | 생성 원고(Markdown)와 승인 장부(`approvals.json`) 위치. |
| `output.diagrams_dir` | `sdd/diagrams` | Mermaid 원문 위치. |
| `paths.sections_file` | `config/sections.yaml` | 문서 정의. [sections.yaml 참조](sections.md). |
| `paths.scenarios_file` | `config/scenarios.yaml` | 시나리오 정의. [scenarios.yaml 참조](sections.md#scenariosyaml). |
| `paths.prompts`, `paths.templates`, `paths.style` | 설정 디렉터리의 `prompts`, `templates`, `style` | 지시문, 페이지 뼈대, 집필 규칙. **설정 디렉터리를 생성기 저장소 밖에 두면 반드시 생성기 저장소의 것을 가리키게 적습니다.** 적지 않으면 생성할 때 파일을 찾지 못합니다. |
| `paths.glossary_file` | 설정 디렉터리의 `config/glossary.yaml` | 용어집. [glossary.yaml 참조](glossary.md). |
| `paths.clang_uml_file` | 설정 디렉터리의 `config/clang-uml.yaml` | clang-uml을 쓸 때의 기본 설정. |
| `paths.reviews_dir` | 설정 디렉터리의 `reviews` | `sdd import-reviews`가 쓰는 Gerrit 리뷰 스냅숏. `kind: review` 근거가 읽습니다. 사내 자료이므로 공개 저장소에 두지 않습니다. [리뷰 코멘트 근거](sections.md#리뷰-코멘트-근거). |

상태 파일(`update-state.json`, `impact.json`, `coverage-triage.json` 등)은 설정 디렉터리의 `build/`에 생깁니다. 목록은 [명령 참조](cli.md#build에-생기는-파일)에 있습니다.

## facts와 tools

| 키 | 기본값 | 뜻 |
|---|---|---|
| `facts.package_depth` | `1` | 패키지 = 선언 파일 경로의 앞 N개 디렉터리. `src/`와 `include/` 아래로만 나뉜 소스는 2~3으로 올립니다. |
| `tools.clang_uml` | `clang-uml` | PATH에 없거나 `none`이면 libclang 대체 분석을 씁니다. |

## agent

문장 설명을 쓰는 모델입니다. 구조(표·그림·시나리오)는 모델 없이 facts에서 만듭니다.

| 키 | 기본값 | 뜻 |
|---|---|---|
| `kind` | `cli` | 기본은 CLI 실행입니다. `ollama`, `openai-compatible`, `response-bundle`, `dry-run`도 명시적으로 선택할 수 있습니다. `dry-run`은 모델을 호출하지 않습니다. |
| `runner` | `hermes` | CLI 실행기입니다. `hermes`, `opencode`, `claude`를 독립적으로 선택합니다. 실패 시 자동 전환하지 않습니다. |
| `model` | CLI는 빈 문자열 | CLI 모드에서는 생략 시 CLI 기본 모델을 사용합니다. 명시하면 `--model`로 전달합니다. API·파일 교환 모드의 기존 기본값은 `qwen3.5:4b`입니다. |
| `command`, `args` | `[]` | CLI 실행 접두사와 추가 인자 목록입니다. 인증 토큰이나 셸 명령 문자열을 넣지 않습니다. |
| `allow_direct_api` | `false` | 별도 비교 시험에서만 직접 API 호출을 명시적으로 허용합니다. CLI 실패 시 자동으로 켜지지 않습니다. |
| `base_url` | `http://localhost:11434` | 엔드포인트. 인증 토큰은 환경 변수 `SDD_AGENT_API_KEY`로만 전달합니다. |
| `max_input_chars` | `18000` | 입력 상한. 넘으면 우선순위 낮은 사실부터 빼고 그 목록을 원고에 남깁니다. |
| `temperature` | `0.1` | 직접 API 호출의 샘플링 온도. CLI에는 전달하지 않습니다. |
| `timeout_sec` | `300` | 호출당 제한 시간. |
| `num_ctx` | `0` | 직접 Ollama API 호출의 컨텍스트 창. 0이면 지정하지 않습니다. CLI에서는 모델 제공 서버나 모델 프리셋에 설정합니다. |
| `think` | `false` | 직접 Ollama API 호출의 사고 생성 설정입니다. CLI의 reasoning effort를 바꾸지 않습니다. |
| `max_output_tokens` | `1500` | 직접 API 호출의 출력 상한. CLI의 출력 상한은 선택한 CLI에서 설정합니다. |
| `full_style_guides` | `false` | 기본 요약에 일반 집필용 fluent-korean 상세 예시를 추가합니다. 대화 전용 규칙은 제외합니다. |
| `response_dir` | 없음 | `response-bundle`의 요청·응답 디렉터리. 설정 파일 기준 상대 경로 또는 절대 경로입니다. |

설정만으로 데이터 반출을 막지는 못합니다. 실제 연결 대상은 운영 환경에서 관리합니다.

Hermes의 추론 강도는 `agent.args: [--reasoning, high]`처럼 실행별로 지정할 수 있습니다. `num_ctx`나 `think` 값을 바꿔도 이 인자를 대신하지 않습니다. CLI별 설정은 [CLI 선택 안내](../inhouse/cli-agents.md)를 따릅니다.

`build/prompts/calls/<실행 id>/`에는 호출별 요청·응답·receipt를 보존합니다. 재시도가 같은 출력 디렉터리를 사용해도 기존 호출 기록을 덮어쓰지 않습니다. receipt의 `transport`, `http_call`, 요청·응답 해시, 모델 설정과 공급자가 반환한 토큰 수로 HTTP 호출과 파일 가져오기를 구분합니다. 인증 헤더와 모델의 내부 추론 본문은 receipt에 넣지 않습니다. HTTP 호출 성공이나 해시 일치는 설명의 의미 정확성을 보증하지 않습니다.

### 파일로 LLM 응답 교환하기

`response-bundle`은 네트워크 호출 없이 별도 LLM 실행기가 만든 응답을 같은 생성·검증 경로로 가져옵니다. 생성기는 `<해시>.request.json`을 기록하고 대응하는 `<해시>.response.json`을 읽습니다. 응답이 없으면 기존 원고를 보존하고 실패합니다. 별도 실행기가 응답을 만든 뒤 같은 생성 명령을 다시 실행하세요. 여러 주제는 순서대로 요청되므로 새 요청이 나오면 이 과정을 반복합니다. 이 방식 자체가 LLM을 실행하거나 새 응답을 자동 작성하지는 않습니다. 모델 자동 호출은 기본 `cli`와 선택한 `runner`를 사용합니다. 직접 API 비교 시험에는 별도 허용 설정이 필요합니다. [CLI 선택 안내](../inhouse/cli-agents.md)를 따릅니다.

요청 해시는 `system`, `user`, `response_schema`를 `json.dumps(..., ensure_ascii=False, sort_keys=True)`로 직렬화한 UTF-8의 SHA-256입니다. 응답에는 요청의 `schema`, `model`, `request_sha256`을 그대로 복사하고, `response`에 모델 출력 문자열을 넣습니다. 프롬프트·근거·응답 스키마가 바뀌면 이전 응답을 사용할 수 없습니다. `model`은 생성 주체를 기록하는 이름이며 인증된 신원이나 품질 보증이 아닙니다.

```yaml
agent:
  kind: response-bundle
  model: approved-local-model
  response_dir: build/llm-responses
```

파일에는 원본 소스와 파생 설명이 포함됩니다. 사내 응답 실행기는 사내 보안 경계 안에 두며, 공개 libcamera 응답과 섞지 않습니다. 파일 가져오기에도 인용·필수 질문·본문 지문 검사가 그대로 적용되고 사람 승인 상태는 바뀌지 않습니다.

## review

| 키 | 기본값 | 뜻 |
|---|---|---|
| `require_citations` | `true` | 모델이 쓴 모든 `파일:줄` 인용이 facts에 있어야 통과합니다. |
| `max_retries` | `1` | 검사 실패 시 재시도 횟수. 넘으면 `status: needs-review`로 남깁니다. |
| `contract_batch_size` | `24` | 교차 문서 계약 검토(`audit-consistency`)가 한 호출에서 판정하는 대상 주장 수의 목표 크기입니다. 1 이상의 정수만 허용하고, 아니면 설정 로드가 실패합니다. 키우면 배치마다 반복하는 기준 문서 주장과 근거 원문 전송이 줄어 호출과 입력이 줄지만, 응답 하나의 판정 수가 늘어 판정 품질을 확인해야 합니다. 값을 바꾸면 요청 내용이 달라져 기존 체크포인트를 쓸 수 없으므로 전체를 한 번 다시 호출합니다. `audit-consistency`와 게시 전 검증은 같은 값을 써야 하며, 검토용 설정(`paths.consistency_review_config`)의 값이 다르면 실패합니다. |
| `design_revision` | `false` | 필수 설계 답변마다 소스와 초안을 다시 보내 수정 답변을 받습니다. 이 설정을 켜지 않아도 주제의 `revision_prompt`로 필요한 곳에만 수정 호출을 추가할 수 있습니다. 수정 호출에도 입력 한도를 적용합니다. |
| `check_field_validity` | `false` (사내 템플릿은 `true`) | 인용한 영문 상태 설명에서 다른 필드가 무효일 수 있다고 했는데 본문이나 그림 레이블이 특정 필드만 유효하다고 단정하면 수정을 요청합니다. 같은 발췌 안에서도 각 상태의 설명을 따로 검사합니다. |
| `design_grounding` | `false` | 필수 설계 답변을 별도 모델 호출에서 연결된 소스와 대조합니다. 근거 없는 문단이나 누락된 판정은 재시도·실패로 처리합니다. 재사용 지문에 이 설정을 포함하며 자동 판정을 사람 승인으로 표시하지 않습니다. |
| `design_prompt` | `standard` | `focused`는 `paths.prompts/focused-design-system.md`의 짧은 문단 작성 지침과 해당 질문·근거만 모델에 보냅니다. 파일이 없거나 모드가 잘못되면 실패합니다. 페이지 편집·용어·근거·누락 검사는 그대로 적용하며, 집필 규칙이 바뀌면 이전 답변을 재사용하지 않습니다. |
| `answer_cache` | `false` | Ollama의 검사 통과한 설계 답변을 같은 커밋의 재시도에서 재사용합니다. 소스 커밋·질문·발췌·프롬프트·모델 설정·모델 digest가 같아야 하며, 재사용 응답도 다시 검사합니다. 모델 digest를 조회할 수 없으면 캐시를 사용하지 않습니다. 강제 재호출이 필요하면 끕니다. |
| `coverage_triage.enabled` | `false` | 사람이 승인하지 않은 범위 검토 항목을 모델이 먼저 판정합니다. |
| `coverage_triage.pass_gate` | `false` | `true`이면 "범위 밖" 판정이 관문을 통과시킵니다. YAML 불리언만 받습니다. |
| `coverage_triage.agent` | `agent` 값 | 판정 모델만 다르게 할 때 `kind`, `model`, `base_url` 등을 적습니다. `base_url`이 `agent.base_url`과 다르면 토큰은 `SDD_TRIAGE_API_KEY`에서만 읽습니다. |
| `coverage_triage.max_diff_chars` | `6000` | 모델에 보여 줄 diff 상한. |

판정 방식과 위험은 [범위 검사](../concepts/coverage.md#판단을-줄이는-두-단계)에 있습니다.

`answer_cache`를 켜면 영어 번역도 검사를 통과한 응답을 보관합니다. 번역은 소스 코드 커밋 대신 정확한 표시 문장·용어 번역·작성 지침·모델 설정과 digest로 구분합니다. 중간 문장에서 실패해도 검증된 앞 문장을 재시도에 재사용하며, 자리표시자와 의무 표현은 다시 검사합니다. 완성된 번역 카탈로그는 전체 검사가 성공한 뒤에만 교체합니다.

## documentation

문서 분량·중복·Feature 범위 검사입니다. 개념은 [문서 수명주기](../concepts/document-lifecycle.md)에 있습니다.

| 키 | 기본값 | 뜻 |
|---|---|---|
| `enabled` | `false` | 생성·갱신·게시 전에 검사합니다. |
| `limits.max_chars` | `18000` | 페이지 산문 길이. 표·코드는 세지 않습니다. |
| `limits.max_markdown_chars` | `120000` | 표·코드를 포함한 전체 길이. |
| `limits.max_growth_ratio` | `1.5` | 직전 성공 결과 대비 증가율. |
| `limits.min_growth_chars` | `1000` | 증가율을 따지기 시작하는 최소 증가량. |
| `limits.duplicate_min_chars` | `180` | 중복 문단으로 보는 최소 길이. |
| `pages.<원고>.<한도>` | 없음 | 페이지별 한도. 예: 큰 색인 페이지의 `max_markdown_chars`. |
| `features` | `[]` | Feature별 기준 문서·섹션·시나리오·심볼 계약. |
| `retired_pages` | `[]` | 폐기 계획. |

## diagrams

| 키 | 기본값 | 뜻 |
|---|---|---|
| `enabled` | `false` | prose 섹션에 facts로 만든 클래스 관계 그림을 넣습니다. |
| `max_nodes` | `16` | 그림의 노드 한도. 넘으면 조용히 자르지 않고 실패합니다. 섹션별로 `diagram.max_nodes`로 바꿀 수 있습니다. |
| `direction` | `LR` | Mermaid 방향. |
| `strip_namespace` | `""` | 노드 이름에서 뺄 네임스페이스 접두사. |

## visuals

질문별 그림은 작성된 정의와 소스 발췌의 해시를 연결합니다. facts에서 만드는 `diagrams`와 별개입니다.

| 키 | 기본값 | 뜻 |
|---|---|---|
| `file` | 없음 | 질문별 그림 정의 YAML 경로. |
| `max_nodes` | `12` | 그림별 노드 한도. 초과하면 실패합니다. |
| `on_stale` | `error` | `error`는 근거가 바뀐 그림에서 생성을 중단합니다. `omit`는 해당 그림과 다운로드를 제외하고 원고에 재검토 안내를 표시합니다. |

`omit`는 그림을 자동으로 다시 작성하거나 승인하지 않습니다. 다른 커밋의 facts, 잘못된 정의, 노드 한도 초과는 여전히 실패합니다. 공개 libcamera 예제는 본문 갱신을 계속할 수 있도록 `omit`를 선택합니다.

## site

| 키 | 기본값 | 뜻 |
|---|---|---|
| `enabled` | `false` | `generate`·`run` 뒤에 사이트 빌드·검증까지 이어서 합니다. |
| `title` | `Camera HAL SDD` | 사이트 이름. |
| `intro` | 없음 | 설정 파일의 디렉터리를 기준으로 한 첫 페이지 안내 Markdown **파일 경로**입니다(예: `intro.md`). 본문 문자열을 넣지 않습니다. |
| `source_url` | 없음 | 인용을 코드로 연결할 저장소 주소. |
| `source_link` | `github` | `github` 또는 `gitiles`. |
| `source_link_template` | 없음 | 그 밖의 코드 열람 도구. 자리표시자 `{url}` `{commit}` `{file}` `{line}`. |
| `mermaid` | 공개 CDN | Mermaid ESM 주소. 사내 문서에서 공개 CDN을 쓰면 외부 코드가 문서 화면에서 실행되므로, 보안 승인 없이 쓰지 않습니다. |
| `mermaid_dir` | 없음 | `sdd fetch-mermaid`로 준비한 사본. 지정하면 사이트에 동봉해 CDN 없이 그립니다. 사내 사이트의 기본 설정입니다. |
| `require_approval` | `false` | 사람 승인 없는 원고가 있으면 게시를 중단합니다. |
| `nav_groups` | `[]` | 왼쪽 메뉴 그룹 순서. |
| `undefined_terms` | 용어집이 있으면 `fail`, 없으면 `warn` | 뜻을 적지 않은 약어의 처리. `fail`, `warn`, `off`. [약어 검사](glossary.md#약어-검사). |
| `english_catalog` | 없음 | 영어판 번역 목록. 공개 libcamera에서만 씁니다. |
| `full_document` | `true` | 상단 `⤓`(Download) 메뉴와 전체 문서 사본(`download/full.html`, `download/full.md`)을 만듭니다. 외부로 문서를 내보내면 안 되는 사이트는 `false`로 끕니다. [전체 문서 내려받기](../concepts/site.md#전체-문서-내려받기) |
| `reader_edition` | 없음 | 검증을 마친 원고에서 독자에게 보여 줄 절과 페이지를 고르는 YAML 경로입니다. [독자용 문서 구성](#sitereader_edition) |
| `public_url` | 없음 | 게시된 사이트 주소. 지정하면 사본 표지에 원본 사이트를 적고, Markdown 사본의 사이트 파일 링크를 이 주소 기준의 절대 주소로 바꿉니다. 지정하지 않으면 그 링크는 글자만 남깁니다. |
| `translation_batch_size` | `1` | 번역 호출당 문장 수. 1~16을 허용하며 입력 예산에 맞게 묶음을 줄입니다. 각 문장의 ID·코드 자리표시자·영어 응답을 검사하고 실패한 묶음은 반영하지 않습니다. |

## update

| 키 | 기본값 | 뜻 |
|---|---|---|
| `compdb_cmd` | 없음 | `sdd update`가 커밋마다 **소스 루트에서** 실행할 compile DB 재생성 명령. `ndk_build.enabled`이면 실행 뒤 자동 정규화합니다. 없을 때 `ndk_build.enabled`이면 `sdd compdb`와 같은 방법(`project_dir`, `args`)으로 다시 만들고, 그 밖에는 기존 DB를 그대로 씁니다. |
| `extract_cmd` | 없음 | 별도 빌드 환경의 추출기를 호출하는 인자 목록. **설정 디렉터리에서** 실행합니다. 생략하면 기존 내장 추출기를 사용합니다. |

외부 추출 명령은 `SDD_SOURCE_COMMIT`, `SDD_SOURCE_ROOT`, `SDD_FACTS_OUTPUT` 환경 변수를 받습니다. 요청된 커밋으로 실제 추출한 facts를 임시 경로인 `SDD_FACTS_OUTPUT`에 저장해야 합니다. 종료 코드가 0이고 출력 파일이 읽히며 `meta.source_commit`이 일치할 때만 기존 facts를 교체합니다. 실패·누락·다른 커밋의 출력은 갱신을 중단하고 기존 facts를 보존합니다. 이후 변경 영향 분석과 LLM 호출·원고 검증은 동일한 `update` 경로를 사용합니다.

Windows의 로컬 Ollama와 WSL의 libcamera 빌드를 연결하는 공개 예제는 [extract_wsl.py](../../examples/libcamera/extract_wsl.py)입니다. 전용 WSL 소스 checkout·Meson 빌드·Linux 설정을 인자로 받으며 원본 checkout을 복원합니다. 이 스크립트는 모델을 호출하거나 저장된 facts를 가져오지 않습니다. 사내 빌드 환경에는 해당 프로젝트의 추출 명령을 연결합니다.

## automation

선택적인 독자 범위 `reader_scope`와 로컬 제품 입력 `products.file`은 [독자 과업과 제품 근거](../concepts/reader-scope-products.md)를 따릅니다. 기존 필수 질문·프로필·근거·증분 재사용과 연결하며 별도 제품 서비스가 필요하지 않습니다.

`sdd automate`의 예약 갱신·게시 설정입니다. 쓰는 법은 [문서 갱신 시스템](../inhouse/03-update-system.md#c-예약-갱신과-게시)에 있습니다.

| 키 | 뜻 |
|---|---|
| `to`, `fetch` | 따라갈 ref, 시작 전 `git fetch` 여부. |
| `schedule.time`, `schedule.timezone`, `schedule.command` | `--cron`이 출력할 예약 시각과 실행 명령. |
| `hermes.enabled`, `hermes.command`, `hermes.timeout_sec`, `hermes.max_input_chars` | 근거가 바뀐 설계 설명을 Hermes가 다시 제안하게 합니다. 승인은 하지 않습니다. |
| `publish.destination` | Git 작업본과 분석 프로젝트 밖의 게시 전용 폴더. 상대 경로는 설정 파일이 기준입니다. 기존 repo, directory, remote, branch를 이 경로로 교체합니다. |
| `publish.browser` | true이면 게시 전에 오프라인 브라우저 검사를 실행합니다. 기본값은 false입니다. |
| `publish.deploy_command`, `publish.verify_command`, `publish.timeout_sec` | 배포와 실제 URL 확인 명령. 설정 파일이 있는 폴더에서 실행하며 `SDD_SOURCE_COMMIT`, `SDD_SITE_DIR`, `SDD_BUILD_ID`를 받습니다. |
| `idle_review.enabled`, `sections`, `files`, `source_chars`, `revision` | 새 커밋이 없는 날 기존 문서의 누락을 한 항목씩 보완합니다. `hermes.enabled`가 필요합니다. |

다음 단계: 섹션 정의는 [sections.yaml 참조](sections.md)를 읽습니다.

## 영향 경로와 근거 발췌

절의 `watch_exclude`에는 해당 절의 `watch`에서만 뺄 경로 글롭을 지정합니다. 별도로 연결한 설계 근거, 클래스·함수와 시나리오의 영향 분석에는 계속 포함됩니다.

Git에서 읽는 `design_topics[].sources[]`에 `impact: excerpt`를 지정하면 두 커밋의 동일한 `start`·`end` 발췌를 비교합니다. 발췌가 같으면 해당 근거만으로는 다시 만들지 않습니다. 발췌가 바뀌거나 어느 쪽에서 찾을 수 없으면 기존 `impact.json`에 절과 근거 이름을 기록합니다. `parts[].heading`으로 별도 제목을 준 답변은 현재 주제 아래에 배치됩니다.

CLI로 작성하는 주제에 `reuse_parts: true`를 지정하면 하위 제목 앞의 변경되지 않은 답변을 이월할 수 있습니다. 이전 원고의 본문과 근거, 요청·모델·집필 규칙의 지문이 일치하고 현재 검증이 통과해야 합니다. 처음 증분 실행에서 기존 주제의 전체 지문을 확인해 앞쪽 답변을 이월했다면 이후 실행에 사용할 part별 지문도 남깁니다.

## site.reader_edition

`site.reader_edition`은 설정 파일 기준 상대 경로입니다. `sdd export-site`는 기존 원고와 번역의 검증을 먼저 마친 뒤 선택된 절로 사이트를 구성합니다. 번역 목록을 준비할 때는 검토할 원고 전체를 읽습니다.

```yaml
schema: 1
groups:
  - {id: start, ko: 시작하기, en: Start here}
pages:
  - path: index.md
    group: start
    ko: 시작하기
    en: Start here
    sections:
      - {source: overview.md, fragment: camera-stack, id: architecture}
aliases:
  overview.md: index.md#architecture
```

- `groups`와 `pages`에 적은 순서가 메뉴와 전체 문서 사본의 순서입니다. 첫 페이지는 `index.md`입니다.
- `fragment`는 기존 HTML 제목의 `id`입니다. `@intro`는 첫 제목 앞의 내용이며 `fragment`를 생략하면 짧은 원고 전체를 선택합니다. `children`에 바로 아래 제목을 지정하면 선택한 제목과 그 하위만 기존 순서대로 이어집니다.
- `id`로 링크에 쓸 새 주소를 지정할 수 있습니다. 선택한 절의 제목을 바꿀 때는 `ko`와 `en`을 함께 적습니다. `intro`와 `links`에도 두 언어를 모두 제공합니다.
- 새 `table`을 넣으려면 같은 페이지에 표시하는 근거 절을 `table_source`에 지정합니다. `sha256.ko`와 `sha256.en`은 인용 링크를 제외한 표시 문장의 해시입니다. `lead_only: true`를 지정하면 첫 하위 제목 앞의 설명만 표의 근거로 고정합니다. 선택한 내용이 바뀌면 두 언어의 표를 근거와 다시 대조할 때까지 게시가 중단됩니다.
- 예전 주소에서 옮긴 절은 새 위치로 연결합니다. 유지한 상세 내용과 검토 기록은 `reader-archive/`에서 확인할 수 있습니다. 공개 `reader-edition.json`에는 각 새 절의 원본과 이전 주소가 기록됩니다.
- 시각화 감사를 사용하면 독자용 페이지의 절과 그림을 검사합니다. 주소나 문맥이 바뀐 항목은 새 인벤토리에서 검토합니다.

## site.manuscript_profiles

`site.manuscript_profiles`는 선택 항목입니다. Markdown 출력 경로를 프로파일 파일 경로에 연결합니다. 키가 없거나 목록에 없는 페이지는 기본 설정을 사용합니다.

키는 상대 `.md` 경로여야 하며, 절대 경로이거나 `..`, `:`, 백슬래시를 포함할 수 없습니다. 값은 설정 루트 기준 프로파일 경로입니다.

```yaml
site:
  manuscript_profiles:
    guide.md: profiles/guide.yaml
```

다음은 `profiles/guide.yaml`의 예시입니다. 이 파일은 해당 페이지의 `agent`와 `paths.style`만 바꿉니다.

```yaml
agent:
  kind: cli
  runner: claude
  model: claude-haiku-5-5
  args: ['--effort', 'high', '--setting-sources', 'project,local']
paths:
  style: ../style
```

### 규칙

1. 프로파일의 최상위 키는 `agent`와 `paths`만 쓸 수 있고, `paths`에는 `style`만 쓸 수 있습니다. source, facts, sections, manuscripts, templates, approval, validation 설정은 프로파일로 대체할 수 없습니다.
2. `agent.kind`는 `cli`로 해석되어야 합니다. `kind`를 생략하면 기본값이 `cli`입니다. `agent.model`은 비어 있지 않아야 하고, `paths.style`은 필수입니다. 조건을 어기면 `for_page`에서 프로파일을 불러 적용할 때 실패합니다. 기본 설정을 처음 불러오는 시점에 실패한다고 보장하지는 않습니다.
3. 이 옵션은 산문 스타일 정책과 생성된 시각 자료(visuals)의 CLI 정체성과 style 디렉터리만 선택합니다. 산문 CLI의 model과 args 전체를 감사하는 기능은 없습니다.
4. 시각 자료 렌더링은 모델 CLI를 실행하지 않습니다. 산문의 `style_policy` 검사는 생성 설계(generated_design)에 기록된 style_policy를 대상으로 하며, 모든 산문 원고를 대상으로 하지 않습니다. 생성 설계에 기록된 style_policy가 어긋나면 실패합니다. 생성 시각 자료(generated_visuals)의 fingerprint는 현재 fingerprint와 설정된 레거시 CLI 실행 파일 경로의 정확한 fingerprint가 모두 어긋날 때만 실패합니다. 레거시 호환 검사는 source, rule, model, argument 고정값을 모두 보존하며 모델을 실행하지 않습니다. 두 검사는 서로 다른 검사입니다. 시각 자료에 별도의 style pin이 있다고 가정하지 않습니다. 모든 프로파일 불일치가 실패하는 것은 아니며, 소스·섹션·본문 검사는 바뀌지 않습니다.
5. 프로파일 파일과 style `.md` 파일의 SHA256이 사이트 manifest `inputs`에 기록됩니다.

## `while_conditions` (LLM 시각화 계획 플래그)

**결론:** 기본값은 `false`다. `true`일 때만 `while` 조건을 `if`/`if constexpr`과 함께 추출한다.

1. **기본값:** 키가 없으면 `false`로 처리한다.
2. **값 검사:** YAML boolean만 허용한다. `1`, `0`, `"true"`, `null`은 `Visual while_conditions must be boolean` 오류가 된다.
3. **`true` 동작:** 조건 추출 패턴에 `while (`이 추가된다. 괄호 균형 추적과 공백 정규화 방식은 그대로다.
4. **적용 범위:** 조건 카탈로그(`c0`, `c1`...), `condition_ref` 스키마, 라벨 가드 검사에 같은 값이 쓰인다.

**주의:**
- 괄호 균형과 공백 정규화는 어휘(lexical) 처리다. C++ 의미를 평가하지 않는다.
- `do ... while (...);`의 `while`도 같은 패턴으로 잡힌다.
- 조건 ID는 정렬된 텍스트 순서로 붙으므로 `true`로 바꾸면 기존 `cN` 번호가 달라질 수 있다.
- 이 값은 입력 지문에 포함되므로 바꾸면 재생성이 필요하다.

**다음 행동:** 아래 항목을 계획에 추가한 뒤 `generate`를 다시 실행한다.

```yaml
- id: example-flow
  topic: example-topic
  kind: flow
  title: Example flow
  question: Example question?
  generation: llm
  while_conditions: true
```

## `require_connected`

`generation: llm` 시각화 계획의 선택 필드입니다. 값은 `true` 또는 `false`만 허용하며, 다른 타입이면 `Visual require_connected must be boolean` 오류로 입력 검사에서 중단합니다.

- 기본값은 `false`입니다. 필드를 생략하면 기존 설정과 같게 동작합니다.
- `true`이면 생성된 초안의 노드가 방향을 무시했을 때 모두 하나의 연결 요소에 속하는지 검사합니다.
- 연결되지 않은 초안은 거부되고, `cfg.max_retries`회 추가로 재시도합니다. 재시도까지 실패하면 마지막 오류로 생성이 실패합니다.
- `disconnected IDs:`에는 첫 노드에서 방향을 무시하고 도달할 수 없는 노드 ID를 정렬해 나열합니다. 고립된 노드 하나만 뜻하지 않으며, 연결되지 않은 노드 묶음 전체가 포함될 수 있습니다.
- 이 검사는 연결성만 확인합니다. 제어 흐름의 정확성, 분기 커버리지, 의미의 옳음을 증명하지 않으며 사람 승인을 대신하지 않습니다.
- 값을 바꾸면 계획 입력 지문이 달라지므로 `generate`를 다시 실행해야 합니다. 자동으로 재생성되지 않습니다.

```yaml
id: capture_flow
topic: capture
kind: flow
title: 캡처 흐름
question: 캡처 요청은 어떻게 처리되는가
generation: llm
require_connected: true
```

## `required_symbols`

`generation: llm` 그림에서 반드시 나타나야 할 소스 식별자 목록입니다. 선택한 소스 창에 실제로 있는 중복 없는 식별자만 지정할 수 있으며, 필수 식별자 수는 노드 한도를 넘을 수 없습니다.

필수 식별자 수가 `max_nodes`보다 작으면, 모델은 같은 소스 창의 다른 식별자로 연결·조건·결과 노드를 추가할 수 있습니다. 필수 식별자가 빠지거나 소스에 없는 식별자를 쓰면 실패합니다. 필수 식별자 수와 노드 한도가 같으면 기존의 고정 노드 바인딩 형식을 유지합니다.

노드 식별자와 화살표 양 끝점은 실제 인용 구절에도 완전한 식별자로 존재해야 합니다. 예를 들어 다른 소스 창에 `run`이 있더라도 `runner`만 있는 구절로 `run` 노드나 화살표를 뒷받침할 수 없습니다. 이 기계적 검사는 관계의 의미나 실행 순서를 승인하지 않습니다.

`Device::run`처럼 한정 이름을 지정하면 더 긴 `Device::run::other`의 접두부로 충족할 수 없습니다. 단일 토큰 `Device`나 `run`은 한정 이름의 구성 요소로도 인용할 수 있습니다. 토큰이 클래스·네임스페이스·함수 중 무엇인지는 이 검사로 판정하지 않으므로, 함수 호출을 주장하려면 별도 의미 검토에서 확인해야 합니다. 공백·C++ 주석·줄 연결을 인식하며, 여러 인용 조각을 이어 붙여 식별자를 만들 수는 없습니다.

후보 목록은 선택한 코드, API 설명과 제품 근거에서 찾은 식별자 형태의 토큰입니다. 호출·상태·소유권 주장과 화살표 방향은 원문의 의미를 별도로 대조해야 합니다.

부분 필수 목록에 추가 소스 노드를 허용하는 스키마 정책은 해당 계획의 입력 지문을 바꾸므로 기존 부분 필수 계획은 `generate`로 다시 생성해야 합니다.

완전한 식별자 경계 검사에는 별도 결합 정책 버전을 기록합니다. 필수 목록이 없거나 고정 바인딩인 과거 결과는 원래 입력 조건이 일치하고 현재의 결합 검사를 통과할 때 원래 입력 지문·생성자·초안·생성 커밋을 보존해 재사용할 수 있습니다. 재사용 때의 `citation_binding_revalidation`은 새 추론이 없는 기계적 재검증 기록입니다. 검사에 실패한 과거 결과는 발행을 막고, `generate`는 선택한 실행기로 다시 생성합니다. 노드·화살표 근거, 연결성·한도 검사와 별도 의미 검토도 적용됩니다. focused 응답과 그림 응답의 JSON 필드는 바꾸지 않습니다.

과거 결합 정책의 결과는 `generate`로 이 재검증 기록을 저장한 뒤 발행해야 합니다. 고정 바인딩에서는 응답 스키마를 강제하지 않는 실행기도 지정된 노드 객체 형식을 따라야 하며, 임의 ID나 심볼을 담은 배열로 대체할 수 없습니다.

## `whole_sources`

`generation: llm` 그림에서 지정한 소스 창 전체를 하나의 인용 구절로 제공하는 선택 목록입니다. 기본값은 빈 목록이며 기존 문단별 인용과 Doxygen 반환값 묶음을 유지합니다.

```yaml
sources: [sync-call, sync-wrapper]
whole_sources: [sync-call, sync-wrapper]
```

짧은 `return 0;`에 인용 ID가 없거나 같은 함수의 `erase(iter);`가 반복되어 구절 유일성 검사가 실패할 때 사용할 수 있습니다. 파일 전체를 자동으로 읽는 설정은 아니며, 예제의 소스 선택자로 고정한 함수 창 전체를 제공합니다. 값은 `sources`에서 선택한 ID의 중복 없는 목록이어야 합니다. 지정한 소스에는 문단별 인용을 함께 중복 제공하지 않습니다.

계획을 바꾸면 입력 지문이 달라져 해당 그림을 다시 생성해야 합니다. 인용 유일성·원문 해시·소스 커밋·노드 한도와 입력 크기 검사는 유지하며 초과 입력을 자르지 않습니다. 함수 전체를 인용했다는 사실은 화살표의 의미나 제어 흐름을 승인하지 않으므로 별도 근거 검토가 필요합니다. focused 응답과 그림 응답의 JSON 필드는 바꾸지 않습니다.

## max_edge_label_chars

**결론:** `generation: llm` 시각화 계획 항목에 두는 선택 키입니다. 생략하면 edge 전용 길이 제한이 없습니다. 값은 8 이상 240 이하의 정수만 허용하며, edge의 한국어 `label`과 영어 `label_en` 각각에 적용됩니다. node 라벨은 영향을 받지 않습니다.

```yaml
- id: example_flow
  topic: example_topic
  kind: flow
  title: 예시 흐름
  question: 예시 질문
  generation: llm
  max_label_chars: 120
  max_edge_label_chars: 60
```

1. **타입 검사:** 정수가 아닌 값(bool, 실수, 문자열)과 8 미만 또는 240 초과 값은 설정 검사에서 오류로 거부합니다.
2. **상한 결합:** 실효 상한은 `max_edge_label_chars`와 `max_label_chars` 중 작은 값입니다. `max_label_chars`가 없으면 edge 값만 적용됩니다.
3. **검사 시점:** 모델이 작성한 원문 label을 먼저 검사합니다. 그 뒤에 소스 조건과 `[true]` 또는 `[false]` 표기가 덧붙으며, 이는 `condition_ref`가 실제 조건을 선택한 경우에만 해당합니다. `always`는 아무것도 덧붙이지 않습니다.
4. **자르기 없음:** 초과한 label은 자르지 않고 거부합니다. 이 키는 최종 렌더링 폭 상한이 아닙니다.
5. **이중 검사:** schema를 지원하는 에이전트에는 `maxLength`로 전달되며, 최종 검사는 항상 로컬에서 수행합니다.

**다음 행동:** 이 값을 바꾸면 해당 시각화 계획의 입력 지문만 달라집니다. 다른 시각화 결과는 계속 재사용할 수 있고, 이전 네이티브 초안은 수정용으로 제공될 수 있습니다. 계획을 바꾼 뒤에는 `generate`를 다시 실행합니다.

## require_guard_branches

**결론:** LLM 시각 계획의 선택적 boolean 플래그입니다. 켜면 조건(guard) 간선이 결정 노드에서 나오는지, 그 노드가 쓰는 원본 조건마다 `true`와 `false` 결과가 모두 있는지 로컬에서 검사합니다.

### 1. 설정 위치와 기본값
- `generation: llm`인 시각 계획 항목에 둡니다.
- 생략하면 `false`로 동작합니다.
- boolean이 아닌 값은 설정 검증에서 거부합니다.

```yaml
- id: capture-guards
  topic: capture
  kind: decision
  title: 캡처 분기
  question: 캡처 요청은 어떤 조건에서 처리되는가?
  generation: llm
  require_guard_branches: true
```

### 2. 검사 규칙
1. `always`가 아닌 `condition_ref` 간선은 `decision` 모양 노드에서 출발해야 합니다.
2. 그 노드가 사용하는 원본 조건마다 `true`와 `false` 결과가 모두 있어야 합니다.
3. 기존 원본 바인딩 검사(끝점 심볼과 조건 ID의 인용 근거 포함 여부)는 그대로 적용됩니다.
4. 프롬프트의 추가 지시는 모델에게 주는 안내일 뿐이며, 실제 강제는 생성 후 로컬 검사가 맡습니다.

### 3. 한계
- 구조 검사는 원본의 모든 분기를 그리도록 요구하지 않습니다.
- 의미상 완전성을 증명하지 않으며, 사람 승인을 뜻하지 않습니다.
