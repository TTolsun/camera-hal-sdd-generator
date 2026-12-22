---
name: reader-experience
description: 한영 설계서의 진입점과 읽기 순서를 정하거나 독자가 조건·결과·예외를 스스로 찾을 수 있는지 검토할 때 씁니다.
---

# reader-experience

[뉴스레터 원문](https://github.com/TTolsun/camera-hal-sw-newsletter/blob/ccf7ab3e7015b5b8bff60b59d7cebef11781658f/src/generator/reporter/readable-prose-prompt.js)의 원칙을 설계서에 맞게 다시 썼습니다. 아래 지침은 편집에만 쓰며 기술적 사실의 근거로 사용하지 않습니다. [원칙](../../style/i-have-adhd.md) 중 설계서에 필요한 내용만 통합했습니다.

독자가 중간부터 읽거나 그림에서 본문으로 돌아올 때는 [진입 경로와 한영 대조](references/cases.md)를 봅니다. 독자 검토에는 정답이나 조사 메모를 주지 않습니다.

## 그림

중학생도 읽을 수 있는 쉬운 말로 한 칸에 한 동작만 담으세요. 결론은 맨 위에 한 줄, 조건은 화살표 옆에 쓰세요. 코드 이름은 필요한 곳만 남기고 파일 경로와 긴 해설은 본문에 두세요. 일상어로 바꿔도 주체·조건·예외·수명·비보장은 남겨야 합니다. “실패 시 재호출 불가”보다 “실패하면 다시 부를 수 없음”처럼 짧고 분명하게 쓰세요. 상자와 주석에서 같은 말을 반복하지 마세요.

## 진입점

고객사가 코드 없이도 첫 시도를 결정할 수 있게 하세요. 신입에게는 첫 파일과 다음 함수에서 각각 확인할 사실을 짚어 주세요. 서로 다른 예제를 하나의 제품 경로로 잇지 마세요.

## 집필

설계는 독자가 처한 상황과 필요한 역할, 절차는 첫 행동, 장애 진단은 관찰한 증상에서 시작하세요. 짧은 계약은 조건과 결과부터 써도 됩니다. 한 문단에 한 판단을 담고 예외는 결론 곁에 두세요. 절차만 단계로 나누고 오류는 담백하게 설명하세요. 필수 분기는 남기세요.

## 독자

그림만 읽고도 실행 주체와 분기 조건을 구별할 수 있는지, 반복의 종료 조건과 예외가 빠지지 않았는지 확인하세요. 신호를 보내는 시점과 반환 시점이 같은 것으로 읽히면 지적하세요.

도입만 읽고 어떤 수고를 덜게 되는지 설명해 보세요. 세부 절에서 뒤늦게 이해했다면 그 차이를 적으세요. 약어를 몰라도 적용 한계와 첫 확인값을 찾고 다른 분기의 결과를 예측할 수 있는지 보세요. 제목과 도입만으로 무엇을 해결하는 장인지, 첫 그림을 왜 보는지 판단해 보세요. 배경지식으로 빈틈을 채우지 마세요.

## 설계

이름을 가려도 독자가 관찰과 추론을 구별하고 결과를 예측할 수 있는지 보세요. 검증 질문의 답만 남아 배경·역할을 이해할 수 없거나, 설명을 쉽게 만들면서 예외를 잃은 곳을 짚으세요.

## 번역

Recast Korean word order and sentence structure into natural English for a new colleague. Lead with the outcome or first step. Make clear which actions a shared verb governs. Keep conditions beside outcomes. Preserve identifiers, units, negation, exceptions and uncertainty. Separate observations from expectations and suggestions.

## 영문 대조

Check that a newcomer can identify the actor, triggering condition and outcome. Flag lost exceptions, changed scope or certainty, and terms that obscure the next action. Keep stylistic preferences separate from meaning errors.

## 단문

예외는 결과 곁에 두세요.
