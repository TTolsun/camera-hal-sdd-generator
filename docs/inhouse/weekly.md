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

첫 실행은 최근 7일의 로그와 네 브랜치의 현재 트리를 사용합니다. 이후 각 저장소의 마지막 성공 커밋 이후를 읽습니다. 이전 커밋이 현재 브랜치의 조상이 아니거나 누락되면 중단합니다. 완전한 이력이 있는 복제본을 사용하세요. 한 저장소라도 바뀌거나 Wiki가 바뀌면 네 트리를 저장소 이름별로 묶어 임시 로컬 Git 커밋을 만듭니다. Wiki와 변경 이력은 조사 질문을 정하는 단서입니다. 원고는 실제 소스 구간으로 대조합니다. 변경 시 전권을 새로 검토하므로 일부 장만 바뀐 주에도 비용이 들 수 있습니다.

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
