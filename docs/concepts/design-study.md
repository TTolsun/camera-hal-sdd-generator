# 사례로 설계 원리를 설명하는 실험

카메라 두 대를 설정했는데 목록에는 한 대만 보입니다. 장치를 더 찾아야 할까요, 각 카메라가 목록에 들어가는 조건을 확인해야 할까요? 이 실험에서는 같은 증상을 설명하는 원고를 쓰고, 원고만 읽은 독자가 다음 확인 지점을 고르는지 시험합니다.

## 실행 전

프로젝트에 승인된 집필 설정과 독립 검토 설정을 별도 파일로 준비하세요. 두 파일 모두 `agent.kind: cli`가 필요합니다. 집필 설정에서 `paths.style`이 가리키는 디렉터리에 집필 규칙 `README.md`가 있어야 합니다. 공개 예제는 두 역할 모두 Codex CLI의 gpt-6.1-terra와 high를 사용합니다. 사내 설정과 결과는 사내 환경에 보관하세요. 출력에는 원본 소스, 프롬프트와 CLI 기록이 포함됩니다.

## 파일과 주제를 정하지 않고 목차 만들기

분석할 Git 저장소와 커밋 전체 해시를 지정합니다. 두 설정의 `agent.runner`를 명시하세요. 탐색은 집필 설정의 `source.exclude`를 따릅니다. 승인된 CLI가 색인과 선택한 소스 발췌를 받으므로 대상 저장소, 제외 경로, 실행기와 모델 제공 환경을 먼저 확인하세요.

```sh
uv run python -m sdd.design_study --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --commit cc00c9690257ca82f311a62af3a7c5d7056cfe3b --discover --jobs 3 --rounds 2 --out build/map-01
```

1. `inventory.json`은 지정한 커밋에서 추적하는 전체 파일을 분류합니다. 일반 C/C++ 소스에서 심볼과 헤더 연결 후보를 찾습니다. 별도 문서, 심볼릭 링크, 15만 자를 넘는 파일과 제외 경로는 사유별로 기록합니다. 작업 중인 파일이나 하위 모듈 내부는 읽지 않습니다. 컴파일 조건과 실제 호출 여부는 별도 검증이 필요합니다.
2. `routes.json`에는 CLI가 파일 색인을 보고 고른 조사 질문과 식별자가 있습니다. 색인이 크면 나누어 조사합니다. `selection.json`에는 저장소 전체에서 우선 조사할 질문을 최대 다섯 개까지 고르고 나머지는 보류한 결과를 기록합니다. 번호는 0부터 시작합니다.
3. 각 질문에서 파일을 최대 네 개 선택합니다. `group-*/ranges.json`은 실제 읽은 구간입니다. 원문 첫 문자가 0이고 끝 위치는 포함하지 않습니다. 긴 파일의 발췌 사이에는 생략 표시를 넣습니다. `concepts.json`에 원리와 사례, 적용 한계와 원문에서 확인한 구절을 남깁니다. 인용 일치만으로 설계 해석이 맞는지는 판단할 수 없습니다.
4. `plan-*/outline.json`은 장마다 담당 개념, 먼저 읽을 장, 다음 장으로 넘어갈 이유와 독자 시험을 담습니다. 각 개념을 한 장에 배정하거나 보류 이유를 기록합니다. `review.json`에서 별도 CLI의 검토 결과를 확인하세요. 검토에서 반려된 경우 `--rounds 2`이면 같은 개념으로 한 번 다시 기획합니다.
5. 통과하면 `outline.md`와 장별 입력 `chapter-01.json` 등이 생깁니다. 번호는 1부터 시작합니다. 아래처럼 한 장을 집필하세요. 앞서 인용한 구절을 중심으로 소스를 다시 읽고 별도 과제로 검증합니다. 소스 커밋이 바뀌면 새 출력 경로에서 다시 탐색해야 합니다.

```sh
uv run python -m sdd.design_study --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --commit cc00c9690257ca82f311a62af3a7c5d7056cfe3b --study build/map-01/chapter-01.json --rounds 2 --out build/first-chapter
```

`--jobs`는 질문별 개념 분석의 동시 실행 수입니다. 기본값은 1이고 최대 4입니다. 전체 색인과 심층 분석의 범위는 다릅니다. 선택하지 않은 구현이나 발췌 밖의 동작은 미검토 상태입니다. CLI 요청이 한도를 넘으면 중단합니다.

## 구성 요소 사이의 관계를 추가로 조사하기

요청을 보관하는 객체를 찾았더라도 누가 실제로 요청을 제출하는지, 시작에 실패하면 어떻게 되는지는 더 살펴봐야 합니다. `--architecture`로 실행하면 위의 초기 탐색을 수행한 뒤, 목차를 짜기 전에 이런 질문을 찾습니다.

