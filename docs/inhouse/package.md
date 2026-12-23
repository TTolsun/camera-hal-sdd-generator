# 사내 반입 패키지 시작 안내

**[12월 19일 네 번째 사내 반입 릴리스](https://github.com/TTolsun/camera-hal-sdd-generator/releases/tag/inhouse-2026-12-19.4) 링크를 공유하세요.** 받은 ZIP을 풀고 무결성을 확인한 뒤 시작 프롬프트를 사내 에이전트에게 전달합니다. 설정과 계약은 에이전트가 실제 소스를 읽고 작성합니다. 이 패키지는 공개 테스트에서 검증한 생성기와 절차이며 사내 HAL 검증 완료를 뜻하지 않습니다.

| 지금 필요한 것 | 여기서 시작하세요 |
|---|---|
| 여러 저장소의 develop과 기존 LLM Wiki에서 설계서를 생성합니다. | [주간 실행과 OpenCode](weekly.md) |
| 빌드 없이 두 장을 자동 검토합니다. | [소스 조사와 자동 교정](compact-study.md) |
| 패키지를 받았습니다. | [반입 확인과 설치](#반입-확인과-설치) |
| 에이전트에게 작업을 맡깁니다. | [시작 프롬프트](#시작-프롬프트) |
| 어떤 순서로 실행합니까? | [실행 순서](#실행-순서) |
| 결과를 받아도 됩니까? | [품질 합격 기준](#품질-합격-기준) |
| 실패 후 어디서 다시 시작합니까? | [실패 시 복구](#실패-시-복구) |
| 결과를 인수인계합니다. | [완료 기록](#완료-기록) |
| 새 버전의 반입 파일을 만듭니다. | [패키지 재생성](#패키지-재생성) |

먼저 [소스만으로 시작하기](release-2026-12-19.md)를 확인하세요. Windows에서 압축을 풀 때 파일 경로가 너무 길면 C:\hal 같은 짧은 새 폴더를 사용하세요. 무결성을 확인한 뒤 소스 조사까지는 Python 표준 라이브러리만 사용합니다. 정밀 분석은 [첫 실행](02-first-run.md)에서 제품 하나를 선택한 뒤 진행하세요.

**사내 템플릿은 현재 페이지와 전체 문서의 PDF 다운로드를 기본으로 켭니다.** 동봉한 `requirements-inhouse.txt`로 PDF용 wheel을 준비하고, 아래 설치 절차에 따라 Chromium headless shell과 글꼴, 로컬 Mermaid를 빌드 환경에 갖추세요.

## 반입 확인과 설치

이 버전은 [LLM 그림 자동화](../concepts/site.md#사내-llm으로-초안-자동-생성하기)를 포함합니다. `src/sdd/generated_visuals.py`, `examples/inhouse-template/config/visuals.yaml`, `tools/evaluate_visuals.py`가 manifest에 포함돼야 합니다. 반입본에서 실제 승인 모델로 재시험하기 전에는 사내 모델 검증 완료로 기록하지 않습니다.

실제 호출은 [선택한 CLI의 시험 절차](cli-agents.md#공개-입력으로-재생성-시험)로 확인합니다. 실제 대상 문서는 운영 원고와 분리한 설정·출력 경로에서 생성·문서 검사·번역·사이트·반복 빌드를 수행하고 실행한 섹션과 미실행 범위를 기록합니다. `src/sdd/evaluate_pipeline.py`, `src/sdd/provenance.py`, `src/sdd/design_replay.py`도 반입본에 포함되지만 [전체 HTTP 비교 시험](contract-authoring.md#사내-llm-생성-시험)용이며 별도 요청 없이 CLI 시험 대신 사용하지 않습니다. 공개 mini HAL 시험은 사내 HAL 실행·전체 문서 검증·사람 승인을 대신하지 않습니다.

### GitHub에서 받기

`inhouse-2026-12-19.4` 릴리스의 ZIP과 체크섬을 같은 폴더에 받으세요. 정확한 생성기 커밋은 ZIP의 `IMPORT-MANIFEST.json`과 같은 릴리스의 `release-validation.json`에서 대조합니다. GitHub에 접속할 수 없는 사내망에는 승인된 반입 경로로 전달합니다.

| 파일 | 용도 |
|---|---|
| [camera-hal-sdd-inhouse-2026-12-19.4.zip](https://github.com/TTolsun/camera-hal-sdd-generator/releases/download/inhouse-2026-12-19.4/camera-hal-sdd-inhouse-2026-12-19.4.zip) | 생성기·가이드·스킬·설정 템플릿 |
| [START_PROMPT.txt](https://github.com/TTolsun/camera-hal-sdd-generator/releases/download/inhouse-2026-12-19.4/START_PROMPT.txt) | 사내 경로와 사용할 CLI, 허용 범위를 적는 공통 시작 프롬프트 |
| [camera-hal-sdd-inhouse-2026-12-19.4.zip.sha256](https://github.com/TTolsun/camera-hal-sdd-generator/releases/download/inhouse-2026-12-19.4/camera-hal-sdd-inhouse-2026-12-19.4.zip.sha256) | 반입 ZIP의 SHA-256 |
| [release-validation.json](https://github.com/TTolsun/camera-hal-sdd-generator/releases/download/inhouse-2026-12-19.4/release-validation.json) | 이번 반입본의 생성·무결성·실행 검증 기록 |

ZIP과 릴리스에는 이 문서의 [시작 프롬프트](#시작-프롬프트)에서 생성한 `START_PROMPT.txt`가 들어 있습니다. Hermes를 사용한다면 문서 생성·번역 CLI 입력란에 `hermes`를 적고 기존에 승인된 모델과 제공자 설정을 사용하세요. 릴리스 첨부 사본은 ZIP 안의 파일과 바이트가 같아야 합니다. `RELEASE_NOTES.md`와 전체 첨부 체크섬인 `SHA256SUMS.txt`도 함께 보관하세요. 이후 버전의 절차는 해당 버전의 안내를 기준으로 확인합니다. [최종 공개 평가 요약](records/deployed-reader-evaluation.md#최종-공개-배포본-재평가)은 GitHub에서도 바로 읽을 수 있습니다.

11월 14일 반입본은 스킬 v12와 같은 커밋의 생성기·가이드·템플릿을 포함합니다. 범용·Hermes 시작 프롬프트 모두 [질문 하나의 첫 실행](02-first-run.md)과 [파일럿](pilot.md)에 연결됩니다. 기존 11월 13일 릴리스의 `START_PROMPT_ISSUE251.txt`는 해당 릴리스와 함께 보존하며 이번 ZIP에는 별도 사본을 넣지 않습니다.

기존 반입본에 스킬만 덮어쓰지 말고 [같은 커밋으로 갱신하는 절차](../../skills/README.md#설치)를 따르세요. 이후 다른 커밋으로 직접 만든 패키지는 해당 `IMPORT-MANIFEST.json`의 `source_commit`과 동봉 스킬의 `metadata.version`으로 식별합니다.

GitHub가 자동 제공하는 `Source code (zip)`이나 일반 clone에는 반입용 `IMPORT-MANIFEST.json`과 대체 `AGENTS.md`가 없습니다. 그 상태에서 `verify_import.py`를 실행하면 검증할 수 없습니다. 저장소로부터 직접 준비하려면 승인된 준비 환경에서 사용할 생성기 커밋을 검토·고정한 뒤 [패키지 재생성](#패키지-재생성)을 실행하세요. 사내 에이전트는 생성된 반입 디렉터리에서 시작합니다.

ZIP 안의 `camera-hal-sdd-generator/START_HERE.md`가 입구입니다. `IMPORT-MANIFEST.json`에는 생성기 기준 커밋과 파일별 SHA-256이 있습니다. 함께 전달된 `.zip.sha256`과 ZIP 해시를 대조한 뒤 압축을 풉니다. 해시는 전달 중 변경을 검출하며 출처 인증을 대신하지 않습니다. 승인된 전달 경로의 파일·체크섬을 사용하세요.

Windows PowerShell에서는 다운로드 폴더에서 다음 명령으로 검사합니다. 불일치하면 압축을 풀지 말고 같은 릴리스의 파일을 다시 받습니다.

```powershell
$zip = 'camera-hal-sdd-inhouse-2026-12-19.4.zip'
$expected = ((Get-Content "$zip.sha256" -Raw).Trim() -split '\s+')[0]
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected.ToLowerInvariant()) {
    throw 'ZIP SHA-256 mismatch'
}
```

Linux에서는 `sha256sum -c camera-hal-sdd-inhouse-2026-12-19.4.zip.sha256`를 실행합니다. Windows 압축 해제는 짧은 경로와 긴 경로를 지원하는 도구를 사용하세요.

**의존성을 설치하거나 파일을 수정하기 전에** 압축을 푼 생성기 루트에서 실행합니다. Python 3.11 이상이 필요합니다.

```bash
python tools/verify_import.py
```

종료 코드 0과 `verified_files`를 기록합니다. 누락·변조·추가 파일이 있으면 깨끗한 디렉터리에 원본 ZIP을 다시 풀어 확인합니다. manifest를 수정해 통과시키지 않습니다. 이후 사내 작업은 아래처럼 별도 디렉터리에 둡니다.

```text
workspace/
  camera-hal-sdd-generator/   반입한 생성기와 가이드
  hal-camera-analysis/        사내 HAL 분석 전용 Git 체크아웃
  hal-sdd-project/            사내 설정·원고·근거·로그
  wheelhouse/                대상 환경에 맞게 승인·반입한 Python wheel
```

### 무엇이 들어 있고, 무엇을 따로 준비합니까?

| 포함 | 별도 준비 |
|---|---|
| 생성기 소스, 가이드, 스킬, 설정 템플릿, 공개 예제·테스트, 집필 규칙과 라이선스 | 사내 HAL 소스·제품 compile DB·생성 헤더·컴파일러·Git |
| 고정 커밋, 파일별 해시, `uv.lock`에서 만든 `requirements-inhouse.txt` | 대상 OS·CPU·Python에 맞는 Python 실행 환경과 wheel |
| CLI 선택 템플릿·로컬 덮어쓰기 예시, PDF 다운로드와 로컬 Mermaid를 켠 설정 | 선택한 CLI·모델 접근 권한, 승인된 Mermaid 배포본, Chromium headless shell·시스템 라이브러리·한글 글꼴 |
| 로컬 초안·품질·복구 절차 | 사람 검토자, 사내 게시·모델 접근 권한 |

이 ZIP만으로 폐쇄망 의존성 설치까지 완료되지는 않습니다. `.venv`나 다른 OS의 libclang 바이너리를 복사하지 않습니다. **대상과 같은 OS·CPU·Python 환경**의 승인된 준비 장비에서 다음 명령으로 wheel을 모으고, 별도 해시 목록과 조직의 라이선스 검토 자료를 함께 반입합니다. 지원 wheel이 없으면 대상 환경을 확인하고 준비를 중단합니다.

```bash
python -m pip download --only-binary=:all: --dest ../wheelhouse -r requirements-inhouse.txt
```

이 명령은 준비 장비에 설정된 패키지 저장소에 접속합니다. 사내 미러가 있으면 그 미러를 사용합니다. 반입 후에는 새 가상 환경에서 네트워크 없이 설치합니다.

```bash
python -m venv ../sdd-runtime
```

Linux에서는 `../sdd-runtime/bin/python`, Windows PowerShell에서는 `../sdd-runtime/Scripts/python.exe`를 사용합니다. 다음 `<PY>`는 선택한 실행 파일로 바꿉니다.

```text
<PY> -m pip install --no-index --find-links ../wheelhouse -r requirements-inhouse.txt
<PY> tools/run_sdd.py --help
```

`tools/run_sdd.py`는 동봉한 `src/`를 사용하고 CLI 종료 코드를 그대로 전달합니다. 생성기 자체를 pip로 설치할 필요가 없습니다. 기존 승인된 가상 환경도 사용할 수 있습니다. `uv`는 필수가 아니며 아래 실행표는 이 래퍼 기준입니다. 상세 가이드의 `uv run sdd`는 `<PY> tools/run_sdd.py`로 바꾸면 같습니다.

PDF용 Python 패키지도 `requirements-inhouse.txt`에 포함됩니다. 브라우저는 별도로 준비합니다. 대상과 같은 OS·CPU의 준비 장비에서 같은 requirements를 설치한 후 `PLAYWRIGHT_BROWSERS_PATH`를 반입할 디렉터리로 지정하고 `<PY> -m playwright install chromium --only-shell`을 실행하세요. 그 디렉터리를 복사한 뒤 빌드 계정의 `PLAYWRIGHT_BROWSERS_PATH`에 대상 경로를 지정합니다. [Playwright 브라우저 캐시 안내](https://playwright.dev/python/docs/browsers#managing-browser-binaries)

Mermaid는 승인된 tarball이나 사내 npm 미러를 사용해 설정 디렉터리의 `assets/mermaid/`에 준비합니다. PDF 렌더러는 여기에 동봉된 본체와 `chunks/`로 그림을 그립니다. 아래 명령에서 tarball 경로를 실제 반입 위치로 바꾸세요. [템플릿의 PDF 다운로드 준비](../../examples/inhouse-template/README.md#pdf-다운로드-준비)

```text
<PY> tools/run_sdd.py --config ../hal-sdd-project/sdd.yaml fetch-mermaid --tarball ../mermaid-11.12.0.tgz
```

## 시작 프롬프트

아는 값만 채우고 아래를 복사하세요. 스킬을 설치하지 않아도 파일을 직접 읽어 수행할 수 있습니다. 설치한다면 [스킬 안내](../../skills/README.md)를 따릅니다.

```text
반입한 생성기: <사내에 반입한 camera-hal-sdd-generator 절대 경로>
HAL 소스: <알고 있으면 사내 경로>
제품·빌드 변형: <알고 있으면 기입>
사내 설정 저장 위치: <사내 전용 경로>
허용된 모델·코드 열람·게시 대상: <없으면 로컬 초안까지만>
문서 생성·번역 CLI: <hermes | opencode | claude | codex; 기존 사내 설정을 유지하려면 명시>
사내 기본은 opencode 실행기와 opencode-perm 명령입니다. 기존 LLM Wiki와 여러 develop 저장소가 있으면 docs/inhouse/weekly.md를 먼저 읽고 승인된 사내 경로와 설정을 사용하세요.
모델·제공자·추론 인자: <선택한 CLI의 승인된 설정 또는 명시적인 실행별 값>
별도 근거 검토 설정: <승인된 설정 경로 또는 미확인>
빌드 없는 검토까지 요청한 경우 docs/inhouse/compact-study.md의 --compact --discover --samples 절차를 사용해. 검토가 실패하면 원고를 임의로 승인하지 말고 마지막 판정과 미완료 단계를 알려 줘.

생성기 저장소의 skills/camera-hal-sdd/SKILL.md를 읽고 적용해줘.
docs/inhouse/package.md에서 시작해 실행 순서와 품질 합격 기준에 따라
설정부터 계약 작성·검증·실패 복구 시험까지 수행해줘.
설정 예시만 만들거나 빈 계약을 사람에게 채우라고 넘기는 것으로 끝내지 마.

docs/inhouse/cli-agents.md에 따라 내가 선택한 CLI를 독립 실행해줘.
공개 기본 프로필을 사내에 강제하지 말고 기존 사내 선택을 유지해줘.
신규 환경에서 승인된 실행기가 정해지지 않았으면 모델 호출 전에 확인해줘.
실행기를 바꿀 때는 runner뿐 아니라 command·model·args도 함께 교체하고 최종 값을 확인해줘.
CLI 기본 모델을 쓰려면 model: "", 추가 인자가 없으면 args: [], PATH를 쓰려면 command: []로 지정해줘.
모델·제공자·인증은 선택한 CLI에서 설정하고 전역 기본값이나 현재 채팅 모델은 변경하지 마.
별도 근거 검토는 승인된 설정으로 분리 실행하고 한 CLI가 다른 CLI를 호출하게 하지 마.
CLI 누락·실패를 다른 CLI·직접 API·저장 응답·수동 원고로 대체해 성공이라고 보고하지 마.

먼저 python src/sdd/explore.py <소스 경로> --find <관심 식별자>로 위치와 미확인 범위를 알려줘.
위치만 확인할 때는 제품 빌드나 모델 호출을 시작하지 마.
환경에서 소스·제품 빌드·compile DB·생성 헤더·기준 커밋을 조사하고,
찾을 수 없는 필수 정보만 질문해줘. 나머지 독립적인 작업은 계속해줘.
처음에는 제품·빌드 변형·캡처 요청 경로 하나에서 질문 하나의 통과 조건을 고정해줘.
docs/inhouse/02-first-run.md와 스킬의 첫 실행·재개 절차를 따라 한도를 정한 뒤 generate --sections <ID> --plan-only로 계획을 확인해줘.
생성과 별도 승인 프로필의 audit-consistency, 로컬 사이트 확인을 마친 뒤 범위를 넓혀줘.
전권이 필요하다고 명시했을 때만 승인된 범위와 예산 안에서 docs/inhouse/release-2026-12-19.md와 docs/concepts/design-study.md를 따라 전권을 작성해줘.
같은 제품 커밋으로 python -m sdd.design_study --architecture를 실행하고 검토한 목차를 --book에 넘겨 --edit로 집필해줘.
전권 검토 후 python -m sdd.design_study.origins로 설계 문서와 변경 이력을 조사하고 당시 선택 이유와 현재 동작을 구분해줘.
대상 제품의 초기 목차와 승인된 근거가 있으면 sdd.design_study.concept_volume으로 중요한 설계 문제를 추가 탐색하고 sdd.design_study.story_volume으로 개요와 기존 장 전체를 다시 써줘.
문제와 제약, 실제 대안, 선택의 이유와 한계를 이어 읽도록 배치하고, 근거가 없는 대안이나 설계 의도는 만들지 마.
docs/concepts/camera-writing.md에 따라 실시간 카메라 영상은 Preview로 쓰고 문서 미리보기와 API 식별자는 보존해줘.
검토한 story.json과 book.md를 확인해줘. 한영 독자판이 있는 경우에만 publish_book에 같은 --repo, --origins, --navigation, --concepts, --stories를 전달해 별도 로컬 검토본을 확인해줘.
승인된 범위에 맞는 초기 목차나 근거가 없으면 누락된 입력과 완료한 단계를 기록해줘. 공개 예제의 커밋, 제품명, 경로를 사내 제품에 그대로 쓰지 마.
중단되면 실행 장부의 resume_argv와 원본 증거를 보존하고 새 호출과 검증된 재사용을 구분해줘.
누적 예산을 소진하면 추가 작업·예산이 승인된 경우에만 같은 작업 ID에서 예산을 조정하고 계획을 다시 확인해줘.
승인되지 않았다면 남은 일을 기록하고 멈춰줘. docs/inhouse/pilot.md의 절차를 따르고 실제 제품의 파일럿 판정은 사내 설정 저장소의 handoff.md에 남겨줘.
For Vendor는 기술 채택·연동·구현 담당자, For Developer는 신입·타팀 개발자를 대상으로 해줘.
왼쪽 메뉴는 독자 → 수행할 작업 → 문서 순서로 구성해줘. group은 유지하고 작업은 sections.yaml의 nav_section으로 지정해줘.
새 설정은 사내 템플릿의 분류를 사용하고, 기존 설정은 실제 문서 목적에 맞게 이전한 뒤 generate·export-site·verify-site로 재생성해줘.
Vendor 문서는 제품 개요(vendor-overview), 연동 가이드(vendor), 지원 범위와 검증(vendor-assurance)으로 나누고 각각 기능·강점, 구현 계약, 지원 조건·검증 근거를 설명해줘.
상세 계약은 vendor, 신입·타팀 개발자 문서는 developer를 사용하고, 첫 파일·진입점부터 요청 흐름,
증상별 코드 탐색과 수정 후 확인까지 따라갈 수 있게 안내해줘.
작성 맥락이 없는 새 에이전트에게 사이트만 주고 reader-quality.md의 읽기 과제를 수행하게 해줘.
답·코드 위치·관측값·다음 분기를 못 찾으면 보완 후 같은 배포본에서 재평가해줘.
동봉한 새 템플릿에서는 vendor-contract의 기본 주제를 사용해 첫 연동 가이드를 생성해줘.
first_run_inputs가 켜져 있으면 generate로 빈 LLM 주제의 질문과 발췌를 준비하고, 생성한 답변과 근거를 대조해줘. 기존 설정에서 직접 고른 근거는 유지해줘.
config/visuals.yaml에는 generation: llm 질문을 실제 근거와 연결해줘. 노드·화살표를 정답으로 미리 작성하지 마.
실제 모델 호출 영수증, 그림 근거·문서 배치, 별도 소스 변경 후 재생성과 실패 보존을 검증해줘.
최종 조립 문서의 독립 질문마다 그림을 점검하고 긴 설명·상태·순서·분기·책임·소유권에는 질문에 답하는 그림을 보완해줘.
짧거나 표로 충분하면 항목별 생략 사유를 남기고 페이지 전체 그림 수로 대신 판단하지 마.
docs/reference/visual-audit.md에 따라 원고와 최종 사이트의 판정·입력 지문·실제 검토 창·미검토 범위를 구분해줘.
요청 제출·완료·정지 경로를 먼저 연결한 뒤, 확인한 제품 범위에 확장해줘.
한 계약은 한 문서에서 자세히 설명하고 다른 문서는 요약과 링크로 연결해줘.

생성 원고와 HTML은 직접 고치지 말고 설정 또는 생성기에서 수정해줘.
소스에서 확인한 동작, 에이전트의 검토, 실기기 시험, 사람 승인을 구분해줘.
사람 승인이나 실행 결과를 만들어 내지 마. 승인 전 검증 가능한 일은 끝내줘.
기존 원고의 반복 문장 경고는 합격으로 간주하지 말고 impact --config-changes로 재생성 범위를 확인해줘.
공개 예제의 부분 재생성·response-bundle 기록은 사내 CLI 재현 성공 증거로 사용하지 마.
문서 사이의 완료·취소·소유권 설명과 실제 소스를 대조하고 남은 의미 오류를 기록해줘.
소스·설정·facts·원고·프롬프트·로그는 사내에만 보관해줘.
공개 libcamera 배포 지시는 사내 입력에 적용하지 마.

게시와 예약 설치는 이미 허용된 사내 대상·범위에서만 진행해줘.
대상이 없으면 검증된 로컬 산출물과 남은 게시 단계를 남겨줘.
끝나면 사내 설정 저장소에 handoff.md를 작성하고 단계별 완료 증거를 보고해줘.
장시간 작업은 docs/concepts/site.md의 watch-progress 절차로 감시하고 완료·명시적 중단 시 종료 표식을 남겨줘.
사내 진행 장부에 기준 커밋·build_id·항목별 판정과 근거·남은 발행 단계·다음 명령을 보존해줘.
재개할 때 기존 장부와 실행 중인 CLI를 먼저 확인하고 입력 동일성이 검증된 결과만 재사용해줘.
```

## 실행 순서

제품 하나·빌드 변형 하나·요청 경로 하나의 실제 적용 가능성을 확인할 때는 [파일럿 절차](pilot.md)에 따라 실행 전 기준과 단계별 증거를 고정합니다. 실제 입력이 없으면 준비 작업과 실제 사내 검증을 구분합니다.

**각 단계가 통과한 뒤 다음으로 이동합니다.** 생성기 루트에서 실행하며 `<CFG>`는 실제 사내 `sdd.yaml`의 절대 경로입니다. 명령과 종료 코드는 [CLI 참조](../reference/cli.md)가 기준입니다.

```mermaid
flowchart TD
  kit[ZIP 해시와 반입 파일 검사] --> env[의존성 및 승인 CLI 준비]
  env --> source[제품 설정과 소스 추출]
  source --> draft[질문과 근거 작성 및 생성]
  draft --> review[문서 및 항목별 그림 검토]
  review --> site[사이트와 복구 검증]
  site --> publish[허용된 사내 게시와 인수인계]
  review -->|미해결 항목| draft
```

그림은 설치부터 게시까지의 순서와 검토 실패 시 돌아갈 위치를 보여 줍니다. 각 관문의 명령과 통과 조건은 다음 표를 따릅니다.

| 순서 | 할 일과 실행 명령 | 다음 단계로 넘어갈 조건 |
|---|---|---|
| 1. 설정 | `examples/inhouse-template/`을 `../hal-sdd-project/`로 복사합니다. 환경과 최종 로컬 덮어쓰기를 확인합니다. | 소스 SHA·제품 변형·실제 DB 생성 명령·사내 경로가 정해졌습니다. |
| 2. 빌드 근거 | NDK-build면 `<PY> tools/run_sdd.py --config <CFG> compdb`를 실행합니다. 다른 빌드는 제품의 DB 생성 명령을 실행하고 `ndk_build.enabled: false`로 둡니다. | 제품과 같은 매크로·헤더·TU를 담은 DB가 있습니다. |
| 3. 환경·추출 | `doctor` → `extract` 순서로 실행합니다. 두 명령에도 `--config <CFG>`를 지정합니다. | 필수 환경 오류, 파싱 오류, 미해결 필수 진입점이 없습니다. |
| 4. 첫 질문과 근거 확인 | 새 템플릿으로 `generate --sections vendor-contract --plan-only`를 실행합니다. 실제 생성에서 구체화할 질문을 확인하고, 직접 작성한 계약은 [계약 작성 절차](contract-authoring.md)를 따릅니다. | 독자가 필요한 조건·예외·수명을 원고에서 확인합니다. |
| 5. 계획·생성·검토 | 첫 질문은 [호출 없는 계획과 한도 확인](02-first-run.md#5-호출-없이-계획을-확인한-뒤-질문-하나를-실행하기) 후 `generate` → `audit-docs` → 별도 승인 프로필의 `audit-consistency`를 실행합니다. | 계획의 실행 설정·범위·한도를 확인했고, 자동 검사와 독립 근거 대조에 미해결 필수 계약이 없습니다. |
| 6. 로컬 사이트 | `fetch-mermaid --tarball <승인된 파일>`로 자산을 준비한 뒤 `export-site` → `verify-site`를 실행합니다. | 내부 링크 오류 0, manifest 검증 성공, 외부 자산 의존 없음 또는 승인된 사내 자산입니다. |
| 7. 독자·복구 시험 | 아래 품질 기준으로 대조하고 별도 시험 사본에서 반복·실패 보존·수정 후 재개를 확인합니다. | 자동 검사와 의미 검토의 증거, 실패 전후 해시가 있습니다. |
| 8. 인수인계·게시 | `handoff.md`를 작성합니다. 허용된 사내 게시와 승인 절차가 있으면 수행하고 원격 해시를 대조합니다. | 로컬 완료·게시·사람 승인·실기기 시험을 각각 보고합니다. |

처음에는 [첫 연동 가이드 생성](02-first-run.md)으로 계획·생성·재개를 검증합니다. 기존 반입 버전에는 해당 버전의 안내를 사용하세요. 제품 범위를 넓힐 때는 [에이전트 가이드](agent.md)를 따릅니다.

## 품질 합격 기준

**자동 검증 합격과 내용·운영 인수 합격을 구분합니다.** 아래 필수 기준을 모두 만족한 경우에만 검토 가능한 로컬 문서가 완성된 것으로 표시합니다. 실제 소스가 없는 경계는 담당자와 범위를 정하고 미검증이라고 남깁니다.

| 관문 | 합격 증거 | 불합격 예 |
|---|---|---|
| 입력·추출 | 소스 SHA, 제품·ABI·변형, TU·모듈 범위, 파싱 오류 0, 필수 진입점 누락 0 | 다른 변형의 DB·헤더로 오류만 없앴습니다. |
| 계약 | 두 `reader_profile`의 필수 질문에 답변과 유효한 발췌·해시·covers가 있습니다. | 색인이나 실행 확인 항목만으로 필수 답변을 대체했습니다. |
| 의미 | Vendor는 기능·강점의 근거·연동 순서와 책임·지원 제약 및 입력·소유권·완료·실패·실행 한계를, 신입·타팀 개발자는 첫 진입점에서 요청과 결과를 따라가고, 증상별 확인 코드·수정 범위·검증 조건을 찾습니다. 수명·동시성 근거도 대조합니다. | 재진입, 종료 후 사용, 제출 반환 전 콜백, 매크로 조건을 누락했습니다. |
| 읽기 | 한 계약의 상세 설명은 한 문서가 맡습니다. 결론을 먼저 읽고 필요한 근거만 펼쳐 확인할 수 있습니다. | 문장을 줄이면서 조건·예외를 삭제하거나 다른 문서에 상세 내용을 복제했습니다. |
| 독립 읽기 | 사이트만 받은 평가자의 과제별 답·URL·관측값·다음 분기와 전후 build_id, 보완 후 재평가 기록이 있습니다. | 작성자 설명이나 외부 소스로 답을 채웠고, 구성 실패·완료 누락·정지 문제의 조사 위치를 못 찾았습니다. |
| 자동·사이트 | generate·audit-docs·verify-site의 종료 코드와 보고서, 깨진 링크 0, 전체 manifest 해시 일치 | `needs-review`나 실패를 숨기고 성공 요약만 남겼습니다. |
| 메뉴 재현 | 사내 설정의 group·nav_section과 생성한 사이트의 독자 → 작업 → 문서 배치가 일치합니다. 반입한 생성기와 설정만으로 같은 메뉴를 다시 생성합니다. | 공개 HTML만 복사하거나 기존 사내 설정의 이전을 생략했습니다. |
| 반복·복구 | 같은 입력의 manifest가 같고, 실패 시험에서 기존 원고·사이트가 보존되며 수정 후 재개됩니다. | 해시 비교 없이 보존됐다고 주장하거나 상태·승인 장부를 삭제했습니다. |
| 화면 | 넓은 화면·390px 화면, 메뉴·검색·근거 접기와 이동·그림 확대·Escape를 조작한 기록이 있습니다. | HTML 검사만 하고 실제 화면 조작도 통과했다고 기록했습니다. |

자세한 읽기 과제는 [독자별 품질](../concepts/reader-quality.md), 화면 동작은 [사이트 계약](../concepts/site.md), 집필은 [style/README.md](../../style/README.md)가 단일 기준입니다. 결과를 바꾸는 의미 오류·필수 누락·끊어진 근거는 해결 전 합격 처리하지 않습니다. 경미한 편집 항목은 영향·담당자·후속 조치를 남깁니다. 실제 ADHD 독자의 이해도는 측정하지 않았으므로 보장하지 않습니다.

사내 게시 완료에는 허용된 목적지, 조직의 승인 정책, 게시된 산출물의 해시 대조가 추가로 필요합니다. 사람 승인과 실기기 결과는 자동 검사나 에이전트 평가로 대신하지 않습니다.

## 실패 시 복구

**실패한 단계 이후로 진행하지 말고, 직전 정상 결과와 현재 증거를 보존합니다.** [문제 해결의 공통 복구 절차](troubleshooting.md#공통-복구-절차)가 기준입니다.

| 막힌 지점 | 돌아갈 단계 |
|---|---|
| ZIP 무결성·의존성 | 원본 ZIP 재확인 → 대상 OS·CPU·Python과 wheel 확인. 제품 소스를 바꾸지 않습니다. |
| 생성·검토 CLI 중단·실행별 호출 또는 시간 한도 | [실행 장부와 재개 명령](02-first-run.md#6-결과를-확인하고-중단-지점에서-재개하기)을 확인합니다. 원인을 해결한 뒤 같은 입력과 `resume_argv`로 재개하고 새 호출과 재사용을 기록합니다. |
| 누적 `publication.budget` 소진 | 기존 한도로는 더 호출할 수 없습니다. 추가 작업·예산이 승인되면 같은 작업 ID와 장부를 유지한 채 예산을 조정하고 계획을 다시 확인한 뒤 재개합니다. 승인되지 않았으면 남은 일을 기록하고 멈춥니다. 작업 ID나 장부를 지워 누적 한도를 초기화하지 않습니다. |
| compile DB·헤더·진입점 | 실행 순서 1~3. 제품 빌드 근거를 고쳐 다시 추출합니다. |
| 필수 답변·근거 해시·서로 다른 커밋 | 실행 순서 4. 이전 설명과 바뀐 소스를 대조한 뒤 추출·계약·생성을 함께 갱신합니다. |
| 중복·한도·깨진 링크·자산 | 실행 순서 5~6. 설정 또는 생성기를 수정하고 다시 생성합니다. |
| update의 범위 검토·기준 이력 변경 | [갱신 복구](troubleshooting.md#갱신-update). 기존 상태를 보존한 새 설정에서 기준을 재설정합니다. |
| 사람 승인·게시·원격 불일치 | 검증된 로컬 결과와 기존 게시본을 유지하고 승인 또는 게시 단계만 재개합니다. |

## 완료 기록

사내 설정 저장소에 [handoff 템플릿](../../examples/inhouse-template/handoff.md)을 채웁니다. 실행 명령·종료 코드·로그, 입력 SHA, 역할별 답변, 반복·실패 전후 파일 해시, 화면 증거와 남은 결정의 경로를 적습니다. 체크 표시만 남기지 않습니다. `build/`와 승인 장부의 백업·복구 위치도 기록합니다.

## 운영용과 개발용 구성

기본 CLI는 운영용(`--profile runtime`) ZIP을 만듭니다. 생성기, 검증 도구, 사내 설정 예제, mini-hal, 집필 규칙과 필요한 사용 안내를 포함합니다. 공개 검증용 예제와 전체 회귀 테스트가 필요하면 `--profile developer`로 이전 구성을 만들 수 있습니다. 기존 Python 함수 `build()`는 명시하지 않으면 개발용을 만듭니다. 두 구성 모두 반입 전 무결성을 확인하세요.

기존 설치를 교체할 때는 새 디렉터리에 풀고 `tools/verify_import.py`로 검사한 뒤 별도로 관리하는 프로젝트 설정과 출력 경로를 연결하세요. 양쪽의 프로필은 `IMPORT-MANIFEST.json`의 `profile`에서 확인합니다. 기존 설정 파일과 Wiki를 덮어쓰지 마세요. 생성기 버전이 달라지면 주간 검토 대상이 넓어질 수 있습니다.

## 패키지 재생성

모든 프로필은 ZIP 최상위에 사내용 작업 지시서 `START.md`와 짧은 `START_PROMPT.txt`를 자동으로 포함합니다. 압축을 풀고 두 문서와 `camera-hal-sdd-generator/`를 함께 유지하세요. 먼저 생성기 폴더에서 `python -B tools/verify_import.py`로 두 문서와 생성기를 검사합니다. 첫 실행에는 최상위 프롬프트를 복사해 사용하세요. 생성기 폴더 안의 긴 프롬프트는 상세 참고용입니다.

릴리스 담당자는 같은 커밋의 `tools/inhouse-start/` 원본을 사용합니다. 지시서에 들어갈 커밋과 생성기 파일 수는 빌드 시 결정됩니다. 새 폴더에서 검증한 ZIP과 해당 체크섬을 함께 게시하고 내려받은 ZIP도 다시 검사하세요. 사내에서 작성한 설정이나 프롬프트 사본은 첨부하지 않습니다.

공개 생성기 관리자는 검토·커밋한 버전에서 다음 명령으로 ZIP과 체크섬을 만듭니다. 작업 트리의 미커밋 파일은 포함하지 않습니다. 사내 설정·산출물을 추가한 저장소에서 공개 반입 패키지를 만들지 않습니다.

```bash
python tools/build_inhouse_package.py --ref HEAD --profile runtime --out build/import/camera-hal-sdd-inhouse.zip
```

같은 커밋은 같은 파일과 ZIP 해시를 만듭니다. 기존 ZIP을 덮어쓰지 않으므로 새 출력 이름을 사용합니다. Git 이력·원격, 로컬 설정·로그·facts·생성 원고, 호스트 가상 환경과 공개 배포용 에이전트 지시는 제외합니다. 루트 `AGENTS.md`는 반입 환경용 지시로 대체하며 원본 위치를 manifest에 기록합니다. 개발용에만 공개 예제의 작은 시험 요약을 포함합니다. docs/libcamera/records와 docs/inhouse/records의 과거 평가 자료, 예제의 압축 파일과 로그, 깊은 경로에 있는 과거 모델 응답·프롬프트 묶음은 제외합니다. 문서가 이 제외 기록을 가리키는 상대 링크는 패키지 안에서만 같은 소스 커밋의 공개 저장소 URL로 바꾸고, 바꾼 파일과 개수를 manifest의 `pinned_public_links`에 기록합니다. 저장소의 원본 문서는 상대 링크를 유지하므로 링크 검사가 그대로 적용됩니다. 과거 실험 전체 재현에는 원래 공개 저장소의 보관 자료가 필요합니다. 개발용의 공개 예제와 회귀 소스는 참고 자료이며 사내 계약 답변의 대체물이 아닙니다.


## 이 패키지에서 확인한 범위

LLM 그림 자동화 버전은 Git 이력이 없는 실제 ZIP에서 Local Qwen을 호출해 공개 소스 조건 변경 전후의 그림·원고·사이트를 검사합니다. 입력 지문 변경, 새 실제 응답 사용, 오래된 그림 게시 차단과 기존 사이트 보존도 확인합니다. [시험 범위와 실제 실패 기록](records/llm-visual-replay.md)을 읽고, [이전 그림 반입 시험 기록](https://github.com/TTolsun/camera-hal-sdd-generator/releases/download/inhouse-2026-10-25-visuals/visual-replay-report.json)에서 해당 버전의 결과를 대조하세요.

최초 반입 패키지 검증에서는 공개 mini HAL의 기존 검증 입력으로, ZIP을 공백이 있는 다른 경로에 풀어 동봉한 생성기를 실행했습니다. 반입 파일 해시와 안내 문서의 로컬 링크를 검사했고 doctor·generate·audit-docs·export-site·verify-site가 통과했습니다. 반복 manifest는 같았고, 필수 답변을 제거한 시험에서는 생성·사이트 반영이 차단되면서 기존 파일 123개가 보존됐습니다. 설정을 복구한 뒤 같은 명령으로 정상 재개했습니다.

독자 기준 수정 뒤에도 ZIP을 별도 경로에 풀어 동봉한 생성기와 Vendor·Developer 계약으로 generate·audit-docs·export-site·verify-site를 다시 실행했습니다. 현재 독자 기준과 공개 검증 범위는 [수정 기록](records/developer-reader-correction.md)에 있습니다.

이후 공개 배포 문서만 읽은 새 에이전트가 발견한 진단·근거 탐색 장애와 보완 결과는 [독립 읽기 시험](records/deployed-reader-evaluation.md)에 있습니다. 사내에서도 같은 과제를 제품 문서로 다시 수행해야 합니다.

패키지 회귀는 같은 커밋의 ZIP 동일성, 미커밋·로컬 산출물 제외, 파일 변조·누락·추가 차단, 복구 후 성공, 다른 작업 디렉터리에서의 실행과 실패 종료 코드 보존을 검사합니다. 실제 압축 해제 중 발견한 Windows 긴 경로 문제는 반입에 필요하지 않은 과거 모델 원시 실행 자료를 제외해 해결했습니다.

이 시험은 기존 Windows Python 환경과 이미 검증한 공개 facts·계약을 사용했습니다. 새 사내 계약 작성, 사내 OS별 폐쇄망 의존성 설치, 제품 툴체인·ABI·실기기·사내 게시를 수행한 결과는 아닙니다. 사내 에이전트는 위 합격 기준을 해당 제품으로 다시 확인해야 합니다.

과거 전체 문서 생성·번역·사이트 비교 시험의 입력, 실패와 재사용 범위는 [Local Qwen 전체 문서 시험](../libcamera/records/qwen-full-pipeline.md)에 기록합니다. 선택한 CLI 운영 경로와 직접 HTTP 비교 시험, 공개 시험과 사내 적용 결과를 구분하세요.
