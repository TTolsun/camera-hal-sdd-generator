---
name: reader-experience
description: 한영 설계서의 진입점과 읽기 순서를 정하거나 독자가 조건·결과·예외를 스스로 찾을 수 있는지 검토할 때 씁니다.
---

# reader-experience

[뉴스레터 원문](https://github.com/TTolsun/camera-hal-sw-newsletter/blob/ccf7ab3e7015b5b8bff60b59d7cebef11781658f/src/generator/reporter/readable-prose-prompt.js)의 원칙을 설계서에 맞게 다시 썼습니다. 아래 지침은 편집에만 쓰며 기술적 사실의 근거로 사용하지 않습니다. [원칙](../../style/i-have-adhd.md) 중 설계서에 필요한 내용만 통합했습니다.

독자가 중간부터 읽거나 그림에서 본문으로 돌아올 때는 [진입 경로와 한영 대조](references/cases.md)를 봅니다. 독자 검토에는 정답이나 조사 메모를 주지 않습니다.

## 집필

설계는 적용 조건과 결과, 절차는 첫 행동부터 쓰세요. 한 문단에 한 판단을 담고 예외는 결론 곁에 두세요. 절차만 단계로 나누고 오류는 담백하게 설명하세요. 필수 분기는 남기세요.

## 독자

약어를 몰라도 적용 한계와 첫 확인값을 찾고 다른 분기의 결과를 예측할 수 있는지 보세요. 배경지식으로 빈틈을 채우지 마세요.

## 설계

이름을 가려도 독자가 관찰과 추론을 구별하고 결과를 예측할 수 있는지 보세요.

## 번역

Recast Korean word order and sentence structure into natural English for a new colleague. Lead with the outcome or first step. Make clear which actions a shared verb governs. Keep conditions beside outcomes. Preserve identifiers, units, negation, exceptions and uncertainty. Separate observations from expectations and suggestions.

## 영문 대조

Check that a newcomer can identify the actor, triggering condition and outcome. Flag lost exceptions, changed scope or certainty, and terms that obscure the next action. Keep stylistic preferences separate from meaning errors.

## 단문

예외는 결과 곁에 두세요.