```sh
uv run python -m sdd.design_study --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --commit cc00c9690257ca82f311a62af3a7c5d7056cfe3b --architecture --gap-passes 2 --jobs 3 --rounds 2 --out build/architecture-01
```

1. 처음 찾은 각 개념을 한 구성 요소의 책임에 배정합니다. 관계마다 방향과 적용 조건을 적고 양쪽 구성 요소의 개념을 근거로 연결합니다. `integration/model.json`에서 첫 설명과 미해결 질문을 확인할 수 있습니다.
2. 한 차례에 질문을 최대 세 개까지 조사합니다. 검색어, 심볼, 헤더 연결과 기존 근거의 위치를 고려해 후보를 최대 24개로 좁힙니다. CLI가 질문마다 파일을 최대 세 개 고르고, 앞선 조사에서 읽지 않은 구간에서 원리를 한 개까지 추가합니다. 같은 차례의 질문은 같은 구간을 독립적으로 읽을 수 있습니다. `--jobs`로 동시 실행 수를 조절합니다.
3. 새 근거를 통합해 설명과 질문을 다시 정합니다. 질문이 없거나 새 개념을 얻지 못하면 중단합니다. `--gap-passes`는 기본 1회, 최대 2회입니다. `integration/pass-*/result-*.json`은 후보와 읽은 구간, `integration/coverage.json`은 누적 구간과 질문별 성과, 남은 의문, 탐색 종료 사유를 담습니다. 탐색이 끝나도 미확인 영역은 남을 수 있습니다.
4. 독립 CLI가 인용 주변의 소스와 설명, 그림을 대조합니다. `--rounds 2`이면 지적을 반영하고 한 번 더 검토합니다. 아키텍처 모드에서만 설명과 목차 각각 최대 4회까지 지정할 수 있습니다. 기본값은 1회이며 통과한 단계는 반복하지 않습니다. 반려가 계속되면 `integration/check-*/review.json`을 남기고 목차 기획 전에 중단합니다. 자동 검토 범위는 발췌에 한정됩니다.
5. 통과한 설명은 `architecture.md`, 전체 개념과 관계, 조사 이력은 `architecture.json`에 저장합니다. 이 모드의 목차에서 개념 번호는 추가 조사까지 반영한 `architecture.json`의 `concepts` 배열에서 1부터 셉니다. 최상위 `concepts.json`에는 초기 개념만 있습니다. 목차는 별도 검토하며, 각 장을 집필할 때 관련 책임과 조건, 남은 질문을 배경으로 주고 장별 소스에서 다시 확인합니다.

## 설계서 전체를 집필하고 검토하기

위의 `--architecture` 결과 디렉터리를 그대로 보관하세요. 검토에 사용한 입력과 판정, 추가 조사 범위, 목차와 장별 파일이 필요합니다. 같은 커밋과 제외 설정으로 새 출력 경로에 실행합니다.

```sh
uv run python -m sdd.design_study --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --commit cc00c9690257ca82f311a62af3a7c5d7056cfe3b --book build/architecture-01 --jobs 4 --rounds 4 --book-passes 4 --out build/book-01
```

1. 검토를 통과한 아키텍처와 목차를 대조하고 모든 장의 인용 위치에서 원문을 확인합니다. 각 장은 전체 목차와 장별 주제를 공유하고 담당 개념의 원리와 사례, 적용 한계를 전달받습니다. 집필자는 장별 발췌를 근거로 설명합니다. 독자 시험 과제는 집필 입력에 넣지 않습니다.
2. `--jobs`개 장까지 병렬로 집필합니다. 독립 CLI가 원고만 읽고 과제를 풀며, 별도 호출에서 답변과 원고, 그림을 소스에 대조합니다. `--rounds`는 장을 집필할 때마다 허용할 시도 수입니다. 기본 1회, 전권 집필에서는 최대 6회입니다. 연결이 끊긴 그림도 한 번의 시도로 셉니다. 노드 한도 초과와 CLI 오류는 실행을 중단합니다.
3. 모든 장이 통과하면 검토 CLI가 전체 원고와 목차, 아키텍처를 한 번에 읽습니다. 조건을 달리한 사례와 불필요한 반복을 구별하고, 같은 조건에서의 모순과 장별 목표를 이해하는 데 필요한 설명의 누락을 찾습니다. 전체 입력이 한도를 넘으면 검토를 중단합니다.
4. 지적받은 장에 직전 원고와 비교 대상 장을 전달하고 소스를 다시 분석합니다. 수정한 장의 독자 시험과 소스 대조를 반복하고, 그대로 둔 장까지 포함해 전권을 다시 검토합니다. `--book-passes`는 최초 검토를 포함해 기본 2회, 최대 6회입니다. 1회로 지정하면 전권 검토 후 수정 없이 종료합니다.

