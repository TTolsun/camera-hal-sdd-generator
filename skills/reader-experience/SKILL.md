---
name: reader-experience
description: 독자가 판단할 조건과 결과를 쉽게 찾도록 문단, 절차와 한영 표현을 정리합니다.
---

# reader-experience

[뉴스레터 원문](https://github.com/TTolsun/camera-hal-sw-newsletter/blob/ccf7ab3e7015b5b8bff60b59d7cebef11781658f/src/generator/reporter/readable-prose-prompt.js)의 원칙을 설계서에 맞게 다시 썼습니다. 아래 지침은 편집에만 쓰며 기술적 사실의 근거로 사용하지 않습니다. [원칙](../../style/i-have-adhd.md) 중 설계서에 필요한 내용만 통합했습니다.

## 집필

설계는 적용 조건과 결과, 절차는 첫 행동부터 쓰세요. 한 문단에 한 판단을 담고 예외는 결론 곁에 두세요. 절차만 단계로 나누고 오류는 담백하게 설명하세요. 곁가지를 덜되 필수 분기는 남기세요.

## 독자

약어를 몰라도 첫 판단을 할 수 있는지, 어떤 조건에서 결과가 바뀌는지 원고에서 찾으세요. 배경지식으로 빈틈을 채우지 마세요.

## 설계

이름을 가려도 독자가 관찰과 추론을 구별하고 결과를 예측할 수 있는지 보세요.

## 번역

Recast Korean word order and sentence structure into natural English for a new colleague. Lead with the outcome or first step. Make clear which actions a shared verb governs. Keep conditions beside outcomes. Preserve identifiers, units, negation, exceptions and uncertainty. Separate observations from expectations and suggestions.

## 영문 대조

Check that a newcomer can identify the actor, triggering condition and outcome. Flag lost exceptions, changed scope or certainty, and terms that obscure the next action. Keep stylistic preferences separate from meaning errors.

## 단문

예외는 결과 곁에 두세요.

## 적용 사례

제목과 도입만 먼저 읽고 적용 대상과 현재 상태를 말해 봅니다. 본문까지 읽은 뒤에는 결과가 달라지는 입력 하나를 찾아봅니다. 기획 메모와 모범 답안을 가린 상태에서 원고에 있는 말로 답할 수 있어야 합니다. 아래는 편집 방법을 보여 주는 가상의 사례입니다.

### entry 중간부터 읽는 독자

“앞서 본 과정을 거칩니다” 대신 “협상이 끝나면 반환된 크기로 버퍼를 준비합니다”라고 씁니다. 이 절로 바로 들어와도 출발 상태를 압니다. 고객사는 고정 크기가 필요한 경우의 제약을 찾고, 신입은 어느 값부터 비교할지 압니다. 앞 장 전체를 다시 설명할 필요는 없습니다.

설계 소개에서는 도입 여부를 가르는 결과를 먼저 보여 줍니다. 재현 절차라면 “반환된 크기를 읽습니다”처럼 당장 할 수 있는 일부터 씁니다. 절차에만 순서를 붙이고 제목은 ‘출력 크기 협상’처럼 개념으로 둡니다. 확인을 마친 독자에게 불필요한 다음 행동을 만들지 않습니다.

> 앞 절 없이 읽어도 출발 상태가 보이게 하세요. 절차에서는 첫 행동과 성공을 알아볼 관찰값을 연결하세요.

### branches 예외를 잃지 않는 압축

여섯 오류가 한 문단에 있으면 독자는 어느 경우에 다시 시도할지 놓치기 쉽습니다. 같은 입력으로 재시도 가능한 경우, 입력을 바꿔야 하는 경우, 중단해야 하는 경우로 묶어 봅니다. 실제 계약이 허용하는 행동만 남기고 오류 코드는 모두 보존합니다.

조건과 결과를 나란히 비교할 때는 표가 유용합니다. 순서나 책임이 바뀌면 그림으로 따라갑니다. 기존 출력 형식에 표가 없으면 같은 조건끼리 문단을 나눕니다. 원인이 불명확하면 관찰한 오류와 다음에 비교할 값까지만 씁니다. 읽는 시간을 추정하거나 항목 수에 맞춰 예외를 빼지 않습니다.

> 긴 목록은 독자의 대응이 달라지는 지점에서 묶으세요. 각 오류와 대응을 맞추고 누락된 예외가 없는지 세어 보세요.

### scope 영어에서 달라지는 적용 범위

“후보 하나만 남깁니다”를 “Keep candidates”로 옮기면 개수가 사라집니다. “Keep exactly one candidate”로 복원합니다. “제품 반영 여부는 확인되지 않았습니다”는 “Product inclusion is unconfirmed”입니다. “The product excludes it”은 미확인을 부정으로 바꿉니다.

한 동사가 여러 대상을 거느리면 수식어가 어디까지 적용되는지 대조합니다. “A는 항상 기록하고 B는 실패할 때만 기록합니다”는 “Always log A. Log B only on failure.”로 나눌 수 있습니다. 제목, 본문, 그림에서는 같은 개념을 같은 말로 옮깁니다.

> Check which verb each limit modifies. Preserve exact counts and distinguish unknown from absent.
