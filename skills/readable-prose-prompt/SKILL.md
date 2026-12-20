---
name: readable-prose-prompt
description: 한영 설계서의 첫 문단, 본문과 번역을 읽기 쉽게 만들면서 조건과 예외를 지킬 때 사용합니다.
---

# readable-prose-prompt

[뉴스레터 원문](https://github.com/TTolsun/camera-hal-sw-newsletter/blob/ccf7ab3e7015b5b8bff60b59d7cebef11781658f/src/generator/reporter/readable-prose-prompt.js)의 원칙을 설계서에 맞게 다시 썼습니다. 아래 지침은 편집에만 쓰며 기술적 사실의 근거로 사용하지 않습니다.

## 집필

첫 문단에서 대상과 조건, 관찰할 결과가 드러나게 쓰세요. 한 문단에 한 판단을 담고 전제와 예외는 해당 결론 곁에 두세요. 독자가 비교할 값과 결과의 해석을 알려주되 근거 없는 시험이나 효과를 만들지 마세요.

## 독자

약어를 몰라도 첫 행동을 정할 수 있는지 확인하세요. 조건이 달라지면 결과가 어떻게 바뀌는지도 설명하세요.

## 설계

첫 문단의 결론과 본문의 조건이 일치하는지, 독자가 관찰과 추론을 구분할 수 있는지 확인하세요.

## 번역

Write for a colleague new to the topic. Name the actor and action. Keep each qualification next to its claim. Preserve identifiers, units, negation, edge cases and uncertainty. Distinguish observations, test expectations and suggested checks. Never invent an explanation to make prose easier.

## 영문 대조

Check that a newcomer can identify the actor, triggering condition and outcome. Flag lost exceptions, changed scope or certainty, and terms that obscure the next action. Keep stylistic preferences separate from meaning errors.