`pass-*/chapters.json`은 장별 판정과 원고 위치, `pass-*/review.json`은 전체 검토에서 읽은 장과 수정할 이유를 담습니다. 검토를 마치지 못하거나 지적이 남으면 완성본을 만들지 않습니다. 통과하면 `book.md`에 목차와 설계 그림, 장별 본문을 모으고 `book.json`에 소스 커밋과 최종 원고의 해시를 기록합니다. 자동 검토는 장별 소스 발췌에 한정됩니다. 공개 전에는 내부 검토 자료와 독자용 문서를 구분하세요.

## 직접 고른 사례로 두 조건 비교하기

[가상 카메라](../../examples/libcamera/studies/pipeline.json)와 [요청 완료](../../examples/libcamera/studies/request.json)의 입력 목록을 참고하세요. `goal`은 집필 목표, `tasks`는 집필 후 독자에게 줄 서로 다른 과제입니다. 소스 전용 실험에서는 질문에 정답이나 프로젝트별 해설을 넣지 마세요. `files`에는 같은 Git 저장소의 C/C++ 파일을 지정합니다. `references`에는 같은 커밋의 비교 문서를 지정하며 소스 전용 실험에서는 생략할 수 있습니다.

```sh
uv run python -m sdd.design_study --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --commit cc00c9690257ca82f311a62af3a7c5d7056cfe3b --study examples/libcamera/studies/pipeline.json --mode source --rounds 2 --out build/pipeline-source-01
```

같은 입력에서 `--mode assisted`와 새 출력 경로를 지정하면 분석 때부터 대조 문서를 함께 읽습니다. `source`는 별도 문서를 집필 이후 비교에만 사용합니다. 코드 주석과 모델의 사전 지식은 남습니다. 두 조건 모두 기술 검토자는 지정된 소스만 근거로 판정합니다.

## 설계 결정을 조사하고 한 권으로 편집하기

위의 `--book` 명령에 `--edit`를 추가하고 새 출력 폴더를 지정하세요. 첫 장의 문제를 어떤 사례로 풀고 마지막 장에서 무엇을 판단할지 먼저 정합니다. 장마다 중심 개념과 설명 방식, 다음 장으로 이어질 질문을 `edition.json`에 기록합니다.

장별 `decisions.json`에서 구현이 택한 방식과 제약, 대안의 비용을 확인하세요. 문서에 명시된 이유와 조건부 해석을 구분합니다. 근거가 부족하면 그 장의 해당 집필 회차에서 우선순위가 가장 높은 질문 하나를 골라 같은 커밋에서 최대 세 파일의 미검토 구간을 찾습니다. `search.json`은 추가로 읽은 범위와 남은 한계를, `evidence.json`은 실제 대조한 전체 발췌의 위치와 해시를 담습니다. 추가 근거가 있으면 분석과 설계 판단을 다시 합니다.

전권 검토에서 다른 장과 대조하라는 지적을 받으면 그 장에서 조사한 구간을 같은 커밋에서 다시 읽습니다. 현재 장에서 이미 읽은 부분을 빼고 검토 의견과 관련된 발췌를 최대 세 개까지 고릅니다. 선택한 범위와 조사 한계는 `cross-check.json`에 남깁니다. 다른 장의 서술은 근거로 쓰지 않습니다.

장별 검토가 반복되면 앞서 받은 지적을 모아서 다음 수정에 전달합니다. 장별 시도 한도를 소진해도 수정 의견과 남은 편집 회차가 있으면 해당 장만 다시 씁니다. 이때도 `--book-passes` 한 회를 사용합니다. 모든 장이 통과하면 전권을 읽고 사례 연결, 중복, 모순, 근거를 넘어선 해석을 검토합니다.

## 변경 이력에서 설계 이유 찾기

마지막 버퍼가 돌아왔는데 왜 요청 완료를 따로 알릴까요? 지금 실행되는 코드는 두 시점이 다를 수 있다는 사실을 보여 줍니다. 두 시점을 한데 묶었을 때 어떤 문제가 생겼는지는 변경 기록과 설계 문서에서 찾습니다.

```sh
uv run python -m sdd.design_study.origins --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --commit cc00c9690257ca82f311a62af3a7c5d7056cfe3b --book build/book-edited --out build/origins-01 --jobs 4
```

