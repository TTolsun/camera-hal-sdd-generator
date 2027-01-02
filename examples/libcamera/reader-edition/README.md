# libcamera의 한 프레임과 제품 연동

공개판은 문서 안내와 용어집, 고객사 6편, 신입 개발자 10편으로 구성합니다. 이 숫자는 이번 편집의 결과입니다. 다음 판은 [독자별 목차 대조](../../../docs/concepts/reader-quality.md#독자별-목차-대조)부터 시작합니다.

- [목차](book.json)에서 두 독자가 맡은 과업을 대조합니다. [원고](chapters)는 한영 문단 쌍, 절 ID, 선택한 그림과 연결할 절을 담습니다. 장을 합칠 때는 새 질문에 맞게 중심 장을 다시 쓰고 더는 쓰지 않는 원고를 목차와 함께 제거합니다.
- [변경표](chapter-changes.json)는 이전 웹 주소와 새 위치를 연결합니다. 목차에서 빠진 장을 검색이나 내려받기 파일에 남기지 않습니다. 장과 절을 바꿀 때는 용어집의 참조와 한영 본문 링크도 확인합니다.
- [이번 판의 검토 기록](review.json)에 판정과 남은 한계가 있습니다. 이전 편집 기록과 입력 보관본은 과거 결과를 추적할 때 사용합니다. 생성기는 보관본에서 선택한 그림, 용어와 화면 번역을 꺼내며 과거 본문 편집을 다시 실행하지 않습니다.

## 재생성과 발행

공개 소스 커밋, 그림 보관본의 지문과 검토한 한영 원고가 일치하는 환경에서 새 출력 디렉터리를 사용합니다. 다른 커밋으로 바뀌면 영향을 받은 근거와 원고부터 검토합니다.

~~~sh
python examples/libcamera/reader-edition/render.py "$LIBCAMERA" "$MERMAID" "$OUT"
~~~

빌드가 성공하면 site 디렉터리와 함께 reading-pages.json, relocations.json, next-review.json이 나옵니다. 앞 두 파일은 공개 저장소의 publication 아래 목록과 이동표에 대응합니다. 마지막 파일은 다음 판을 시작할 때만 변경표의 기초로 사용합니다. 이번 판을 같은 입력으로 재현할 수 있도록 이번 변경표는 유지합니다.

한영 메뉴, 절 제목, 그림과 도착점을 대조합니다. 기존 제목 지문을 확인하고 변경이 승인된 제목으로 새 지문을 계산한 뒤 공개 저장소에서 다음 검사를 실행합니다.

~~~sh
python -m sdd.publish_site examples/libcamera/publication.json "$PUBLIC_REPO" --stage "$OUT/site"
python "$PUBLIC_REPO/publication/check_edition.py"
~~~

게시 전에는 사이트 매니페스트의 outputs 전체를 대조합니다. 사내 HAL의 소스와 배포 설정은 이 공개 예제에 포함하지 않습니다.
