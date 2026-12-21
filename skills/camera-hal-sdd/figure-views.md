# 질문에 맞는 SVG 구성

## 한 장을 자동으로 처리하기

검토한 Markdown 한 장, 그 장에 대응하는 Git 커밋과 소스 발췌 기록, 각 역할의 승인된 CLI 프로필을 준비한다. 이전 배치 파일이나 완성 SVG는 입력하지 않는다. 유형을 다섯 개로 맞추려 하지 말고 각 절의 질문에 맞게 선택한다. 원고는 그대로 둔다.

~~~sh
sdd --config writer.yaml figure-views chapter.md --repo source.git --evidence evidence.json --reader reader.yaml --technical technical.yaml --final final.yaml --out build/views-01
~~~

1. 기존 장의 source_commit, article_sha, ranges, evidence_sha를 evidence.json으로 전달한다. 아래 형식을 사용한다. 승인된 원고와 소스 범위가 일치하지 않으면 중단한다.
2. 기획과 배치는 writer, 그림만 읽는 과제는 reader, 현재 소스 대조는 technical, 마지막 설계 검토는 final에 지정한 CLI를 각각 사용한다. 실행 중 모델을 변경하거나 다른 모델로 자동 전환하지 않는다.
3. 생성기는 원본 노드와 연결을 정확히 한 번씩 배정하고 브라우저에서 텍스트의 잘림과 겹침을 확인한다. 오류가 난 그림만 다시 생성한다. 검토에서 다른 유형이 필요하다고 지적하면 해당 그림의 계획도 바꾼다. 수정 후 세 검토를 다시 거친다.
4. 완성된 views.json과 SVG, 검토 기록은 함께 보관한다. 일반 문서에는 site.figure_views의 해당 Markdown 경로에 {generated: build/views-01}을 지정한다. 한영 설계서는 언어 디렉터리도 키에 포함한다. 공개 산출물에는 소스 발췌와 검토 기록을 넣지 않는다.
5. 이전 검토가 실패한 경우 반려 사유와 마지막 시도 폴더를 보고한다. 기본 한도는 최대 여섯 회다. 호출 자체가 실패하면 모델을 교체하지 않는다. 사람 검토는 별도다.

evidence.json은 기존 실행의 확정 입력을 사용한다. source_commit은 생략하지 않은 Git 커밋이고 article_sha는 LF로 읽은 UTF-8 원고의 SHA-256이다. ranges는 저장소 상대 경로를 키로, 0부터 시작하는 문자 위치 [시작, 끝 제외] 쌍의 배열을 값으로 둔다. evidence_sha는 동일한 경로별로 생성기의 corpus가 읽어 온 실제 소스 발췌 문자열의 SHA-256이다. 다른 커밋이나 장의 값을 섞지 않는다. 검증을 통과시키려고 현재 파일에서 새 해시만 만들어 덮어쓰지 않는다.

## 자동 선택과 배치 기준

그림부터 그리지 말고 독자가 확인할 조건과 결과를 한 문장으로 적는다. 원고의 흐름도는 원문으로 유지한다. 생성기는 검토한 설명과 배치 정보를 받아 줄바꿈, 상자, 연결선, 검색 요소를 만든다. HTML이나 SVG 코드는 입력하지 않는다.

| 독자가 확인할 내용 | kind | rows의 각 항목 |
|---|---|---|
| 호출, 응답, 내부 처리 순서 | sequence | 설명 항목에 from을 left 또는 right로 지정한다. 같은 주체의 처리에는 local을 true로 둔다. |
| 상태가 달라지면 바뀌는 결과 | state | items에 같은 단계의 선택지 1~3개를 둔다. 다음 단계로 이어지지 않는 항목은 terminal을 true로 지정한다. |
| 분기와 재시도 | branch | 상태와 같은 형식이다. 오른쪽 경로가 되돌아가는 구간의 첫 행에 loop를 start, 마지막 행에 end로 적는다. |
| 참조, 소유권과 정리 순서 | timeline | phase에 시점을 적고 items에 그때의 책임과 결과를 둔다. 중도 종료와 대체 경로는 해당 시점에 명시한다. |
| 스레드·컴포넌트별 책임 | swimlane | left와 right에 각 주체의 동작을 둔다. 왼쪽에서 오른쪽으로 전달할 때 transfer를 true로 지정한다. 공통 구간은 scope에 항목 배열로 둔다. |

기존 수동 배치를 읽는 경우 일반 사이트의 site.figure_views는 Markdown 상대 경로를, 한영 설계서는 ko/ 또는 en/ 뒤에 상대 경로를 붙인 값을 키로 쓴다. 값은 페이지의 mermaid 코드 블록 순서대로 작성한 배열이다. 기본 표시를 유지할 자리는 null로 둔다. 별도 렌더링 도구에서는 같은 배열을 _render의 figure_views 인자로 넘긴다.

각 그림에는 sha256, kind, title, note, rows를 지정한다. 처음 보는 독자가 결과를 오해하기 쉬우면 summary에 사용자가 관찰할 결과와 확인 방법을 한두 문장으로 적는다. 두 주체가 있는 sequence와 swimlane은 lanes에 왼쪽과 오른쪽의 이름을 적는다. timeline 이외에는 band 한 필드로 구간을 나눌 수 있다. 분기와 상태에서 새 구간은 앞 구간과 선으로 연결하지 않는다. 병렬 선택지 전체가 같은 다음 단계로 합류할 때만 공통 연결선을 사용한다.

각 설명 항목은 refs, label을 포함한다. detail은 조건이나 결과, tone은 강조가 필요할 때 accent 또는 soft로 둔다. refs는 원래 노드와 연결을 공백으로 구분한다. 모든 노드와 화살표를 정확히 한 번씩 배정한다. 같은 경로의 여러 단계를 한 문장으로 요약할 때도 해당 참조를 모두 적는다. 같은 방향의 두 노드를 잇는 중복 간선은 기본 렌더러를 사용한다.

~~~yaml
site:
  figure_views:
    ko/chapter-01.md:
      - kind: sequence
        sha256: 원문에서_계산한_지문
        title: 요청을 받으면 언제 완료를 알리나요?
        lanes: [호출자, 작업자]
        rows:
          - {from: left, refs: "v1 v1>v2", label: 작업 요청}
          - {from: right, refs: "v2", local: true, label: 작업 처리}
          - {from: right, refs: "v2>v3 v3", label: 완료 알림}
        note: 요청을 받은 시점과 완료를 알리는 시점은 다릅니다.
~~~

지문은 코드 울타리를 제외하고 flowchart TB부터 마지막 연결까지 줄바꿈을 LF로 정규화한 UTF-8 문자열의 SHA-256이다. 마지막 개행은 넣지 않는다. 원문이나 그림 순서가 바뀌면 지문만 교체하지 말고 바뀐 조건을 다시 대조한다. 자동 검사는 참조의 완전성을 확인한다. 문구의 의미와 분기 방향은 검토자가 확인한다. 데스크톱과 모바일에서 확대, 검색, 초점 복원, PDF와 Markdown의 동일한 조건을 확인한다.