검토를 통과한 전권 폴더와 같은 소스 커밋을 사용하세요. 먼저 `--chapters 1 --phase research`를 붙이면 한 장의 검색 결과를 확인할 수 있습니다. 승인된 실행기로 보낼 수 있는 자료에 커밋 메시지와 설계 문서가 포함되는지 확인하세요. 제외한 파일의 내용이 메시지에도 언급될 수 있습니다. 조사 폴더는 비공개로 관리하세요.

1. 장별 질문과 검색어를 정합니다. 해당 커밋의 추적 문서와 기존 코드 발췌 경로 및 선택한 문서 경로에 영향을 준 변경을 조사합니다. `documents.json`에 문서 발췌 범위가, `history.json`에 검색한 커밋과 선택한 변경이 남습니다. 경로별 이력을 합쳐 최근 최대 4,096개를 살핍니다. 병합, 이름 변경 전 이력과 전체 패치는 조사하지 않습니다. 얕은 복제에서는 경계 이전의 기록을 확인할 수 없습니다.
2. 당시 문제와 선택 이유는 기록에서, 현재 동작은 코드에서 인용합니다. 기존 방식과 명시적으로 기각된 대안, 비교를 위한 가정을 구분합니다. 선택 이유가 없거나 같은 근거를 다른 장에서 다뤘다면 `followup`에서 다른 질문을 조사합니다. 그래도 부족하면 `guidance`에서 문서에 적힌 제약을 확인합니다. 근거가 없으면 기존 본문을 유지하고 사유를 남깁니다.
3. 장별 독립 검토 후 전권에서 중복과 모순을 찾아 해당 절을 다시 씁니다. 일부 장만 실행하면 전권 결과는 만들지 않습니다. 전권 검토가 끝나면 `book.md`에서 새 본문을 읽고 `origins.json`에서 장별 근거를 확인하세요. 같은 입력의 중단된 작업은 같은 경로에서 재개합니다. 입력이나 설정이 바뀌면 새 출력 경로를 쓰세요.

아래 명령에 `--origins build/origins-01`을 추가하면 검토한 새 본문으로 한영 기본 독자판을 만듭니다. `--book`에는 기존 원고 폴더를 그대로 지정합니다. 근거 자료는 장별로 표시하며 GitHub 링크를 설정하지 않은 환경에서는 커밋과 문서 경로만 표시합니다.

## 빠진 설계 문제를 찾아 목차와 원고 다시 짜기

기존 목차를 저장소의 설계 문서와 변경 이력에 대조합니다. 한 회차에는 독자가 실제로 겪을 만한 문제 중 기존 설명으로 풀기 어려운 한 가지를 고릅니다. 아래 명령은 앞서 검토한 설계 배경까지 반영합니다. 배경 원고 없이 실행할 때는 재기획과 발행 양쪽에서 `--origins`를 생략하세요.

```sh
uv run python -m sdd.design_study.replan --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --book build/book-edited --origins build/origins-01 --navigation examples/libcamera/config/design-book.yaml --commit cc00c9690257ca82f311a62af3a7c5d7056cfe3b --out build/replan-01
```

`--phase discover`로 질문과 선택 근거를 먼저 읽거나 `--phase research`로 추가 조사까지 실행할 수 있습니다. 같은 입력과 출력 경로로 이어서 실행하면 일치하는 CLI 기록만 재사용합니다. 제외 경로와 민감 정보 필터를 적용하므로 조사 범위는 `documents.json`, `history.json`, `search-*/windows.json`에서 확인하세요. 사내 환경에서는 CLI에 전달해도 되는 경로와 설정을 먼저 확인하세요.

기존 장과 추가 자료를 읽고 근거가 모자라면 검색어를 바꾸며 최대 세 번 조사합니다. 문제가 없거나 이미 설명한 내용이거나 근거가 부족하면 새 판을 발행하지 않습니다. 편집자는 장 주소와 사이드바 대분류를 유지하면서 장 제목과 절 순서, 새 사례의 위치를 정하고 기존 문단도 고칩니다. 별도 검토자가 새 사례를 근거와 대조하고 전권의 연결과 누락을 확인합니다.

완료한 판에는 `book.md`, `navigation.json`, `replan.json`이 생깁니다. 아래 발행 명령에 `--repo ../libcamera --replan build/replan-01 --origins build/origins-01`을 추가하세요. `--navigation`에는 처음 사용한 목차를 그대로 지정합니다. 발행 시 고정한 소스와 검토 기록으로 편집 과정을 재현해 새 목차와 원고를 확인합니다. 발행 없이 원고만 만들 때는 재기획에서 `--navigation`을 생략할 수 있습니다.

## 여러 문제를 다시 찾고 설계 개념 중심으로 전권 편집하기

