# #251 공개 준비 시험의 원본

**이 디렉터리는 공개 mini HAL의 시험 기록입니다. 실제 사내 제품의 입력이나 결과가 없습니다.** [판정·실패·미검증 범위](../../../../docs/inhouse/records/issue251-public.md)를 먼저 읽으세요.

`runs/mini-hal/`은 실제 생성·변경 시험의 보고서, `initial-render-check-failure/`는 최초 시험 도구 실패, `independent-review*`는 별도 검토의 판정, `cli-failure-retry/`는 CLI 실패·재개·반복 진단 요약을 제공합니다. 원래 실행 경로와 시각을 유지하며 생성·검토·사람 승인 상태를 합치지 않습니다.

원본 275개는 [native-evidence.zip](https://github.com/TTolsun/camera-hal-sdd-generator/blob/2e07f51d1205216835fa2026ff4c7cf55579bf7c/examples/libcamera/validation/issue251/runs/native-evidence.zip)에 경로와 바이트를 그대로 묶었습니다. [ZIP 체크섬과 범위](native-evidence.json)를 먼저 대조하세요. ZIP 내부 `ARCHIVE-MANIFEST.json`은 `runs/` 기준 상대 경로별 SHA-256을 담습니다. 원고·그림·두 커밋 소스·전체 요청·응답·stdout·실행 로그를 포함하며, 원본 해시를 바꾸거나 새 성공 기록으로 만들지 않았습니다.

`runs/issue251-extra.py`와 `runs/issue251-repeat.py`는 당시 작업 공간 경로를 사용하는 공개 시험 스크립트입니다. 보관 자료를 운영 설정으로 실행하지 않습니다. 새 재현은 생성기의 `tools/evaluate_visuals.py`를 새 출력 경로에서 실행하고 별도 검토 설정을 사용하세요. ZIP을 풀면 원본 영수증은 `project/build/prompts/calls/`와 검토 폴더의 `prompts/calls/`에서 확인할 수 있습니다. 상대 stdout 경로를 유지하도록 대응 `cli/` 기록도 함께 보관했습니다.

사내 자료는 이 디렉터리에 추가하지 않습니다. 다음 단계는 [사내 파일럿 안내](../../../../docs/inhouse/pilot.md)입니다.

반입 ZIP은 긴 경로의 과거 원본 `runs/`를 제외합니다. 그 패키지에서 위 원본을 대조하려면 [공개 저장소의 보존 기록](https://github.com/TTolsun/camera-hal-sdd-generator/tree/b043a37cfe0e0576c7330f237c793034388e56dd/examples/libcamera/validation/issue251/runs)을 별도로 확인하세요. 사내 실행의 필수 네트워크 의존성은 아닙니다.
