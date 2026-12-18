# 사내 반입 전 비용과 기능 점검

## 기준과 첫 측정

생성기 47793f0c, 공개 사이트 9f1b9aae의 실제 site-manifest 기준 소스는 8b48f906, build_id는 d83da6a24b8fcd521bf6d720a10a0a3a487a832660a36da4257665b5d69656ee다. 과거 run.json은 다른 판이다. 공식 9b18b442는 bcm2835-isp.h 위치만 이동했다. 기존 본문과 새 소스의 근거를 섞지 않는다.

Windows Python 3.14.7, libclang 18.1.1에서 별도 프로세스로 `python tools/measure_extract.py examples/mini-hal/sdd.yaml`을 세 번 실행했다. DB가 이미 있는 조건이며 추출 명령은 구성한 facts를 덮어쓰므로 실험용 경로를 사용한다. 임포트와 제품 빌드, 문서 작성 시간은 제외했다.

| 항목 | 관측 |
|---|---|
| 분석 | 6 TU, parse 12회, 0.9148초 중앙값(0.8831~1.0240), 프로세스 최대 작업 집합 60,461,056바이트 |
| 결과 | 클래스 15, 함수 정의 39, 시나리오 6, 진입점 누락 0, 인자 표기 차이 경고 3 |
| 동일성 | 생성 시각 제외 세 번 동일. 해시에는 경로와 커밋이 들어가므로 같은 체크아웃에서 비교한다. |
| 모델 | 추출 0회, 0토큰. 공개 설계서 story 검증 기록에는 재시도 포함 112회가 있다. 전체 제품 비용으로 환산할 수 없다. |

## 우선 해결할 다섯 문제

1. 첫 실행이 빌드에 묶인다. config → compdb.ensure → extract.run 경로는 유효한 DB와 헤더가 필요하다. 제품 빌드와 별개로 소스 위치부터 찾는 진입점을 둔다.
2. comments.collect와 callgraph.build_graph가 같은 파일을 두 번 읽는다. 두 소비자가 한 TU를 공유할 수 있는지 먼저 시험한다.
3. update._process_queue는 checkout과 DB 준비, 추출 후에야 impact를 계산한다. 변경된 cpp만 골라내면 헤더, 제품 옵션, 삭제된 심볼을 놓친다. 검증 없이 이 순서를 뒤집지 않는다.
4. generate의 계획, CLI 재시도, 독립 검토, 번역의 비용 단위가 다르다. 문자 제한을 토큰으로 읽지 않고 중복 전송과 실제 사용량을 분리한다.
5. 구조 분석에서 얻은 호출과 런타임 순서를 혼동하기 쉽다. 함수 포인터, 큐, 버퍼 반환은 관찰 근거와 미확인 조건이 필요하다.

검증할 대안은 소스 탐색 → 필요한 빌드만 연결 → 기존 facts와 근거 검증 → 선택한 원고 → 로컬 열람이다. 같은 질문에 대한 답과 실패 조건을 비교한 후 채택한다. 사내 제품의 준비 시간, SoC별 변형, 실제 장애 해결 시간은 미측정이다.

## 기능별 유지와 분리 판단

기준판 src/sdd 아래 Python 파일은 하위 폴더 포함 220개다. CLI의 22개 명령을 모두 익힐 필요가 없도록 입구를 분리했다. Python 3.11 이상에서 `python src/sdd/explore.py examples/mini-hal/src`로 시작한다. 설치 환경은 `sdd explore <경로>`를 쓴다. 전자는 외부 패키지, 설정, Git 없이 동작한다. 빌드 파일은 실행하지 않는다. .repo, .git, out, build, .venv, node_modules 및 링크는 제외 목록에 표시한다. 이름이 같은 실제 소스 폴더는 직접 루트로 지정한다.

| 구분 | 책임과 비용 | 결정과 제거 위험 |
|---|---|---|
| Core | config, compdb, extract, facts, evidence, impact가 제품 구성을 근거와 연결한다. 헤더 준비가 비싸다. | 정밀 경로에 유지한다. 제거하면 비활성 코드 구분이 깨진다. |
| Optional | cli_agent, generation, grounding, review는 작성·검토 호출과 재시도를 담당한다. | 원고를 쓸 때만 필요하다. 발행 검증은 유지한다. |
| Domain-specific | first_run, scenario, runtime_evidence는 요청·버퍼·중지 질문과 관찰을 연결한다. | 질문은 선택하며 다른 제품의 계약을 이식하지 않는다. |
| Project-specific | examples/libcamera의 Meson, 클래스, 경로, GitHub 링크 | 예제에 격리한다. 다른 제품은 DB, 진입점, 링크를 재설정한다. |
| Experimental | evaluate_reader, design_trials, replay는 비교 실행을 관리한다. | 초기 조사에서 제외한다. 제거하면 이전 평가 재현이 어렵다. |
| Legacy | design_compat의 과거 HTTP 정책 해시 | 기존 기록 판독에 한정한다. 새 CLI 성공 근거로 쓰지 않는다. |
| Redundant | 같은 TU의 이중 parse, 여러 실행 모드의 중복 옵션 | 파싱을 통합하고 모드별 별도 설정 체계는 도입하지 않는다. |
| Optional | translation, site_pdf, publication, automation, watch는 추가 도구와 운영 상태가 필요하다. | 로컬 탐색과 분리한다. 배포하려면 사이트 검사와 승인 구분이 필요하다. |

