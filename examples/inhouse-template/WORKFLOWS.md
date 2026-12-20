# 첫 생성, 전권 재편집, 주간 갱신

원고가 없으면 사내 템플릿 weekly.yaml의 저장소와 CLI를 지정하고 `python -m sdd.weekly weekly.yaml --check`로 입력을 검증한다. Wiki가 없는 경우에만 wiki에 null을 지정한다. 실제 실행 시 --check를 뺀다. 첫 실행은 소스에서 목차를 찾고 이후에는 변경 범위와 검증 기록을 대조한다.

단일 Git에서 새로 집필할 때는 `python -m sdd.design_study --decisions --discover --full --bilingual --config writer.yaml --review-config technical.yaml --reader-config reader.yaml --translator-config translator.yaml --final-config final.yaml --repo SOURCE --commit SHA --out NEW`를 사용한다. 선택 프로필은 순서대로 독자 검토, 영문 집필, 장 간 일관성과 최종 설계 검토를 담당한다. 주간 설정과 별개다.

## 선택적 빌드 연동

weekly.yaml에서 incremental을 true로 두고 아래 항목을 추가할 수 있다. 명령은 관리자가 설치한 신뢰할 수 있는 로컬 프로그램으로 교체한다. 설정이 없으면 빌드를 조회하거나 실행하지 않는다. --check도 두 명령을 실행하지 않는다.

```yaml
build:
  product: device
  variant: userdebug
  target: hal
  toolchain: toolchain-and-config-digest
  probe: [python3, /opt/ci/adapter.py, inspect]
  trigger: [python3, /opt/ci/adapter.py, ensure]
  timeout: 900
```

- 매 실행 시 문서 생략을 결정하기 전에 probe를 호출한다. 표준 입력 JSON의 inputs에는 저장소별 커밋 pins와 위 네 설정값이 들어간다. toolchain에는 외부 옵션·생성기 버전까지 반영한다. changed_paths는 변경 단서다. 첫 실행과 무변경 실행에서도 같은 제품에 필요한 근거를 일관되게 판단한다.
- 모든 응답은 stdout에 JSON 하나를 쓰고 request_sha256을 입력에서 복사한다. 근거 불필요는 status=skip, 필요한 빌드 없음은 missing, 기존 빌드 발견은 ready다. 진행 중인 작업은 어댑터에서 기다리거나 실패로 종료한다. 중복 요청 방지는 request_sha256으로 처리한다.
- ready는 실제 빌드 기록의 inputs, 문자열 build_id, dependencies, sha256이 필요하다. 요청값을 빌드 기록으로 가장하면 안 된다. dependencies는 {"vendor/a.cpp":["common/b.h"]}처럼 색인에 있는 저장소 상대 경로를 사용한다. sha256은 Python의 hashlib.sha256(json.dumps(dependencies, ensure_ascii=False, sort_keys=True).encode()).hexdigest() 값이다.
- missing 또는 다른 입력의 ready일 때만 trigger가 같은 요청을 받아 일치하는 ready를 반환한다. trigger 미설정, 오류, 시간 초과, 손상된 응답은 발행 상태를 유지하고 중단한다. 최신 빌드 ID도 추적한다. 의존성이 달라지면 기존 장의 자동 재사용을 해제한다.
- 이 연동은 컴파일 단위와 헤더의 관계를 보강한다. 실제 런타임 분기나 성능은 별도 근거가 필요하다. 빌드 필요 여부는 사내 어댑터가 결정한다. 집필 중 모델이 명령을 실행하지 않는다.

## 단일 저장소에서 조사할 파일에 따른 빌드 선택

최초 집필 명령에 `--build-config trusted.yaml`을 추가하면 목차 검증 후 한 번만 필요성을 판정한다. 이 파일에 위 build 블록과 같은 수준으로 `when_selected: ["vendor/*.cpp", "include/product.h"]`를 둔다. 대소문자를 구분하며 *는 하위 디렉터리도 포함한다. 설정 파일은 실행 명령이므로 승인된 위치에서만 읽는다. --dependencies와 동시에 사용할 수 없다.

목차에서 선택한 경로가 하나라도 일치하면 probe를 실행한다. 요청은 pins.source에 고정 커밋, repo에 로컬 Git 경로, indexed에 색인 파일 목록을 담는다. 응답의 경로는 저장소 루트 기준이다. 도구는 실제 빌드 기록과 색인에 모두 있는 관계만 반환한다. 응답 검증 후 dependencies.json에 기록한다. build-decision.json의 not-needed는 명령 생략, skipped는 어댑터 생략, reused는 기존 빌드 재사용, triggered는 빌드 요청, pending은 검증 미완료를 뜻한다. 빌드 근거를 확보해도 실제 동작은 별도로 확인한다.

## 기존 원고의 전권 재편집

`python -m sdd.design_study.reedit --repo SOURCE --book book.json --check`로 전 장을 먼저 확인한다. book.json은 {"commit":"SHA","chapters":{"01":{"prior":"chapter-01/1","windows":"01.bounds.json","sha256":"원고 지문"}}} 형태다. prior는 article.md와 knowledge.json 등 기존 조사·집필 기록 폴더, windows는 조사 구간 파일이다. 원고 지문은 UTF-8로 읽고 줄바꿈을 LF로 통일한 본문의 SHA-256이다.

실행하려면 --check 대신 `--out NEW --writer writer.yaml --reader reader.yaml --technical technical.yaml --final final.yaml`을 준다. --chapters 01로 일부만 실행하면 전권 완료로 인정하지 않는다. 같은 출력에서 전체 명령을 다시 실행하면 일치하는 호출만 재사용한다. 제목·그림·근거를 고정하고 본문을 다시 쓴다. 독립 독자 검토 후 기술 검토에서 원문과 근거를 대조한다. 설계 검토와 전권 일관성 검토까지 통과한 reedit.json의 complete가 true여야 후속 번역을 진행한다. 이 명령 자체는 번역하거나 배포하지 않는다.
