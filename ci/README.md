# CI 연동 예시

**`gerrit-hook.sh`는 Gerrit change 하나마다 영향 받은 문서를 만들어 문서 저장소에 change로 올리는 예시입니다.** 커밋을 차례로 따라가는 운영(`sdd update`, `sdd automate`)은 [3단계: 문서 갱신 시스템](../docs/inhouse/03-update-system.md)을 따릅니다.

스크립트가 하는 일:

1. HAL 소스를 해당 patchset으로 체크아웃하고 `origin/<branch>`와의 merge-base를 구합니다.
2. `sdd compdb`로 compile DB를 갱신합니다.
3. `sdd run --base <merge-base>`로 영향 섹션만 다시 생성합니다.
4. 원고를 문서 저장소의 로컬 clone(`DOCS_DIR`)에 복사하고, 그 clone에서 commit해 change로 push합니다. 사람이 쓰는 페이지(`MANUAL_PAGES`)는 문서 저장소 것을 유지합니다. topic을 HAL change 번호로 맞춰 함께 리뷰되게 합니다.

환경 변수(`GERRIT_*`, `DOCS_DIR`, `DOCS_REMOTE`, `MANUAL_PAGES`, `SDD_AGENT_API_KEY`)는 스크립트 머리말에 있습니다.

