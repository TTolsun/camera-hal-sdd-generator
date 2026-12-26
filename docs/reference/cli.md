# sdd 명령 참조

**모든 명령은 생성기 저장소 루트에서 `uv run sdd --config <설정>/sdd.yaml <명령>`으로 실행합니다.** 아래 표에서는 앞부분을 줄여 `sdd <명령>`으로 적습니다. 옵션 전체는 `sdd <명령> --help`로 봅니다.

## 독자 안내와 실행 모델

[실행 모델과 역할별 검토 절차](../../skills/camera-hal-sdd/figure-views.md#소스에서-독자-안내와-실행-모델-만들기)에서 계획 예시와 전체 명령을 확인하세요. 각 단계는 별도 출력 디렉터리를 사용합니다.

| 명령 | 입력과 결과 |
|---|---|
| `sdd behavior-model` | `--model`로 준비된 모델을 사용하거나 `--draft-plan`으로 발췌 범위에서 CLI 초안을 만듭니다. `--reuse-drafts`는 후자에서만 사용합니다. |
| `sdd figure-views` | 같은 커밋의 원고와 근거를 검토하고 그림을 만듭니다. `--reuse-reviews`로 요청이 동일한 판정을 복원합니다. |
| `sdd behavior-review` | `--views`로 검증한 모델 그림 폴더를, `--tasks`로 독자 과제 목록을 지정합니다. `--prior`는 같은 커밋의 이전 판본입니다. 전체 설계 판정은 `status.json`에서 확인합니다. |

## 설치된 가상 환경에서 실행

보조 Python 스크립트에서 설정·facts·원고를 읽거나 쓸 때는 `encoding='utf-8'`을 지정합니다. Windows의 기본 코드 페이지로 UTF-8 파일을 읽지 않습니다.

`uv`를 쓰지 않는 환경에서는 설치된 가상 환경의 `sdd` 실행 파일을 사용합니다. 실행 파일을 PATH에 추가하지 않았다면 같은 환경의 Python으로 CLI 모듈을 실행할 수 있습니다.

```bash
<가상환경의 Python> -m sdd.cli --config <설정>/sdd.yaml doctor
```

`python -m sdd`는 지원하지 않습니다. CLI를 별도 스크립트에서 호출해야 한다면 `from sdd.cli import main` 뒤에 `raise SystemExit(main())`으로 반환값을 종료 코드에 전달합니다. `main()`만 호출하면 검사 실패를 프로세스의 성공 코드 0으로 잘못 기록할 수 있습니다. 실행 도우미를 만들었다면 성공 명령뿐 아니라 의도적으로 실패하는 검사도 실행해 0이 아닌 종료 코드가 전달되는지 확인하세요.

## 자주 쓰는 명령

| 명령 | 하는 일 | 종료 코드 |
|---|---|---|
| `sdd doctor [--header <파일>]` | 로컬 입력과 도구를 확인합니다. `--header`는 반복할 수 있습니다. 직접 API 설정의 모델 목록 접근은 `--check-endpoint`를 지정할 때 확인합니다. | 0 로컬 필수 항목 확인, 1 문제 있음 |
| `sdd extract` | compile DB로 `facts.json`을 만듭니다. 파싱 오류나 진입점 누락이 있으면 기존 facts를 지키고 멈춥니다. | 0, 실패 시 1 |
| `sdd generate` | 원고를 만듭니다. `--sections a,b`로 일부만, `--from-impact`로 영향 받은 섹션만 만듭니다. | 0, `--from-impact`인데 `impact.json`이 없으면 2 |
| `sdd generate --plan-only` | 기존 facts와 현재 설정으로 선택한 문서·질문·그림과 검토 의존성을 확인합니다. 모델 호출, 원고 생성과 승인을 수행하지 않습니다. | 0 계획 확인, 입력 누락·불일치 시 1 또는 2 |
| `sdd export-site` / `sdd verify-site` | 정적 사이트를 만들고, 링크와 산출물 해시를 검사합니다. | 0, 실패 시 1 |
| `sdd update --to <ref>` | 기준 커밋 이후 커밋을 하나씩 갱신합니다. [종료 코드 표](#update-종료-코드)를 봅니다. | 0·1·2·3 |
| `sdd accept` | 사람 검토 승인을 장부에 기록합니다. 인자 없이 실행하면 상태만 봅니다. | 0 |
| `sdd automate` | 예약 갱신·Hermes 검토·게시·배포 확인을 재개 가능한 작업으로 실행합니다. `--cron`은 crontab 항목만 출력합니다. | 0, 실패 시 0이 아닌 값 |

## 그 밖의 명령

| 명령 | 하는 일 |
|---|---|
| `sdd compdb` | compile DB를 확보합니다. `--normalize --normalize-input <원본> --clang <clang> --out <파일>`로 다른 빌드 시스템의 DB를 정규화합니다. |
| `sdd impact --base <ref> --base-facts <파일>` | 두 커밋의 영향 섹션과 범위 검토 항목을 계산합니다. `--fail-on-coverage-gap`이면 미결 항목이 있을 때 2로 끝납니다. `--config-changes`를 더하면 소스 diff가 없어도 설계 질문·근거 지정이 원고를 만든 입력과 달라진 섹션(원고가 없는 새 섹션 포함)을 영향 섹션에 넣습니다. |
| `sdd run --base <ref>` | extract → impact → generate를 한 번에 합니다. `update`와 달리 커밋을 하나씩 나누지 않습니다. |
| `sdd audit-docs` | 문서 분량·증가·중복·Feature 범위를 검사합니다. 문제가 있으면 2. |
| `sdd history-candidates [--sections a,b] [--limit 8] [--out <디렉터리>]` | 설계 주제의 소스 발췌 범위를 바꾼 커밋과 현재 줄의 출처 커밋을 찾아 설계 근거 후보 목록(`history-candidates.md`, `.json`)을 만듭니다. 설정·facts를 바꾸지 않고 모델도 부르지 않습니다. 후보는 사람이 읽고 고른 뒤에만 `kind: commit` 근거로 등록합니다. 리뷰 스냅숏이 있으면 커밋 후보 아래에 코멘트를 붙이고, 없으면 가져오기 명령을 표시합니다. |
| `sdd import-reviews --change <파일> [--comments <파일>]` | 저장한 Gerrit REST 응답(`/changes/<id>?o=MESSAGES`, `/changes/<id>/comments`)을 `paths.reviews_dir`의 리뷰 스냅숏으로 정규화합니다. Gerrit에 접속하지 않고 이메일은 저장하지 않습니다. 다시 가져오면 바뀌거나 사라진 코멘트 id를 알려 줍니다. |
| `sdd replay --baseline <게시 사이트> --out <새 디렉터리>` | 생성기 변경을 병합하기 전에 실행합니다. 게시된 입력을 현재 코드로 다시 빌드한 뒤, 다시 해야 할 모델 작업을 셉니다. 대상은 번역할 문자열, 재검토할 그림 항목, 새로 호출할 계약 감사 묶음입니다. 모델은 부르지 않으며 게시 디렉터리·검토 장부·영어 목록·체크포인트도 바꾸지 않습니다. 모델 작업이 필요하면 2로 끝납니다. 결과는 `<out>/replay.json`에 남습니다. |
| `sdd improve` | 새 커밋이 없을 때 기존 문서의 누락 한 항목을 점검·보완합니다. 보류되면 2. |
| `sdd verify-publication --url <주소> --site <로컬 사이트>` | 실제 게시 URL의 manifest와 산출물 해시가 로컬 사이트와 같을 때까지 확인합니다. `--site`를 생략하면 `SDD_SITE_DIR`을 씁니다(`sdd automate`가 설정합니다). 예: `sdd verify-publication --url https://docs.internal/hal/ --site build/site --timeout 600`. |
| `sdd fetch-mermaid` | Mermaid 배포본을 사내·오프라인 자산으로 준비합니다. `--tarball`로 반입한 파일을 씁니다. |
| `sdd export-html` | 문서 전체를 HTML 파일 하나로 만듭니다. |

## update 종료 코드

| 코드 | 뜻 | 다음 행동 |
|---|---|---|
| 0 | 새 커밋을 모두 처리했습니다. | 사이트를 만들고 게시합니다. |
| 1 | 한 커밋의 처리가 실패했습니다. 완료로 기록하지 않습니다. | 원인을 고치고 같은 명령을 다시 실행합니다. 같은 커밋부터 재시도합니다. |
| 2 | 승인되지 않은 범위 검토 항목이 있습니다. | [사람이 할 일](../inhouse/04-review.md#범위-검토-항목-종료-코드-2)을 따릅니다. |
| 3 | `needs-review` 원고가 있습니다. | [사람이 할 일](../inhouse/04-review.md#needs-review-원고-종료-코드-3)을 따릅니다. |

## build에 생기는 파일

설정 디렉터리의 `build/`와 `sdd_dir`에 생깁니다. 이 중 **굵게 표시한 파일은 실행 사이에 지워서는 안 되는 상태**입니다.

| 파일 | 내용 |
|---|---|
| **`build/facts/facts.json`** | 추출한 사실. `meta.source_commit`이 기준 커밋입니다. |
| **`build/update-state.json`** | 마지막으로 처리한 커밋과 실패 기록. |
| `build/facts-<SHA>.json` | 처리 중인 커밋의 비교 기준 사본. 성공하면 지워집니다. |
| `build/impact.json`, `build/impact-review.md` | 영향 섹션, 범위 검토 항목, 자동 분류, LLM 판정. |
| **`build/coverage-triage.json`** | LLM 판정 기록. 사람 승인이 아닙니다. |
| `build/design-review.json` | 설계 질문별 `documented`·`limited`·`missing` 상태. |
| **`build/document-baseline.json`**, `build/document-health.{json,md}` | 문서 분량 검사의 비교 기준과 결과. |
| `build/compdb/compile_commands.json` | ndk-build 원본 DB를 정규화한 사본. |
| `build/prompts/` | 모델에 보낸 프롬프트와 응답. |
| `build/site/` | 정적 사이트. |
| **`build/automation-state.json`**, `build/hermes/`, `build/idle-review*` | `sdd automate`의 게시 단계·Hermes·누락 보완 기록. |
| **`<sdd_dir>/approvals.json`** | 사람 승인 장부. 원고와 함께 버전 관리합니다. |

다음 단계: 처음 적용한다면 [준비물](../inhouse/01-prepare.md)부터 읽습니다.

## 독자별 동작 문서

`behavior-model --draft-plan`의 선택 항목 `edition`은 `overview`와 함께 사용합니다. 예를 들어 `{"vendor":"요청 연동","headings":{"submit":"제출 결과"}}`에서 headings의 키는 절 ID입니다. 개발자용 템플릿과 그림 제목(question)은 명사구로 작성합니다. `behavior-review`가 통과하면 출력 폴더에 두 독자 그룹의 `sections.yaml`과 `pages/*.md`가 생깁니다.

계획에서 `scope_by_files`를 true로 명시하면 집필 요청은 선택한 소스 창 전체와 설정을 기준으로 일치 여부를 판단합니다. 의존 파일을 모두 지정할 수 없으면 기본 커밋 단위로 운용합니다. 다른 커밋의 검토 자료는 `figure-views --changed-source --reuse-reviews 이전폴더`로만 지정합니다. 새 커밋의 소스 검토는 필수이며 모델이 바뀐 절은 다시 검토합니다. 동일한 절도 SVG와 실제 요청, CLI 증빙과 응답 사본이 일치해야 재사용합니다.

## 한눈에 읽는 동작 그림

구성도는 구성 요소와 연결을 보여 줍니다. 연결을 호출 순서로 해석하지 마세요. 실행 흐름은 같은 동작 모델에서 본문과 그림을 만듭니다. 독자별 문서 계획(`--draft-plan`의 edition)에는 짧은 그림 문구가 자동으로 붙습니다. 기존 모델은 `behavior-model --model MODEL --compact`로 전환합니다. 승인된 집필 CLI가 필요합니다.

- 상태 변화는 상태도, 소유권과 사용 기간은 시간선, 두 주체의 호출은 순서도로 표시합니다. 두 주체가 갈라져 일하면 열을 나눕니다. 복잡한 갈림과 합류는 조건과 도착점을 표시합니다. 위아래 위치만으로 순서를 추측하게 하지 마세요.
- 첫눈에 결과와 차이가 보여야 합니다. 제목은 명사구, 요약은 한 줄, 한 칸에는 동작 하나와 바뀐 값만 남깁니다. 조건은 연결선에, 예외는 짧은 줄로 따로 둡니다. 찾을 때 필요한 코드 이름과 기술 용어는 유지합니다. 주체, 실패 반환값, 병행 실행, 소유권과 비보장 조건을 줄이는 과정에서 잃지 마세요.
- 형식 오류는 두 번까지 자동 수정합니다. 반려되면 원래 모델과 `--visual-feedback`에 해당 그림 검토 회차 폴더 또는 그림만 반려된 장 검토 폴더를 지정합니다. 원인이 된 그림을 특정할 수 없으면 중단합니다. 새 경로에서 `figure-views`와 `behavior-review`를 다시 실행합니다. 이전 판정은 입력이 일치할 때만 재사용합니다.
- 사이트에서 실제 표시된 SVG의 유형과 문구를 검토한 SVG와 대조합니다. 좁은 화면과 넓은 화면에서 그림을 눌러 확대하고 닫은 뒤 원래 그림이 그대로 남는지 확인합니다. 대체 그림이 뜨면 성공으로 기록하지 않습니다.

절별 `visual_checks`는 한 항목당 주석 한 줄에 대응합니다. `focus`에 확인할 조건을, `require` 배열에 그 줄에서 반드시 보여야 하는 코드명이나 핵심 값을 지정합니다. 항목은 1~5개입니다. 형식 보완 때 문제가 된 칸만 교체하며, 단어 일치와 별도로 실제 의미와 소스를 검토합니다.

기술 검토에서 반려된 문구를 특정할 수 있으면 `--visual-feedback`과 함께 `--visual-fields FILE`을 씁니다. 예시 `{"transfer":[["notes",1],["events","send","result"]]}`는 transfer 절의 두 번째 주석과 send 결과만 고칩니다. 위치는 0부터 세며 반려된 모든 절을 지정합니다. 다른 문구와 동작 정의는 잠그고 다시 검토합니다.

## 독자별 통합 빌드

```sh
sdd --config writer.yaml behavior-build --repo . --template chapter.md --plan plan.json --tasks tasks.json --reader reader.yaml --technical technical.yaml --final final.yaml --out build/first
```

승인된 CLI, 컴파일 데이터베이스, Playwright와 Chromium을 준비합니다. 클래스 그림 추출이 필요 없는 환경에서는 `--skip-clang-uml`을 추가합니다. 소스는 커밋된 HEAD를 사용합니다. 새 결과 경로를 사용하세요. 계획의 `edition`, `scope_by_files: true`, 절별 `files`와 `visual_checks`가 필요합니다. 공통 헤더와 조건에 영향을 주는 파일을 해당하는 모든 절에 넣으세요. 공통 정책이나 필수 검증 조건이 바뀌면 새 기준판을 만듭니다.

- 같은 명령에 `--verify build/first`를 추가하고 `--out`을 새 경로로 바꾸면 새 모델 호출 없이 기존 그림과 판정, 독자별 문서 및 사이트를 확인합니다.
- 변경을 커밋한 뒤 `--reuse build/first`와 새 출력 경로를 사용합니다. 이전 그림의 검토 입력과 영수증을 다시 검사합니다. 절별 규칙과 근거가 같은 경우에만 이전 투영과 판정을 사용합니다. 전체 소스와 두 문서는 다시 검토합니다.
- 모델은 사건별 전후 값과 조건별 원문 인용을 생성합니다. 생성기가 순서와 인용을 검사하고 상태 변화와 조건별 결과를 그림과 상세 근거에 직접 표시합니다. 형식 보완은 해당 칸에 한정하고 기술 검토에서 그림을 반려하면 수정할 칸을 다시 선택합니다. 소스 검토의 반례는 해당 절의 사건과 함께 집필 단계로 되돌립니다. 보완 후 소스부터 다시 검토합니다. 최초 시도를 포함해 네 회차를 넘기거나 근거를 확인하지 못하면 실패합니다.
- `metrics.json`에는 실제 시간과 새 호출, 재사용, 실패를 남깁니다. `result.json`이 있는 성공판의 `site`를 열어 보세요. 자동 통과와 별도 사람 승인을 구분합니다.
- 내보낸 뒤 브라우저 검사에서 실패한 경우에만 같은 입력으로 `--check-render build/first/round-1`과 새 출력 경로를 지정해 원인을 확인합니다. 대상 회차의 검토 기록과 사이트를 다시 검사하며 기존 실패를 성공으로 변경하지 않습니다.

### UML 다이어그램

`behavior-build`는 새 동작 모델에 UML 선택 근거를 포함합니다. [표기 선택과 검토 기준](../../skills/camera-hal-sdd/figure-views.md#uml-우선-선택)을 참고하세요. 실제 SVG에서 `data-uml`로 상태 머신, 활동도, 시퀀스를 구별할 수 있습니다. 기존 원고와 이전 검토 결과는 그대로 보존하고, UML이 적용된 새 기준판을 별도 경로에 생성한 뒤 그 판부터 증분 검증하세요.

### 구조와 실행 환경 추가

계획의 선택 항목 `atlas`에 다음과 같이 프로젝트별 입력을 지정합니다. 경로는 입력 저장소 기준입니다. 각 항목은 독립적으로 생략할 수 있습니다. [지원 범위와 판정 기준](../../skills/camera-hal-sdd/figure-views.md#구조와-실행-환경)을 먼저 확인하세요.

```json
{
  "atlas": {
    "components": [
      {"name":"Sender","role":"제출","header":"src/Sender.h","source":"src/Sender.cpp","member":"port","operation":"send"},
      {"name":"Port","role":"전달","header":"src/Port.h"}
    ],
    "hierarchy":{"header":"src/Port.h","base":"Port","operation":"send"},
    "runtime":{"record":"run.txt","inputs":["src/Sender.cpp","probe.cpp"],"signal":"대기 건수","scope":"시험 프로그램이 제출 직후 기록한 표본입니다."}
  }
}
```

`run.txt`는 UTF-8 JSON입니다. `environment`와 `artifact`는 실제 실행 환경과 파일 이름입니다. `inputs`는 지정된 경로를 키로, Git blob 본문에 대한 SHA-256 소문자 64자 값을 값으로 갖는 객체입니다. `samples`는 [경과 마이크로초, 상태값] 쌍의 배열입니다. 노드 한도 이내에서 2~32개 표본과 최대 8가지 상태를 지원합니다. 화면에서 구별할 수 없을 정도로 시각이 가까우면 범위를 좁혀 다시 측정하세요.

독립적인 절의 집필과 그림 문구 작성에는 `--jobs` 한도를 적용합니다. 순차 실행이 필요한 환경에서는 `--jobs 1`을 지정하세요. 실행 순서와 관계없이 계획의 순서대로 조합하고 전체 문서를 대조합니다.

### 독자별 집필

- `sdd --config writer.yaml plan-paths --plan original.json --out paths`는 plan-menu의 장별 입력으로 전권 과업과 진입 장을 정리한 book.json을 만든다.
- `sdd --config writer.yaml reader-guides --plan paths/book.json --chapter SLUG --out guides`는 기존 원고의 명시적 절에 연결하는 독자별 안내를 만든다. --chapter는 반복할 수 있다. --cards로 같은 입력의 후보를 불러올 수 있다.
- `sdd --config writer.yaml reader-rewrite --reader reader.yaml --reviewer technical.yaml --sources sources.json --views views.json --out rewrite`는 두 독자의 장을 신입이 읽는 순서로 다시 쓴다. For Developers 장은 정의, 정상 동작, 이유, 예외 순서이고 For Vendors 장은 판단할 것, 필요한 개념, 정상 결과, 확인 방법, 할 일 순서이다. 어느 독자인지는 섹션의 메뉴 그룹으로 정한다. 원문에 있는 명령·출력·설정 블록은 글자 그대로 유지한다. 실험 환경과 결과, 시험의 통과와 건너뜀, 확인하지 못한 항목 같은 작업 기록은 본문·그림 설명·안내표에서 빼고 확인된 사실만 남긴다. `reader-guides`를 반영한 원고에 실행하며 안내표는 장의 끝으로 옮긴다. `--page`로 장을 고르고(반복 가능, 생략하면 두 독자의 장 전체) `--jobs`로 동시에 처리할 장 수를 정한다. `--sources`는 `{"장 ID": ["src/a.cpp:10-80"]}` 형식으로 이유와 용어의 근거가 될 소스 범위를 준다. 통과한 원고는 `rewrite/pages`, 새 순서에 맞춘 그림 배치는 `rewrite/views.json`, 판정은 `rewrite/rewrites.json`에 남긴다. 한 장이라도 통과하지 못하면 종료 코드 1을 반환한다. 중단된 실행은 같은 명령으로 이어간다. **시작하기**의 문서 안내는 다른 장의 첫 문단과 절 제목을 근거로 쓰므로, 두 독자의 장을 반영한 뒤 `--page index`처럼 직접 지정한다. 장 번호 대신 링크를 쓰고, 발행된 장 가운데 하나라도 링크가 빠지면 통과시키지 않는다. 용어의 뜻을 근거에서 찾지 못하면 용어집에 추가할 이름을 알리고, 그 말 때문에 독자가 막히거나 뜻을 지어낸 원고는 통과시키지 않는다.
- `sdd --config staged.yaml reader-routes --plan paths/book.json --evidence setup.txt --out routes`는 안내가 반영된 발행 장에서 독자별 시작 링크와 발행 현황을 만든다.
- `sdd --config writer.yaml plan-menu --plan paths/book.json --translate translator.yaml --out menu`는 실제 발행 대상의 메뉴와 번역을 내보낸다. --previous에는 이전 menu.json을 지정한다.
