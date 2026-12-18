# 소스만으로 두 장을 작성하고 검토하기

빌드 방법을 모르는 Git 저장소에서 처음 두 장을 읽어 보고 조사 범위를 정할 때 쓴다. [반입 확인과 설치](package.md#반입-확인과-설치)를 마치고 승인된 생성용과 검토용 CLI를 각각 설정한다. 두 설정 파일의 경로는 달라야 한다. 공개 실험에서는 두 역할 모두 Codex CLI와 gpt-6.1-terra high를 사용했다. 사내에서는 각 역할에 승인된 설정을 유지한다.

## 한 번에 실행하기

패키지 루트에서 설치한 Python 환경을 활성화한다. 아래는 PowerShell 예시다. 소스와 출력은 분리하고 새 출력 경로를 쓴다. Git에 커밋되지 않은 작업 파일은 조사하지 않는다.

```powershell
$repo = 'D:/product/hal'
$commit = git -C $repo rev-parse HEAD
$env:PYTHONPATH = "$PWD/src"
python -m sdd.design_study --repo $repo --commit $commit --config writer.yaml --review-config reviewer.yaml --out trial-01 --compact --discover --samples 2 --jobs 3
python tools/run_sdd.py usage trial-01
```

처음 만드는 설정 파일은 다음 구조를 따른다. 아래 값은 공개 시험용이며 두 파일을 각각 준비한다. 다른 CLI를 쓰면 runner, command, model, args를 함께 교체한다. 경로는 설정 파일 기준이다. 제외할 경로는 조사 전에 지정한다.

```yaml
source:
  root: D:/product/hal
  exclude: []
paths:
  style: style
agent:
  kind: cli
  runner: codex
  command: []
  model: gpt-6.1-terra
  args: [-c, 'model_reasoning_effort="high"']
  max_input_chars: 96000
  timeout_sec: 600
```

## 언제 멈추나

- 목차만 필요하면 `--samples 2`를 뺀다. 목차가 통과한 뒤 선택한 장만 쓰려면 `--discover --samples 2`를 `--study trial-01/chapter-02.json`으로 바꾸고 새 출력 폴더를 지정한다. 같은 커밋을 사용한다.
- 빠른 조사에서는 소스 발췌량을 줄여 두 묶음씩 분석한다. 각 인용은 그 묶음의 해당 파일에서 찾을 수 있어야 한다. 장별 집필에서는 인용 주변을 다시 읽는다. 조사한 위치는 group별, 장별 ranges.json에 문자 범위로 남는다. 시작 위치를 포함하고 끝 위치는 제외한다.
- 초안과 분석은 함께 만들고 각각 검증한다. 그림과 설명 오류는 검토자가 대조한 파일의 발췌를 다시 보고 해당 절을 교체한다. 분석 오류가 있거나 수정 자료가 입력 한도에 가까우면 원래 발췌 전체를 다시 분석한다. 재검토할 때는 이전 지적 사항도 유지한다. 독자는 원고만 보고 답하며 다음 검토 호출이 소스를 대조한다. 핵심 질문에 답하지 못하면 통과하지 않는다.
- `--compact`의 기본 한도는 목차와 각 장마다 4회다. `--rounds 1`로 첫 시도만 볼 수 있다. CLI 실행 오류, 잘못된 인용, 노드 한도 초과와 서로 다른 커밋은 실패로 처리한다. 원고가 있어도 종료 코드가 0이고 samples.json의 요청한 장이 모두 true인지 확인한다. 장별 마지막 숫자 폴더의 article.md와 evaluation.json을 함께 읽는다. 사람 승인과 게시는 별도다.
- 제품 빌드 포함 여부나 전처리 분기에 따라 답이 달라지면 [첫 실행 가이드](02-first-run.md)에서 해당 번역 단위의 빌드 조건을 확인한다. 보관된 프롬프트와 원고, 근거와 로그는 사내에 둔다.