완성한 책의 원고와 목차를 기준으로 시작합니다. 아래 예의 `--origins`와 `--replan`은 기존 판에 두 단계를 적용했을 때만 사용합니다. 기본 독자판의 원래 목차는 `--navigation`으로 지정하세요. 소스·검토 기록을 담는 출력은 공개 사이트 밖에 두세요.

```sh
uv run python -m sdd.design_study.concept_volume --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --book build/book-edited --navigation examples/libcamera/config/design-book.yaml --origins build/origins-01 --replan build/replan-01 --commit 8b48f906ecdd66c3e00b24394856163a17320510 --rounds 2 --width 2 --jobs 2 --out build/concept-01
```

기준 원고를 원래 커밋에서 재현합니다. 대상이 후속 커밋이면 변경 파일과 패치 전체를 개요 및 본문과 독립 대조합니다. 제외 경로, 민감한 자료, 입력 한도 초과, 설명이 무효화된 경우에는 재사용을 중단합니다. 원고의 전제가 바뀌었다면 새 소스에서 해당 기초 원고부터 다시 생성하세요.

1. 각 회차에서 현재 목차를 설계 문서·변경 이력·기존 범위 밖의 소스 표본과 비교합니다. 우선순위가 높은 후보부터 서로 다른 장에 최대 `--width`개를 배정합니다. `round-*/selection.json`에 선택하지 않은 후보도 남습니다. 각 회차의 표본·선별 이력과 실제로 읽은 구간은 구별하세요.
2. 각 문제에 대해 최대 세 번 검색하고 원래 장으로 충분하거나 근거가 부족하면 보류합니다. 직접 인용과 그림을 검증하고 독립 심사를 통과한 사례만 다음 회차의 책에 반영합니다. `--jobs`는 병렬 실행 수입니다. 후보가 없거나 `--rounds`에 이르면 멈춥니다. 기본값은 두 회차에 두 문제씩이며 최대 여섯 회차에 네 문제씩입니다.
3. 장 주소와 그룹을 유지하며 그룹 내 장 순서와 장 안의 절 순서를 다시 기획합니다. 한영 메뉴, 장과 절 제목은 설계 개념으로 구분하고 문제 상황은 본문에서 설명합니다. 도입을 고친 경우에는 교정 전후와 사례를 전권 검토자가 대조합니다. 미해결 지적이 있으면 다시 편집합니다.

`--phase discover`는 첫 후보 선정까지, `--phase cases`는 반복 조사 및 사례 심사까지 실행합니다. 이어서 같은 입력·출력으로 기본 실행하면 일치하는 CLI 기록을 검증해 이어갑니다. 입력을 바꿀 때는 새 출력 경로를 사용하세요. 승인된 편집 결과는 `volume.json`, `navigation.json`, `pages.json`, `book.md`입니다. CLI 자동 검토와 사람 승인은 별개입니다.

목차를 고친 뒤에도 전권 심사에 지적이 남으면 절 사이의 연결과 중복을 따로 교정합니다. 중복된 그림이 있는 절을 줄이려면 같은 장에서 상세 그림을 유지할 절과 생략 이유를 기록해야 합니다. 교정된 원고는 기존 원문과 독립 대조하며 최종 교정은 `volume.json`의 `repairs`에 남습니다.

집필자는 조사한 원문에서 각 주장과 그림을 뒷받침하는 줄을 선택합니다. 생성기는 선택한 번호를 실제 파일과 원문으로 복원해 별도 검토자에게 전달합니다. `--evidence-lines`는 절별 근거 줄 수의 상한입니다. 새 판은 24줄이며 8줄 또는 16줄로 제한할 수도 있습니다. 이어서 실행하면 기준판의 한도를 유지합니다.

발행 예시는 아래와 같습니다. 편집본을 재현해 승인된 결과와 일치할 때만 번역과 사이트 생성을 진행합니다.

```sh
uv run --extra pdf python -m sdd.design_study.publish_book --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --book build/book-edited --navigation examples/libcamera/config/design-book.yaml --origins build/origins-01 --replan build/replan-01 --commit 8b48f906ecdd66c3e00b24394856163a17320510 --concepts build/concept-01 --site ../libcamera-sdd/docs --translations build/concept-en --jobs 4 --out build/concept-site
```

## 검토한 개념 목차로 전권 다시 쓰기

설계 문제의 발단부터 선택의 결과까지 이어 읽으려면 위 단계가 만든 `--concepts`를 기준판으로 지정하세요.
개요와 모든 장을 다시 씁니다. [카메라 집필 기준](camera-writing.md)과 프로젝트의 집필 규칙을 함께 사용합니다.

