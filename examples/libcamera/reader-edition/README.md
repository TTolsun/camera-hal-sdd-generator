# 기능별 구현 안내와 신입 개발자용 읽기 경로

공개 libcamera 9b18b442의 1~11장에 적용한 편집 결과다. 문서 안내와 용어집을 공통으로 두고 고객사용 7개와 신입 개발자용 11개 문서를 발행한다. [독자별 기준](../../../docs/concepts/reader-quality.md#독자별-기준)을 적용한다.

- projection.json은 기존 원고에서 가져온 절의 순서, 통합한 네 주소의 이동표와 입력 지문을 담는다. V는 기능별 구현 안내, D는 신입 개발자용 코드 읽기 순서다. 이후 장도 역할별 과제를 먼저 정한다. 전권의 주제 대조표와 발행할 문서 수는 따로 관리한다.
- inputs.zip에는 공개 원고와 그림, 번역 대조표, 용어와 메뉴를 담았다. 편집 시 각 절과 두 언어의 그림을 함께 옮긴다. 원고 수정 시 해당 항목의 번역과 검토를 갱신한 뒤 새 입력 지문을 기록한다. 이전 판의 단순 재빌드는 새 검토로 집계하지 않는다.
- 구성 파일과 소스 체크아웃 경로에 따라 빌드 ID가 달라질 수 있다. 같은 판본의 재현 여부는 모든 출력 파일의 경로와 해시로 확인한다.

생성기 루트에서 src를 PYTHONPATH에 지정한다. 공개 소스 체크아웃, 로컬 Mermaid 자산 디렉터리, 새 출력 경로를 차례대로 전달한다.

```sh
python examples/libcamera/reader-edition/render.py "$LIBCAMERA" "$MERMAID" "$OUT"
python -m sdd.publish_site examples/libcamera/publication.json "$PUBLIC_REPO" --stage "$OUT/site"
python "$PUBLIC_REPO/publication/check_edition.py"
```

새 발행본에서는 먼저 공개 저장소의 문서 목록, 이동표와 검토한 제목 지문을 대조한다. 조사 범위는 공개 예제에 한정된다. 사내 HAL에 적용할 때는 실제 확장 인터페이스와 지원 조건을 확인한다.
