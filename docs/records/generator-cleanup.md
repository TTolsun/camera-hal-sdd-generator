# 생성기 정리 기준과 재현 절차

## 2026-12-20 기준선

커밋 `a04698f839168b9d7e7574dfa5188b5f7f90d8d3`에서 Git 관리 파일은 2,259개다. src 아래 Python 파일 247개 중 79개가 설계 연구용이다. Python 원문은 공백과 주석을 포함해 40,905줄이다. libcamera 예제 파일은 1,107개다.

Windows Python 3.14에서 아래 명령으로 만든 반입 ZIP은 목록 파일을 포함해 895개, 압축 3,227,039바이트, 풀었을 때 9,212,695바이트였다. tests 246개와 examples 273개가 포함된다. 같은 환경에서 비교하고 출력 파일은 실행마다 새 이름을 사용한다.

~~~sh
git ls-files
git ls-files 'src/**/*.py'
python tools/build_inhouse_package.py --ref HEAD --out build/baseline.zip
python -m zipfile -t build/baseline.zip
python -m pytest -q tests/test_dependencies.py tests/test_inhouse_package.py
~~~

## 변경 판단

- 일반 생성은 CLI와 설정, 설계 연구는 모듈 진입점, 주간 갱신은 저장소별 이력과 Wiki 입력, 반입은 커밋 기반 패키지 빌더에서 추적한다. 정적 검색에 이어 설정과 문서, 테스트 및 예제의 직접 실행도 확인한다.
- 기존 import 경로와 공개 명령을 보존한다. 과거 원시 응답은 프로그램에 포함하지 않고 재현에 필요한 기록은 기존 커밋으로 찾을 수 있게 한다.
- 문서 비교는 동일 소스, 원고, 집필 규칙, 그림 근거, 검토 과제를 고정한다. 기존 23장과 한영 표본의 파일 해시, 수정 전후 요청과 그림의 일치 여부를 점검한다. 저장 기록 재생은 신규 모델의 품질 측정과 구별한다.
- 변경된 커밋이나 근거가 섞인 판정, 범위를 벗어난 수정, 필수 파일 누락은 실패해야 한다. 일반 생성과 독립 검토, 번역의 승인 조건을 완화하지 않는다.