```sh
uv run python -m sdd.design_study.story_volume --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --repo ../libcamera --book build/book-edited --navigation examples/libcamera/config/design-book.yaml --origins build/origins-01 --replan build/replan-01 --commit 8b48f906ecdd66c3e00b24394856163a17320510 --concepts build/concept-01 --stories build/story-01 --jobs 4
```

기준판의 소스 커밋, 근거와 검토 기록을 먼저 재현합니다. 장 안에서는 사건을 따라 절 순서를 바꿀 수 있습니다.
전권에서 떨어져 있는 문제와 대안을 찾아 절 순서를 orders.json에 기록하고 집필 결과와 대조합니다. 제목과 표, 코드 등은 보존하고 평문 문단을 다시 씁니다. 원문에서 확인되지 않은 대안이나 동기를 추가할 수 없습니다.
독립 검토자가 원문과 대조하고 절마다 그림으로 답한 질문이나 생략 이유를 기록합니다.
장별 심사는 기본 여섯 번이며 어려운 교정을 위해 세 번 더 시도합니다. 전권의 절 배치 계획은 최대 세 번, 장 사이의 중복과 모순을 살피는 전권 심사는 최대 네 번입니다.
검토자가 그림의 오류를 지적하면 해당 절의 기존 흐름도 하나만 다시 그리고, 처음 원고와 대조합니다. 그림이 없거나 한 절에 여러 그림이 있어 수정 대상을 특정할 수 없으면 기준판부터 보완하세요. 지적이 남으면 발행을 중단합니다.

위 발행 명령에 `--stories build/story-01`을 추가하고 `--translations build/story-en --out build/story-site`로 경로를 바꾸세요.
발행할 때는 기준판과 재집필 기록을 모두 재현하고 번역과 검토가 끝난 원고만 사용합니다.
기존 개념판만 발행하려면 `--stories`를 생략하세요. 검토 기록은 공개 사이트 밖에 둡니다.

## 검토한 설계서로 기존 사이트 본문 교체하기

아래 예에서 `../libcamera-sdd/docs`는 기존 매니페스트와 로컬 Mermaid가 있는 공개 독자판입니다. `build/book-edited`에는 위에서 `--edit`로 완성한 전권과 검토 기록이 필요합니다. PDF를 사용하면 Playwright Chromium도 준비하세요.

```sh
uv run --extra pdf python -m sdd.design_study.publish_book --config examples/libcamera/sdd.yaml --review-config examples/libcamera/studies/review.yaml --navigation examples/libcamera/config/design-book.yaml --commit cc00c9690257ca82f311a62af3a7c5d7056cfe3b --site ../libcamera-sdd/docs --book build/book-edited --translations build/book-en --jobs 4 --out build/reader-with-book
```

공개 예제는 `design-book.yaml`에서 `primary: true`를 사용합니다. 기존 사이드바의 그룹은 독자판 설정에서 가져오고 새 목차에는 설계 개요와 각 장을 순서대로 한 번씩 지정합니다. 기존 문서의 본문과 검색 항목을 제거하고 장별·전체 다운로드도 새로 만듭니다. 이전 문서 주소는 `aliases`로 관련 장에 연결하고 지정하지 않은 주소는 개요로 보냅니다. 이전 `book/` 주소는 같은 장으로 연결합니다. 용어집과 코드 색인은 이전 사이트에서 검색용 데이터만 읽고 색인의 출처는 별도로 표시합니다. 영어판은 한국어와 독립 대조하며 같은 소스 커밋, 원고, CLI 설정에서 검토를 통과한 번역만 다시 사용합니다.

출력은 기존 사이트 밖의 새 경로에 생성합니다. 두 매니페스트와 링크를 검증한 뒤 기존 저장소의 별도 보관 자료를 유지하면서 생성 파일만 반영하세요. 기존 독자판 자체를 갱신할 때도 별도 경로에 먼저 빌드한 뒤 설계서를 다시 연결합니다. 내부 검토 기록과 명령 실행 로그는 공개 경로에 복사하지 마세요.

## 한 회차의 결과 읽기

1. `inputs.json`에서 소스 커밋과 입력별 해시를 확인하세요. 파일 목록은 사람이 선택합니다. 각 입력 묶음은 최대 15만 자이며 CLI 한도는 규칙과 응답 형식까지 포함하므로 더 작을 수 있습니다.
2. 번호별 폴더의 `knowledge.json`에서 문제와 개념, 구현 사실, 명시된 설명, 해석, 반례와 미확인 사항을 확인하세요. `draft.json`은 설명 순서와 각 절에 사용한 주장 번호, 그림 선택 이유를 보관합니다.
3. 독자에게는 `article.md`만 보여 주세요. Mermaid를 지원하는 환경에서 그림을 확인하세요.
4. `evaluation.json`에서 독자의 답변과 기술 판정을 따로 읽으세요. 과제에 답했어도 다른 문장에 오류가 있으면 반려됩니다. 대조 문서와의 차이는 별도 기록하며 재작성에 전달하지 않습니다.