새 프로젝트에서 필수 입력은 탐색 경로 하나다. 정확한 호출 관계가 필요하면 doctor → compdb 또는 기존 DB → extract를 거친다. 제품 매크로·sysroot·생성 헤더와 시나리오는 별도 입력이다. Android.bp와 Android.mk가 함께 있어도 어느 구성이 활성인지 추측하지 않는다.

## 경량 탐색 실험 E1

`python -S src/sdd/explore.py <소스> --find flush --find queueRequest --find stop --limit 2`를 Windows에서 각 1회 실행했다. 프로세스 시작과 JSON 저장을 포함했다. mini-HAL은 13파일 0.45초, 순서대로 2·0·4행, libcamera 9b18b442는 938파일 1.53초, 39·205·282행이었다. 두 실행 모두 모델과 빌드를 호출하지 않았다. 520행을 생략한 공개 사례처럼 hits가 전체 일치 수는 아니다.

mini-HAL의 device/CameraDevice.cpp 47행에서 flush가 requests_가 있을 때 drain을 부르는 것을 사람이 확인했다. 검색만으로 drain 이후 callback 여부를 확정할 수 없다. 주석과 비활성 분기까지 포함하므로 정밀 분석과 속도 배수를 비교하지 않는다. UTF-8로 읽을 수 없는 파일은 non_utf8에 남긴다.

패턴 검색은 경로와 줄 번호를 찾는 가장 작은 대조군이다. 구문상 정의 구분이 필요할 때 Tree-sitter와 Ctags, 기존 제품 인덱스가 있을 때 clangd를 비교할 수 있다. 이번 실험에서는 이들의 정확도나 설치 비용을 측정하지 않았다. 제품 옵션에 따른 활성 코드와 타입·오버로드는 기존 Clang 경로에서 확인하며 비동기 완료 시점은 별도 관찰이 필요하다.

## 선택 정밀 조사 E3와 반복 추출 E4

기존 DB가 있을 때 `sdd --config examples/mini-hal/sdd.yaml probe --unit device/CameraDevice.cpp --find flush`는 6개 중 1개 TU에서 47행의 정의와 RequestManager::drain 호출을 찾는다. --unit 대신 `--since HEAD~1`은 깨끗한 소스의 커밋 차이에서 수정된 구현 파일을 조사한다. 차이가 없으면 0개, 헤더·삭제·빌드 설정 등 DB의 구현 파일로 한정할 수 없으면 DB 전체로 돌아간다. 동일 파일의 여러 빌드 변형은 구성별로 분리한 DB를 쓴다. 기존 DB 자체가 오래됐거나 외부 생성 헤더가 달라진 경우에는 제품 빌드에서 먼저 갱신한다.

probe는 조사 대상 TU 내부의 정의만 보여 준다. 다른 파일의 호출자나 간접 영향, 제품 전체의 동등성은 보장하지 않는다. facts와 게시 상태는 쓰지 않는다. 전체 extract는 매번 현재 입력을 읽되 한 TU에서 두 소비자를 실행한 뒤 AST를 해제한다. 사내 외부 헤더와 빌드 환경을 지문으로 추적할 수 없어서 커밋 간 AST 영속 캐시는 채택하지 않았다.

32bc3a07에서 동일한 mini-HAL 경로로 비교한 결과 parse 12→6, 시각 제외 해시 863dba6c6e698afd4e368606840c3c9c58ca13885c27e1599f282f7f4f627168 일치. 병행 작업 중 전 1회 1.765초, 후 3회 중앙값 1.227초로 시간 개선율은 확정하지 않는다. 별도 두 TU 시험에서는 선택한 함수 호출 목록을 전체와 대조했다. 헤더·구성·삭제 시 전환, 제외 규칙, 중첩 추출, 지연 호출을 회귀 검사했다.
