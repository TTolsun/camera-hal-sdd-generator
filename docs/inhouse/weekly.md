# 기존 LLM Wiki로 네 저장소의 설계서 갱신하기

먼저 반입한 ZIP의 Python 환경에 프로젝트와 PDF 의존성을 설치하고 Playwright Chromium 및 승인된 로컬 Mermaid 사본을 준비합니다. 사내 미러와 네트워크 정책을 따르세요. Python 모듈이 cron에서도 보이도록 이 환경에 설치하세요.

```sh
python -m pip install '.[pdf]'
python -m playwright install chromium
```

`examples/inhouse-template`을 사내 분석 설정 디렉터리에 복사합니다. `sdd.review.example.yaml`을 `sdd.review.yaml`로 복사하고 두 설정의 실행기와 모델을 확인합니다. `sdd.yaml`의 paths.style과 site.mermaid_dir은 실제 규칙과 자산 디렉터리를 가리켜야 합니다. source.exclude는 저장소 이름을 접두어로 포함합니다. 두 CLI의 max_input_chars는 실행기 한도에 맞추세요. 공개 비교에서는 96000자를 사용했습니다.

- 기본은 `runner: opencode`, `command: [opencode-perm]`, 빈 model 및 args입니다. 표준 입력으로 프롬프트를 보내고 `run --format json`의 text, step_finish 및 오류 이벤트를 판별합니다. 세션을 이어 쓰지 않습니다.
- 사내 래퍼가 표준 입력과 단일 최종 응답을 지원할 때만 `command: [opencode-perm, -p]`로 설정합니다. 종료 코드 0과 표준 출력의 응답 스키마를 확인합니다. 이 모드에는 모델과 추가 인자를 지정하지 않습니다. 사용량 이벤트가 없으면 토큰 수를 알 수 없습니다.
- 두 방식 모두 사내 래퍼가 권한 제한을 지키는지 확인하세요. 명령 자동 승인이나 다른 도구 실행은 필요하지 않습니다. 실패해도 다른 CLI를 호출하지 않습니다.

## 첫 실행

weekly.yaml의 wiki는 기존 LLM Wiki의 편집된 Markdown 디렉터리를 가리킵니다. index.md, log.md, 변경된 페이지, 위키 링크를 우선합니다. 원본 자료나 Wiki를 수정하지 않습니다. 명시적 `ged@abcdef1234` 형태의 인용은 해당 커밋이 대상 브랜치에 포함되는지 검사합니다. 자유 형식의 커밋 설명을 검증된 사실로 사용하지 않습니다.

네 저장소의 경로를 지정하고 사내 동기화 절차로 develop을 먼저 갱신하세요. 기본은 로컬 refs/heads/develop입니다. 원격 추적 브랜치를 사용한다면 각 항목에 ref를 지정하세요. common은 공통, ged와 mcd는 vendor, aidl은 인터페이스입니다. 출력 경로는 소스와 Wiki 밖의 접근이 제한된 사내 공간으로 지정하세요.

```sh
python -m sdd.weekly /absolute/path/weekly.yaml
```

첫 실행은 최근 7일의 로그와 네 브랜치의 현재 트리를 사용합니다. 이후 각 저장소의 마지막 성공 커밋 이후를 읽습니다. 이전 커밋이 현재 브랜치의 조상이 아니거나 누락되면 중단합니다. 완전한 이력이 있는 복제본을 사용하세요. 한 저장소라도 바뀌거나 Wiki가 바뀌면 네 트리를 저장소 이름별로 묶어 임시 로컬 Git 커밋을 만듭니다. Wiki와 변경 이력은 조사 질문을 정하는 단서입니다. 원고는 실제 소스 구간으로 대조합니다. 템플릿의 `incremental: true`는 처음에는 전체를 생성합니다. 이후 기존 목차에서 이미 조사한 C/C++ 구현 파일만 바뀌고, 색인의 파일 목록과 심볼·포함 관계가 같고, 변경된 Wiki 페이지에 해당 기간의 커밋 인용이 있을 때 장별 재사용을 시도합니다. 그 밖의 경우 목차부터 다시 조사합니다. 이 옵션을 생략하면 기존 전권 발굴 방식을 사용합니다.

소스 창, 파일과 포함 헤더의 Git 객체, 설정·생성기·집필 규칙, 장별 과제를 대조합니다. 추가 조사로 근거가 바뀐 장은 다시 집필합니다. 변경 후보와 검증 실패를 혼동하지 마세요. 이전 검토 파일이 손상되면 중단합니다. 재사용한 장의 `reuse.json`과 이전 작업을 보관하세요. 번역도 한국어 원문과 이전 영어판 해시를 대조합니다. 전권 통합 검토, 분류, 다운로드 생성과 사이트 검사는 매번 진행합니다. 입력에 변화가 없으면 생성기를 호출하지 않습니다.

포함 관계와 심볼 탐색은 정적 단서입니다. 별도 프로세스의 런타임 동작이나 제품별 라우팅 변경을 모두 감지하지 못합니다. 전면 재조사가 필요하면 새 output 경로로 실행하세요.

history.json과 wiki-references.json에서 변경 범위를, wiki-coverage.json에서 읽지 못한 범위를 확인합니다. 출력에는 사내 소스와 로그가 들어 있으므로 외부로 보내지 마세요. 실패한 작업은 보존하고 current.json은 양국어 사이트 검증에 성공할 때만 교체합니다. 사람 승인과 사내 게시 절차는 별개입니다. 활성 제품 옵션이나 생성 코드가 필요한 경우 해당 커밋의 승인된 빌드 자료를 추가로 대조하세요. 이 명령은 Wiki에 적힌 빌드 명령을 실행하지 않습니다.

