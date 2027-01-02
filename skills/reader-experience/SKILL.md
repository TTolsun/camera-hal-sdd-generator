---
name: reader-experience
description: 한영 설계서의 진입점과 읽기 순서를 정하거나 독자가 조건·결과·예외를 스스로 찾을 수 있는지 검토할 때 씁니다.
---

# reader-experience

동작 설계 문서에서는 거짓 동작과 근거 없는 단정은 Critical, 필수 조건 누락과 독자가 지정된 과업을 수행할 수 없는 문제는 Major로 판단한다. 단순한 표현 선호, 반복, 공백은 Minor로 남기고 수정을 요구하지 않는다. 실제로 잘못 선택하게 되는 행동이나 읽을 수 없는 정보가 무엇인지 근거와 함께 명시한다.

컴포넌트의 점선은 사용 방향, 클래스의 빈 삼각형은 기반 타입을 향한다. 실행 파일과 환경은 배치도에서 확인한다. 타이밍도에는 관측 단위와 시험 조건, 측정에서 판단할 수 없는 범위를 가까이 둔다. 고객사가 지원 기기나 처리 속도를 오해하지 않는지 확인한다. 개발자는 근거 파일에서 다음에 열 선언과 호출을 찾을 수 있어야 한다.

설계 본문은 UML을 우선한다. 고객사가 찾는 Vendor 기능 구현 진입점과 신입이 추적할 내부 호출 흐름을 구분한다. 한 그림에서 독자가 찾아야 할 결과를 한 문장으로 정한다. 상태 머신은 전후 상태, 활동도는 병행 가능한 작업과 합류 여부, 시퀀스는 호출 방향과 반환을 소스와 대조한다. 한 경로의 종료를 전체 작업의 완료로 잘못 읽을 여지가 있는지 확인한다. 필수 조건은 그림에 유지하고 긴 인용은 가까운 상세 설명에 둔다. 문서 안내의 대표 이미지는 선택 사항이다.

[뉴스레터 원문](https://github.com/TTolsun/camera-hal-sw-newsletter/blob/ccf7ab3e7015b5b8bff60b59d7cebef11781658f/src/generator/reporter/readable-prose-prompt.js)의 원칙을 설계서에 맞게 다시 썼습니다. 아래 지침은 편집에만 쓰며 기술적 사실의 근거로 사용하지 않습니다. [원칙](../../style/i-have-adhd.md) 중 설계서에 필요한 내용만 통합했습니다.

독자가 중간부터 읽거나 그림에서 본문으로 돌아올 때는 [진입 경로와 한영 대조](references/cases.md)를 봅니다. 독자 검토에는 정답이나 조사 메모를 주지 않습니다.

## 그림

첫 사례에 뒤 사례의 수치를 섞지 마세요. 예시와 실측을 구분하고, 그림만 읽어도 판단이 달라지는 전제는 해당 그림에 남기세요.

전후 값과 필수 조건은 모델에서 직접 표시합니다. 그림의 핵심 동작, 확인할 값과 상세 근거를 분리하세요. 첫눈에 결과와 차이가 보여야 합니다. 제목은 명사구, 요약은 한 줄, 한 칸에는 동작 하나와 바뀐 값만 남깁니다. 조건은 연결선에, 예외는 짧은 줄로 따로 둡니다. 찾을 때 필요한 코드 이름과 기술 용어는 유지합니다. 주체, 실패 반환값, 병행 실행, 소유권과 비보장 조건을 줄이는 과정에서 잃지 마세요.

## 진입점

For Vendors는 고객사가 제품 특징을 설명하고 설정만으로 가능한 일과 직접 구현할 인터페이스를 구분해 실제 진입점을 찾는지 확인하세요. For Developers는 신입이 대표 동작을 따라 첫 클래스·함수와 다음 객체의 역할을 설명하는지 확인하세요. 지원 여부나 함수 이름만 답하면 해당 과제를 통과시키지 마세요. 서로 다른 예제를 하나의 제품 경로로 잇지 마세요.

## 집필

설계는 독자가 처한 상황과 필요한 역할, 절차는 첫 행동, 장애 진단은 관찰한 증상에서 시작하세요. 짧은 계약은 조건과 결과부터 써도 됩니다. 한 문단에 한 판단을 담고 예외는 결론 곁에 두세요. 절차만 단계로 나누고 오류는 담백하게 설명하세요. 필수 분기는 남기세요.

## 독자

실행 명령이나 반환 조건을 링크 하나로 대체하지 마세요. 성공과 실패 뒤 각각 필요한 절로 바로 갈 수 있는지 보세요. 긴 지원 목록은 기능별 표로 묶고 미지원 결과도 곁에 두세요.

고객사 개발자가 제품의 특징과 Vendor 구현 진입점을 구별해 찾았는지, 신입 개발자가 첫 코드에서 다음 객체로 넘어가는 이유를 설명하는지 확인하세요. 그림만 읽고도 실행 주체와 분기 조건을 구별할 수 있는지, 반복의 종료 조건과 예외가 빠지지 않았는지 확인하세요. 신호를 보내는 시점과 반환 시점이 같은 것으로 읽히면 지적하세요.

도입만 읽고 어떤 수고를 덜게 되는지 설명해 보세요. 세부 절에서 뒤늦게 이해했다면 그 차이를 적으세요. 약어를 몰라도 적용 한계와 첫 확인값을 찾고 다른 분기의 결과를 예측할 수 있는지 보세요. 제목과 도입만으로 무엇을 해결하는 장인지, 첫 그림을 왜 보는지 판단해 보세요. 배경지식으로 빈틈을 채우지 마세요.

## 설계

이름을 가려도 독자가 관찰과 추론을 구별하고 결과를 예측할 수 있는지 보세요. 검증 질문의 답만 남아 배경·역할을 이해할 수 없거나, 설명을 쉽게 만들면서 예외를 잃은 곳을 짚으세요.

## 번역

Keep diagnostic strings and command lines verbatim. Translate each figure’s own assumptions and limits, including notes below the drawing.

Recast Korean word order and sentence structure into natural English for a new colleague. Lead with the outcome or first step. Make clear which actions a shared verb governs. Keep conditions beside outcomes. Preserve identifiers, units, negation, exceptions and uncertainty. Separate observations from expectations and suggestions.

## 영문 대조

Compare visible diagram labels, table rows and definition links at the same step. Check the success and recovery links independently.

Check that a newcomer can identify the actor, triggering condition and outcome. Flag lost exceptions, changed scope or certainty, and terms that obscure the next action. Keep stylistic preferences separate from meaning errors.

## 단문

예외는 결과 곁에 두세요.