기본 1회이며 최대 2회까지 실행합니다. 분석 오류가 있으면 다시 분석하고, 전개나 그림 문제만 있으면 같은 분석으로 다시 씁니다. 과제 하나와 대조 문서가 있을 때 첫 회차는 CLI를 5번 호출합니다. 최종 반려 또는 호출 실패 시 종료 코드는 0이 아닙니다. 이전 실행 폴더에 덮어쓰지 않습니다.

자동 통과는 사람 승인이나 기기 시험 결과가 아닙니다. 변경 영향 분석, 중단 지점 재개, 정식 사이트 편입은 이 명령에 연결되지 않았습니다. 기존 `sdd generate`와 게시 절차는 유지됩니다.

## 소스에서 그림을 먼저 확정하는 교정 실험

기존 설계 글의 조건을 수정할 때는 절마다 먼저 판단 범위를 정하고, 소스에서 해당 분기를 확인한 다음 본문을 수정할 수 있습니다. 이 모드는 기존 CLI 기본값을 변경하지 않습니다. 같은 커밋의 원고, 분석 결과, 발췌 범위가 있는 소스 기반 실험에 사용합니다.

~~~sh
python -m sdd.design_study.revise --lock-figures --narrow \
  --repo "$REPO" --commit "$COMMIT" --prior "$PRIOR" \
  --windows "$WINDOWS" --out "$OUT" \
  --planner plan.yaml --writer write.yaml --reader reader.yaml \
  --technical source-review.yaml --final design-review.yaml
~~~

- `PRIOR`는 `article.md`, `draft.json`, `knowledge.json`, `evaluation.json`이 든 이전 실행의 회차 디렉터리입니다. 상위의 `inputs.json`에서 원고의 소스 커밋, 과제와 발췌 해시를 읽습니다.
- `WINDOWS`는 저장소 상대 경로를 키로, 파이썬 문자열의 시작 위치와 끝 위치 쌍 목록을 값으로 둔 JSON 파일입니다. 시작은 포함하고 끝은 제외합니다. 발췌를 재구성한 뒤 해시를 대조합니다.
- `OUT`은 첫 실행에 아직 없는 경로를 사용합니다. 재개하면 기존 요청과 실행 설정, 영수증이 일치하는 응답만 사용합니다. 실행 설정을 바꾼 비교 시험은 새 경로에서 시작합니다.
- 기획 모델이 각 화살표에 근거를 연결하면 기술 검토 모델이 소스와 대조합니다. `--narrow`를 생략하면 미확인 사항이 하나라도 있을 때 멈춥니다. 사용하면 미확인 사항이 그림의 단정 범위 밖인지 별도 검토합니다. 검토자가 근거 없는 전이를 발견하면 집필을 시작하지 않습니다.
- 회차별 `figures.json`에 확정한 그림과 근거를 남깁니다. `lines`는 파일 전체의 줄 번호가 아니라 `evidence`의 키입니다. 값은 경로, 발췌문 안의 줄 번호, 실제 코드입니다. 줄이 존재하는지는 코드가 검사하고 그 줄이 화살표의 의미를 뒷받침하는지는 모델이 판단합니다.
- 집필 모델은 절별 도입과 설명만 바꿉니다. 독해·소스 검토를 다시 거치며, 설명이나 그림의 오류가 남으면 한 번 더 그림 대조부터 진행합니다. 추가 근거가 필요하면 멈춥니다. 최종 설계 검토 통과는 사람의 게시 승인과 구분합니다. 번역과 배포는 이 명령에 포함되지 않습니다.

### 바뀐 절만 교정하는 비교 실험

위 명령에서 `--lock-figures --narrow` 대신 `--incremental`을 사용합니다. 첫 실행은 장 전체의 그림과 산문을 다룹니다. 같은 실행의 두 번째 교정부터 지적된 절만 다시 쓰고, 그중 그림 오류를 지적받은 절만 소스와 다시 대조합니다. 서로 다른 커밋 사이에서 검토 판정을 가져오지는 않습니다.