전체 재생성은 빌드 구성·문서 정의·집필 규칙이 바뀔 때만 합니다. 기준을 다시 잡는 방법은 [3단계](../docs/inhouse/03-update-system.md#지켜야-할-것)에 있습니다.

## GitHub 검증 경로

전체 회귀 시험은 Windows에서 Python 버전마다 실행기 세 대, Ubuntu에서는 한 대를 사용합니다. 실행기마다 프로세스 네 개를 사용합니다. Windows는 시험 파일 이름의 SHA-256 값으로 세 묶음을 정하고 각 실행기가 맡은 시험 모듈만 수집합니다. 평가 파이프라인을 반복 실행하는 `test_pipeline_cli.py`와 `test_evaluate_pipeline.py`는 첫 번째와 세 번째 묶음에 각각 배정해 두 번째 묶음의 발행 통합 시험과 분리합니다. 선행 통합 시험은 각 실행기에서 따로 수행합니다. 먼저 끝난 프로세스가 다른 프로세스의 대기열에서 시험을 나눠 맡습니다. 로그에는 가장 오래 걸린 단계 15개가 남습니다. 로컬에서 같은 방식으로 실행하려면 `uv sync --frozen --extra dev` 후 `uv run --no-sync pytest -q -n 4 --dist=worksteal --durations=15`를 사용합니다. Windows의 두 번째 묶음만 재현하려면 `uv run --no-sync python -m pytest -q -n 4 --dist=worksteal -p ci.shard --ci-part=2/3`을 실행합니다. 순서에 따라 달라지는 실패는 병렬 옵션을 빼고 재현해 봅니다.

```mermaid
flowchart TD
    M["main push"] --> V{"병합한 PR의 트리와 네 환경의 검사 결과가 일치하는가?"}
    V -->|"예"| R1["근거를 기록하고 테스트 생략"]
    V -->|"아니요 또는 확인 불가"| F
    E["PR"] --> H{"전체 Git 이력과 시험할 커밋 확인"}
    H -->|"확인 불가"| F["첫 병합 통합 시험과 전체 회귀"]
    H -->|"확인"| P{"일반 안내 Markdown만 변경"}
    P -->|"아니요 또는 불확실"| F
    P -->|"예"| D["문서와 이관 패키지 검증"]
    D --> J["기존 네 OS·Python 검사와 실행별 증거"]
    F --> J
    X["판정 job 실패"] --> R["네 검사 실패"]
```

작업 브랜치는 PR에서 검증합니다. 같은 커밋의 브랜치 push에서는 전체 CI를 중복 실행하지 않습니다. main push, 태그 push와 수동 실행은 유지합니다. 같은 PR에 새 커밋이 올라오면 이전 PR 실행을 자동 취소하며, 다른 PR·main·수동 실행은 취소하지 않습니다. 취소된 실행은 통과로 간주하지 않습니다.

새 작업 브랜치는 최신 main에서 시작합니다. 기존 브랜치는 main을 통합해 새 workflow를 가져온 뒤 이 동작을 확인합니다. GitHub는 [이벤트의 커밋·ref에 있는 workflow](https://docs.github.com/en/actions/concepts/workflows-and-actions/workflows)를 사용하므로, 예전 workflow가 남은 브랜치에서는 기존 중복 실행이 계속될 수 있습니다.

| 변경과 이벤트 | 검증 |
| --- | --- |
| 일반 Markdown 문서만 바꾼 PR | 링크·앵커, 안내 메시지, 사내 이관 패키지, 독자 평가 자료와 경로 판정 시험 |
| main push | 같은 트리에서 필요한 검사를 통과한 PR이면 결과 재사용, 그 외에는 전체 회귀 |
| 코드·설정·정책·실행 입력·알 수 없는 파일 변경 | 첫 병합 전 통합 시험과 전체 회귀 시험 |
| 태그 push·수동 실행, 불완전한 Git 이력 또는 판정 불확실 | 전체 회귀 경로 |

문서 경로는 루트 `README.md`, 이 파일, `docs/`·`docs/concepts/`·`docs/reference/`·`docs/records/`·`docs/libcamera/` 바로 아래의 일반 `.md` 파일만 허용합니다. `site.md`, `reader-quality.md`, `publication-inputs.md`는 생성·발행 정책이므로 전체 경로입니다. `AGENTS.md`, `DESIGN.md`, 집필 규칙, 프롬프트, 템플릿, 사내 안내, 예제 설정과 중첩된 실행 증거도 전체 경로입니다. 이름 변경은 삭제·추가 양쪽을 검사하며, 실행 권한·심볼릭 링크·서브모듈도 전체 경로로 보냅니다.

`ci/scope.py`는 PR에서 실제 시험할 merge commit의 양쪽 부모를 확인하고 base와 전체 merge tree를 비교합니다. 마지막 커밋이나 파일 목록 API의 일부 결과만으로 판정하지 않습니다. main push는 before와 after 전체를 비교합니다. 판정 작업 자체가 실패하면 기존 네 OS·Python 검사도 실패합니다. 문서 경로에서도 네 검사 이름을 유지하므로 경로 필터 때문에 필수 검사가 Pending으로 남지 않습니다.

PR의 각 검사 환경은 체크아웃한 트리 해시를 대조하고 성공한 단계 이름에 PR 번호와 해시를 남깁니다. main에서는 병합 커밋에 연결된 PR의 마지막 head로 tests.yml 실행을 조회합니다. 최신 실행이 성공했고 같은 시도의 네 환경과 모든 분할 작업에서 트리와 해당 검사 단계의 성공을 확인하면 테스트 작업을 생략합니다. 직접 push, 이전 형식의 실행, 기록 누락, API 오류는 전체 회귀로 보냅니다. 재사용 시 scope.json에 PR 번호, 실행 ID, 시도 번호와 트리를 남기며 새 JUnit 파일은 만들지 않습니다.

각 실행은 선택한 커밋·변경 경로·판정 이유를 `ci-scope-<run>-<attempt>` 산출물에, 각 시험 결과를 `ci-tests-<os>-<python>-<run>-<attempt>` JUnit 산출물에 보존합니다. Windows 전체 회귀에서는 두 번째와 세 번째 작업의 Python 버전 뒤에 `-part-2`, `-part-3`이 붙습니다. 버전별 결과는 세 작업의 `results.xml`을 합쳐 확인합니다. 기존 기록을 덮어쓰지 않으며 기존 저장소 보존 정책을 따릅니다. 취소 시점까지 업로드된 기록은 남고, 아직 실행하지 못한 시험은 완료했다고 보고하지 않습니다. 경량 경로는 문서의 근거 대조나 사람 승인을 대신하지 않습니다.