## 일주일에 한 번 실행

schedule.weekday는 일요일 0부터 토요일 6까지입니다. 현지 HH:MM과 IANA 시간대를 입력하고 아래 명령으로 CRON_TZ를 지원하는 cron용 항목을 출력합니다. 실제 설치는 사내에서 진행합니다. cron 환경의 PATH, 인증과 네 저장소 동기화도 확인하세요.

```sh
python -m sdd.weekly /absolute/path/weekly.yaml --print-cron
```

단일 저장소에서는 다음 명령으로 실행합니다. 공개 예제에서는 생성과 독립 검토 프로필을 별도 파일로 지정합니다.

```sh
python -m sdd.design_study --repo "$SOURCE" --commit "$SHA" --config writer.yaml --review-config reviewer.yaml --discover --full --bilingual --jobs 3 --writers 4 --out run
```

## 조사 질문과 발행 목차

전권 생성에서는 질문을 조사와 독자 시험에만 사용합니다. 예를 들어 ‘마지막 버퍼가 돌아오면 요청도 끝나는가?’를 조사한 장에는 ‘버퍼 반환과 요청 완료’라는 제목과 ‘요청 완료’라는 짧은 메뉴명을 붙일 수 있습니다. 첫 문단에서 예상과 다른 상황을 보여 주고 원인과 대안, 제약, 예외, 확인 범위를 설명합니다.

한국어 단독과 한영 전권 모두 다음 절차를 거칩니다.

- 장 주소와 그룹을 유지하고 그룹 안에서 선행 개념을 먼저 배치합니다. 장 안에서 절을 옮길 때 모든 절을 한 번씩 보존합니다.
- 편집자와 독립 검토자가 한영 메뉴의 의미, 장별 책임, 장·절 제목, 도입과 연결, 중복과 근거 보존을 대조합니다. 각 항목에서 그림의 분기와 생략 근거를 검토합니다. 고친 원고는 전권에서 다시 대조합니다.
- 한영판은 편집한 한국어 원고를 번역합니다. 메뉴와 장 이동, HTML과 다운로드에 같은 읽기 순서를 사용합니다.

원본 검토 기록은 장별 작업 폴더에 보존합니다. 최종 한국어는 `edited/`, 한영 메뉴는 `navigation.json`, 편집 계획과 판정, 최종 원고 해시는 `editing.json`에서 확인합니다. 전권 편집과 심사에는 원고와 교정 전후 대조 자료가 들어갈 수 있는 CLI 입력 한도가 필요합니다. 한도를 넘으면 일부 장을 생략하지 않고 중단합니다. 입력 한도는 집필과 독립 검토 설정에서 각각 지정하세요.

## 이전에 설명하던 조건을 유지하려면

`--decisions`를 추가하면 독자가 판단할 질문을 중심으로 설계서를 만듭니다. 소스만으로 시작할 수 있습니다. 기존 설계서가 있으면 `--prior`에 장별 Markdown 파일을 모은 디렉터리를 전달하세요. 디렉터리 바로 아래의 md 파일을 각각 한 장으로 봅니다. 한 언어만 사용하고 색인과 전권 합본은 빼세요.

```sh
python -m sdd.design_study --repo "$SOURCE" --commit "$SHA" --config writer.yaml --review-config reviewer.yaml --discover --full --decisions --prior previous --bilingual --jobs 3 --writers 4 --out edition
```

기존 원고에서 추출한 질문은 questions.json에, 배정 결과는 plan.json에 남습니다. 모든 이전 장이 한 번씩 배정되는지 검사합니다. 각 장의 locations.json에서 원문 위치와 찾지 못한 검색어를 확인하세요. 원문을 더 읽으면 expanded.json이나 reinvestigation.json에 근거 범위를 기록합니다. 검토를 통과해도 이전 질문이 모두 해결됐다는 뜻은 아닙니다.

컴파일러가 읽은 헤더를 알면 `--dependencies edges.json`을 추가할 수 있습니다. 동일 소스의 신뢰할 수 있는 빌드 환경에서 depfile 등으로 만든 파일을 사용하세요. source_commit은 전체 SHA이고 dependencies의 경로는 모두 저장소 루트 기준입니다. 시스템 헤더와 색인 밖의 생성 파일은 제외하세요.

```json
{"source_commit":"<full SHA>","dependencies":{"src/session.cpp":["include/session.h"]}}
```

이 입력은 관련 소스를 추가로 찾는 데만 씁니다. 파일 이름이나 컴파일 의존성만으로 동적 호출을 확정하지 않습니다. 제품별 매크로, 실행 중 활성 경로와 타이밍은 해당 빌드의 별도 대조가 필요합니다. 문서 생성기는 임의의 빌드 명령을 실행하지 않습니다.

## 별도 독자 시험

생성 전에 정한 문항을 `{"Q01":"첫 요청이 실패할 때 어떤 상태가 유지되는가?"}` 형식으로 보관하세요. 검토가 끝난 원고만 전달하고, 채점 파일은 이전 원고 디렉터리와 분리하세요.

```sh
python -m sdd.design_study.regression --book edition --questions frozen.json --review-config reviewer.yaml --out audit
```

scores.json과 grade-*.json에서 완전·일부·미해결을 확인합니다. 입력 한도를 넘으면 원문을 조용히 자르지 않고 중단합니다. 전권이 들어가는 승인된 검토 프로필과 빈 출력 경로를 사용하세요.
