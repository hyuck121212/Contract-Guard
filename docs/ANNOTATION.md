# 라벨 기준서

## 필드
문서에 적힌 글자 구간을 그대로 표시한다. 조사와 문장부호는 빼고, 단위와 "금", 괄호 속 숫자 금액은 포함한다. 정규화한 값은 따로 만든다.

| 구분 | 필드 | 정규화 |
|---|---|---|
| 당사자·대상 | PARTY_A, PARTY_B, OBJECT, JOB, PLACE | 공백만 정리 |
| 금액 | DEPOSIT, RENT, MGMT, TOTAL, DOWN, MIDDLE, BALANCE, PRINCIPAL, WAGE | 원 단위 정수. 한글과 숫자가 다르면 불일치로 표시 |
| 날짜 | START, END, DATE, HANDOVER | YYYY-MM-DD. 없는 날짜는 값을 비움 |
| 시간 | HOURS, BREAK | 분 |
| 비율 | RATE, PENALTY | 퍼센트. 월·연 단위는 원문에서 판단 |
| 조건 | DUE, HOLIDAY, REFUND, REVISION, RENEWAL | 공백만 정리 |

같은 줄에 비슷한 값이 있어도 필드가 아니면 표시하지 않는다. 예: 중도금 지급일, 전용면적, 등기 열람일, 중개보수.

## 조항 분류(24종)
other, parties, purpose, object, scope, deposit, payment, period, handover, repair, inspection, worktime, wage, holiday, termination, refund, penalty, liability, change, ip, confidentiality, dispute, duty, special.

공식 양식은 조 제목의 핵심어로 붙인 약한 라벨이다. 사람이 하나씩 검수하지 않았으므로 공식 양식의 조항 점수에는 라벨 자체의 오류가 섞여 있다.

## 확인 필요 개념(24종)
다시 확인할 이유가 있는 문구를 뜻하며 위법이나 무효를 뜻하지 않는다. 같은 주제라도 권리와 절차를 정상적으로 정한 문장은 `none`이다.

| 표시한다 | 표시하지 않는다 |
|---|---|
| 임차인은 전입신고를 하지 않기로 한다 | 임차인은 입주일에 전입신고를 한다 |
| 보증금은 다음 세입자가 구해진 후 반환한다 | 계약 만료일에 보증금을 반환한다 |
| 퇴사하면 위약금 50만원을 낸다 | 퇴사할 때는 30일 전에 알린다 |
| 회사는 어떤 경우에도 책임지지 않는다 | 고의·과실로 손해를 입히면 배상한다 |

개념별 제목, 설명, 질문, 근거 조문, 적용 조건은 `backend/contract_guard/review.py`의 `C`에 있다.

## 판정하지 않는 것
사기 여부, 안전성, 적법성, 유효·무효, 당사자의 의도. 라벨과 화면 어디에도 이런 분류를 두지 않는다.