- 그림 한 개가 다룰 판단을 좁히고 화살표 문구는 24자 이내로 제한합니다. 기획에는 전체 소스 발췌를 쓰고, 그림 검토에는 인용한 코드와 앞뒤 최대 네 줄을 제공합니다. 파일 경계와 발췌 사이의 생략 구간은 넘지 않습니다. 상세 조건과 사례는 별도 문단으로 보존합니다.
- 기술 검토는 매회 독자가 읽은 원고 전체와 원래 소스 발췌 전체를 사용합니다. 고칠 절은 `repairs`, 선택적 제안은 `suggestions`에 남깁니다. 새로 확인할 소스가 필요하면 기존 범위를 되풀이하지 않고 중단합니다.
- 부분 교정 시 공통 근거가 있는 절이나 관련 문장을 읽기 전용으로 제공합니다. 재작성한 절과 그대로 가져온 그림은 `delta.json`, 문단 경계는 `paragraphs.json`, 최종 선택은 `selection.json`에서 확인합니다. `verify_delta`는 저장된 집필 요청, 근거, 절과 원고의 일치를 검사합니다.
- `--translator translate.yaml`을 추가하면 한국어 통과 후 영문 번역을 실행합니다. 영문 검토는 기본적으로 기술 검토 설정을 따릅니다. 별도 모델이나 추론 강도가 필요하면 `--translation-reviewer en-review.yaml`을 함께 지정하세요. 첫 대조에서 지적받은 필드만 다시 번역하고, 바뀌지 않은 번역을 포함한 전체를 다시 검토합니다. 자동 검토 통과 전에는 영문 `article.md`를 발행 후보로 만들지 않습니다.
- 재개할 때는 같은 모드와 같은 근거·이전 판정·원고를 사용하세요. 입력이 달라졌거나 이전 형식의 실행 기록이라면 새 출력 경로를 지정하세요. 실패 후 성공한 호출은 해당 역할의 하위 `retry` 폴더에 보존하며 다음 단계에서는 성공한 응답을 사용합니다.

#### 검토 기록을 읽는 방법

- `coverage.json`에서 바뀐 조건과 새 원고 인용을 비교합니다. 수치·단위와 순서·실패·소유권 표현으로 후보를 추립니다. 원문과 같은 문장은 다시 전송하지 않습니다. 조건을 뜻하는 모든 표현을 찾지는 못하므로 전체 기술 검토를 함께 수행합니다.
- 각 절의 화살표 순서대로 본문 및 소스와 일치하는지 확인합니다. 모순은 해당 절의 그림 교정으로 보내고, 근거가 부족하면 소스 보완을 기다립니다. 과제 판정이 통과여도 인용이 없거나 수치가 빠지면 통과할 수 없습니다. 교정 범위는 `repairs.json`에 남습니다.
- JSON 구문이나 응답 스키마 오류가 나면 해당 역할만 한 번 더 실행합니다. 한도 초과와 전송 오류는 자동 재호출하지 않습니다. 이전 호출은 지우지 않습니다.
- 영문 대조에는 원문의 구조와 필드별 한영 쌍을 보냅니다. 개념형 제목 검사에 걸리면 `heading-errors.json`에 기록한 제목만 한 번 교정한 뒤 전체를 대조합니다. 본문·그림은 제목 교정 대상에 넣지 않습니다. 기본 번역 대조는 최대 두 차례입니다. 검토를 통과해도 사람 승인과 공개 여부는 별도로 관리합니다.

## 내장 편집 지침과 검토 재개

저장소와 사내 반입 ZIP은 [skills](../../skills/) 아래의 네 편집 지침을 읽습니다. 설치용 wheel은 같은 파일을 패키지 안에 담습니다. 문서에 적힌 출처 링크와 사용자 홈의 스킬은 실행 중에 읽지 않습니다.

- 기획과 조사에서는 도입 조건과 반례를 찾습니다. 주간 Wiki의 설명은 소스에서 확인할 단서로 씁니다.
- 집필과 부분 수정에서는 관찰할 현상부터 설명하고 검색할 구현 이름을 남깁니다. 수치와 단위, 예외, 부정과 확실성을 유지합니다.
- 독자는 소스 없이 원고만 읽고 과제를 풉니다. 독립 기술 검토는 소스와 대조하고 최종 설계 검토는 독자의 판단을 바꾸는 누락을 찾습니다.
- 영문 번역과 대조는 각각 별도의 영어 지침을 사용합니다.

기존 호출의 시스템 지침에 해당 단계만 더합니다. 지침을 바꾼 뒤에는 새 프로세스와 새 출력 폴더에서 실행하세요. 원고는 재사용해도 요청 내용이 달라진 검토 영수증은 새 판정으로 인정하지 않습니다.

기본 단문·집중형 템플릿의 `{{sdd_short_prose}}` 자리에 네 지침의 단문 요약을 넣습니다. 사내에서 별도로 관리하는 단문 템플릿을 그대로 쓰면 내용이 유지됩니다. 요약을 적용하려면 같은 표시를 한 번 넣으세요. 장 단위 집필과 증분 검토는 이 표시가 없어도 내장 지침을 사용합니다.
