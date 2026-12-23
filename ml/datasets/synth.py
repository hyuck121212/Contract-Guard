"""가상 계약서 생성기: 7개 유형 × 4개 양식 계열. 필드 위치·정답값·심어 둔 확인 항목을 함께 만든다.

표기: {KEY}=필드, [a|b]=표현 변형, 줄 앞 @cat=조항 분류. 계열 0,1=학습 / 2=검증 / 3=평가.
"""

import datetime as dt
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ml/datasets"), str(ROOT / "ml/ocr")]
from bank import pick  # noqa: E402
from textgen import han_amount  # noqa: E402

FAMILY_SPLIT = {0: "train", 1: "train", 2: "val", 3: "test"}
TYPES = {
    "lease": "주택 임대차(전세·월세)",
    "sale": "부동산 매매",
    "labor": "근로·아르바이트",
    "service": "용역·외주·프리랜서",
    "consumer": "소비자 거래·구독",
    "goods": "개인 간 물품 매매",
    "loan": "금전 차용",
}

T = {
    "lease": [
        [
            "[주택임대차계약서|주택 임대차 계약서|전월세 계약서]",
            "@parties 임대인 {PARTY_A}과 임차인 {PARTY_B}은 아래와 같이 임대차계약을 체결한다.",
            "1. 임차주택의 표시",
            "@object [소재지|주소] : {OBJECT}",
            "@object 임대할 부분 : 전부 (전용면적 {M2}㎡)",
            "2. 계약내용",
            "@deposit 제1조(보증금과 차임) 위 부동산의 임대차에 관하여 보증금과 차임을 아래와 같이 지불하기로 한다.",
            "@deposit [보증금|임대보증금] : {DEPOSIT}",
            "@payment 계약금 : {DOWN} 은 계약 시에 지불하고 영수함",
            "@payment 중도금 : {MIDDLE} 은 {MIDDLE_DATE}에 지불한다",
            "@payment 잔금 : {BALANCE} 은 {BALANCE_DATE}에 지불한다",
            "@payment [차임|월세] : {RENT} 은 {DUE}에 지불한다",
            "@payment 관리비 : {MGMT}",
            "@period 제2조(임대차기간) 임대인은 임차주택을 {HANDOVER}까지 임차인에게 인도하고, 임대차기간은 {START}부터 {END}까지로 한다.",
            "@repair 제3조(입주 전 수리) 임대인과 임차인은 임차주택의 수리가 필요한 시설물 및 비용부담에 관하여 합의한다.",
            "@special [특약사항|특약]",
            "#RISK",
            "작성일 : {DATE}",
            "임대인 {PARTY_A} (연습용)  임차인 {PARTY_B} (연습용)",
        ],
        [
            "[부동산 월세 계약서|부동산 전세 계약서|부동산 임대차 계약서]",
            "@object 부동산의 표시  소재지 {OBJECT}",
            '@parties 제1조 [임대인(이하 "갑")|갑] {PARTY_A}, [임차인(이하 "을")|을] {PARTY_B} 쌍방은 합의에 의하여 다음과 같이 계약한다.',
            "@deposit 제2조 임차인은 [임차보증금|전세보증금] {DEPOSIT}을 다음과 같이 지급한다.",
            "@payment [계약금|계 약 금] {DOWN} 계약과 동시에 지급",
            "@payment [잔금|잔 금] {BALANCE} {BALANCE_DATE} 지급",
            "@payment [월세|월 차임] {RENT} [선불|후불] {DUE} 지급",
            "@payment 월 관리비는 {MGMT}으로 한다.",
            "@period 제3조 임대차 기간은 {START}부터 {END}까지 [24개월로|] 한다.",
            "@handover 제4조 갑은 {HANDOVER}에 위 부동산을 을에게 인도한다.",
            "@termination 제5조 을이 2회 이상 차임을 연체한 때에는 갑은 계약을 해지할 수 있다.",
            "@special 제6조 특별히 약정하는 사항",
            "#RISK",
            "계약일자 {DATE}",
        ],
        [
            "임대차 약정서",
            "@parties 집주인: {PARTY_A} / 세입자: {PARTY_B}",
            "@object 빌리는 집: {OBJECT}",
            "@deposit 맡기는 돈(보증금) {DEPOSIT}",
            "@payment - 계약할 때 {DOWN}",
            "@payment - 이사하는 날({BALANCE_DATE}) {BALANCE}",
            "@payment 매달 내는 돈 {RENT}, 내는 날은 {DUE}",
            "@payment 공동 관리비 {MGMT}",
            "@period 사는 기간 {START} ~ {END}",
            "@handover 열쇠 넘겨주는 날 {HANDOVER}",
            "@special 서로 약속한 것",
            "#RISK",
            "쓴 날 {DATE}",
        ],
        [
            "주거용 건물 임대차 계약",
            "@object 목적물: {OBJECT}",
            "@deposit 임대차보증금 총액 {DEPOSIT} 중",
            "@payment 가. 계약 체결 시 지급액 {DOWN}",
            "@payment 나. 중간 지급액 {MIDDLE} (지급일 {MIDDLE_DATE})",
            "@payment 다. 최종 지급액 {BALANCE} (지급일 {BALANCE_DATE})",
            "@payment 월 임대료 {RENT} / 납부일 {DUE}",
            "@payment 관리비 월 {MGMT}",
            "@period 존속기간: {START}부터 {END}까지",
            "@handover 인도예정일: {HANDOVER}",
            "@special 추가 합의사항",
            "#RISK",
            "{DATE} 체결",
            "@parties 임대하는 사람 {PARTY_A}, 임차하는 사람 {PARTY_B}",
        ],
    ],
    "sale": [
        [
            "[부동산매매계약서|부동산 매매 계약서|아파트 매매계약서]",
            "@object 부동산의 표시 소재지 : {OBJECT}",
            "@object 면적 : {M2}㎡",
            "@parties 매도인 {PARTY_A}과 매수인 {PARTY_B}은 다음과 같이 매매계약을 체결한다.",
            "@payment 제1조(매매대금) [매매대금|매매금액] : {TOTAL}",
            "@payment 계약금 : {DOWN} 은 계약 시에 지불하고 영수함",
            "@payment 중도금 : {MIDDLE} 은 {MIDDLE_DATE}에 지불한다",
            "@payment 잔금 : {BALANCE} 은 {BALANCE_DATE}에 지불한다",
            "@handover 제2조(소유권 이전) 매도인은 잔금 수령과 동시에 소유권이전등기에 필요한 서류를 교부하고 {HANDOVER}에 부동산을 인도한다.",
            "@liability 제3조(제한물권 등의 소멸) 매도인은 근저당권 등 소유권 행사를 제한하는 사유가 있을 때에는 잔금일까지 이를 말소한다.",
            "@termination 제4조(계약의 해제) 중도금 지급 전까지 매도인은 계약금의 배액을 상환하고, 매수인은 계약금을 포기하고 계약을 해제할 수 있다.",
            "@special 특약사항",
            "#RISK",
            "{DATE}",
            "매도인 {PARTY_A}  매수인 {PARTY_B}",
        ],
        [
            "[토지 및 건물 매매계약서|주택 매매계약서|부동산 매매계약]",
            "@parties 매도인(갑) {PARTY_A} 매수인(을) {PARTY_B}",
            "@object 매매 목적물 {OBJECT}",
            "@payment 제1조 위 부동산의 [매매가격|총 매매대금]은 {TOTAL}으로 한다.",
            "@payment 제2조 계약금 {DOWN}은 계약 당일 지급한다.",
            "@payment 제3조 잔금 {BALANCE}은 {BALANCE_DATE}까지 지급한다.",
            "@handover 제4조 갑은 {HANDOVER}까지 목적물을 명도한다.",
            "@termination 제5조 당사자 일방이 계약을 위반한 경우 상대방은 서면으로 최고하고 계약을 해제할 수 있다.",
            "@special 제6조 특약",
            "#RISK",
            "계약일 {DATE}",
        ],
        [
            "집 사고팔기 약정서",
            "@parties 파는 사람: {PARTY_A} / 사는 사람: {PARTY_B}",
            "@object 사고파는 부동산: {OBJECT}",
            "@payment 거래 금액 {TOTAL}",
            "@payment - 약정금 {DOWN}",
            "@payment - 중간금 {MIDDLE}, {MIDDLE_DATE}",
            "@payment - 나머지 {BALANCE}, {BALANCE_DATE}",
            "@handover 넘겨주는 날 {HANDOVER}",
            "@special 서로 약속한 것",
            "#RISK",
            "쓴 날 {DATE}",
        ],
        [
            "부동산 양도·양수 계약",
            "@object 목적 부동산: {OBJECT}",
            "@payment 양도가액 {TOTAL}",
            "@payment 가. 계약 체결 시 {DOWN}",
            "@payment 나. 2차 지급 {MIDDLE} (지급일 {MIDDLE_DATE})",
            "@payment 다. 최종 지급 {BALANCE} (지급일 {BALANCE_DATE})",
            "@handover 점유 이전일: {HANDOVER}",
            "@special 추가 합의사항",
            "#RISK",
            "{DATE} 체결",
            "@parties 양도하는 사람 {PARTY_A}, 양수하는 사람 {PARTY_B}",
        ],
    ],
    "labor": [
        [
            "[표준근로계약서|근로계약서|기간제 근로계약서]",
            '@parties {PARTY_A}(이하 "사업주"라 함)과 {PARTY_B}(이하 "근로자"라 함)은 다음과 같이 근로계약을 체결한다.',
            "@period 1. 근로계약기간 : {START}부터 {END}까지",
            "@scope 2. 근무장소 : {PLACE}",
            "@scope 3. 업무의 내용 : {JOB}",
            "@worktime 4. 소정근로시간 : {HOURS} (휴게시간 : {BREAK})",
            "@holiday 5. 근무일/휴일 : 매주 5일 근무, 주휴일 {HOLIDAY}",
            "@wage 6. 임금",
            "@wage - [시간급|시급|월급] : {WAGE}",
            "@wage - 임금지급일 : {DUE}",
            "@wage - 지급방법 : 근로자 명의 예금통장에 입금",
            "@holiday 7. 연차유급휴가 : 근로기준법에서 정하는 바에 따라 부여함",
            "@special 8. 기타",
            "#RISK",
            "{DATE}",
        ],
        [
            "[아르바이트 근로계약서|단시간근로자 계약서|시간제 근로계약서]",
            "@parties 사용자 {PARTY_A} / 근로자 {PARTY_B}",
            "@period 제1조(계약기간) {START} ~ {END}",
            "@scope 제2조(근무장소 및 업무) [근무지|장소]는 {PLACE}, 담당 업무는 {JOB}으로 한다.",
            "@worktime 제3조(근로시간) 근무시간은 {HOURS}이며 휴게시간은 {BREAK}으로 한다.",
            "@wage 제4조(임금) [임금은|급여는] {WAGE}으로 하고 {DUE}에 지급한다.",
            "@holiday 제5조(휴일) 주휴일은 {HOLIDAY}로 한다.",
            "@special 제6조(기타 사항)",
            "#RISK",
            "작성일 {DATE}",
        ],
        [
            "일자리 약속서",
            "@parties 가게(사장): {PARTY_A} / 일하는 사람: {PARTY_B}",
            "@period 일하는 기간 {START}에서 {END}",
            "@scope 일하는 곳 {PLACE}",
            "@scope 하는 일 {JOB}",
            "@worktime 일하는 시간 {HOURS}, 쉬는 시간 {BREAK}",
            "@wage 받는 돈 {WAGE}",
            "@wage 받는 날 {DUE}",
            "@holiday 쉬는 날 {HOLIDAY}",
            "@special 서로 약속한 것",
            "#RISK",
            "쓴 날 {DATE}",
        ],
        [
            "고용 조건 합의서",
            "@period 고용기간: {START}부터 {END}까지",
            "@scope 근로 제공 장소: {PLACE}",
            "@scope 직무: {JOB}",
            "@worktime 시업·종업: {HOURS} / 휴식: {BREAK}",
            "@wage 보수: {WAGE}",
            "@wage 보수 지급 기일: {DUE}",
            "@holiday 유급 주휴: {HOLIDAY}",
            "@special 추가 합의사항",
            "#RISK",
            "{DATE} 체결",
            "@parties 고용하는 사람 {PARTY_A}, 고용되는 사람 {PARTY_B}",
        ],
    ],
    "service": [
        [
            "[용역계약서|업무위탁계약서|외주용역 계약서]",
            '@parties {PARTY_A}(이하 "갑")과 {PARTY_B}(이하 "을")은 다음과 같이 용역계약을 체결한다.',
            "@purpose 제1조(목적) 본 계약은 갑이 을에게 위탁하는 업무의 수행에 필요한 사항을 정함을 목적으로 한다.",
            "@scope 제2조(업무의 범위) 을은 {JOB} 업무를 수행한다.",
            "@period 제3조(계약기간) {START}부터 {END}까지로 한다.",
            "@payment 제4조(용역대금) [용역대금은|계약금액은] {TOTAL}으로 한다.",
            "@payment 선금 {DOWN}은 계약 체결 시 지급하고, 잔금 {BALANCE}은 {DUE} 지급한다.",
            "@handover 제5조(납품) 을은 {HANDOVER}까지 결과물을 납품한다.",
            "@inspection 제6조(검수) 갑은 납품일로부터 7일 이내에 검수 결과를 통지한다.",
            "@scope 제7조(수정) 무상 수정은 {REVISION}로 한다.",
            "@penalty 제8조(지체상금) 지체 1일당 계약금액의 {PENALTY}를 지체상금으로 한다.",
            "@special 제9조(특약사항)",
            "#RISK",
            "{DATE}",
        ],
        [
            "[프리랜서 계약서|프리랜서 용역 계약서|개발 외주 계약서]",
            "@parties 위탁자 {PARTY_A} 수탁자 {PARTY_B}",
            "@scope 1. 업무 내용: {JOB}",
            "@period 2. 수행 기간: {START} ~ {END}",
            "@handover 3. 납품 기한: {HANDOVER}",
            "@payment 4. 보수: 총 {TOTAL}",
            "@payment 착수금 {DOWN} / 완료금 {BALANCE}",
            "@payment 5. 지급 시기: {DUE}",
            "@scope 6. 수정 횟수: {REVISION}",
            "@penalty 7. 지연 배상: 1일당 {PENALTY}",
            "@special 8. 그 밖의 조건",
            "#RISK",
            "계약일 {DATE}",
        ],
        [
            "작업 의뢰 약속서",
            "@parties 맡기는 쪽: {PARTY_A} / 작업하는 쪽: {PARTY_B}",
            "@scope 맡기는 일 {JOB}",
            "@period 작업하는 기간 {START}에서 {END}",
            "@handover 결과물 주는 날 {HANDOVER}",
            "@payment 작업비 {TOTAL}",
            "@payment - 먼저 주는 돈 {DOWN}",
            "@payment - 끝나고 주는 돈 {BALANCE}, {DUE}",
            "@scope 고쳐 주는 횟수 {REVISION}",
            "@special 서로 약속한 것",
            "#RISK",
            "쓴 날 {DATE}",
        ],
        [
            "도급 및 제작 합의서",
            "@scope 과업: {JOB}",
            "@period 이행기간: {START}부터 {END}까지",
            "@handover 최종 인도 기일: {HANDOVER}",
            "@payment 도급금액 {TOTAL}",
            "@payment 가. 계약 체결 시 {DOWN}",
            "@payment 나. 최종 지급 {BALANCE} ({DUE})",
            "@scope 보완 요청 한도: {REVISION}",
            "@penalty 이행 지체 시 일 {PENALTY}",
            "@special 추가 합의사항",
            "#RISK",
            "{DATE} 체결",
            "@parties 도급하는 사람 {PARTY_A}, 수급하는 사람 {PARTY_B}",
        ],
    ],
    "consumer": [
        [
            "[서비스 이용계약서|회원 가입 계약서|헬스장 이용계약서|학원 수강계약서]",
            "@parties 사업자 : {PARTY_A}  회원 : {PARTY_B}",
            "@scope 제1조(서비스 내용) 이용 상품 : {OBJECT}",
            "@payment 제2조(이용요금) [이용요금|총 이용금액] : {TOTAL}",
            "@period 제3조(이용기간) {START}부터 {END}까지",
            "@refund 제4조(청약철회) 회원은 {REFUND} 청약을 철회할 수 있습니다.",
            "@penalty 제5조(중도해지) 중도해지 위약금은 {PENALTY}로 합니다.",
            "@change 제6조(갱신) {RENEWAL}",
            "@special 제7조(기타 약정)",
            "#RISK",
            "{DATE}",
        ],
        [
            "[정기구독 신청서|구독 서비스 계약서|온라인 구매 계약서]",
            "@parties 판매자 {PARTY_A} / 구매자 {PARTY_B}",
            "@object 상품명: {OBJECT}",
            "@payment 결제금액: {TOTAL}",
            "@payment 결제일: {DUE}",
            "@period 제공기간: {START} ~ {END}",
            "@handover 배송·개시 예정일: {HANDOVER}",
            "@refund 환불 가능 기간: {REFUND}",
            "@change 갱신 조건: {RENEWAL}",
            "@special 안내 사항",
            "#RISK",
            "신청일 {DATE}",
        ],
        [
            "이용 신청 약속서",
            "@parties 파는 곳: {PARTY_A} / 쓰는 사람: {PARTY_B}",
            "@object 고른 상품 {OBJECT}",
            "@payment 내는 돈 {TOTAL}",
            "@period 쓰는 기간 {START}에서 {END}",
            "@refund 취소할 수 있는 기간 {REFUND}",
            "@penalty 중간에 그만둘 때 떼는 돈 {PENALTY}",
            "@special 서로 약속한 것",
            "#RISK",
            "쓴 날 {DATE}",
        ],
        [
            "상품 공급 및 이용 합의",
            "@object 제공 품목: {OBJECT}",
            "@payment 대가: {TOTAL}",
            "@period 유효기간: {START}부터 {END}까지",
            "@refund 철회 기한: {REFUND}",
            "@penalty 조기 종료 부담금: {PENALTY}",
            "@change 연장 방식: {RENEWAL}",
            "@special 추가 합의사항",
            "#RISK",
            "{DATE} 체결",
            "@parties 공급하는 사업자 {PARTY_A}, 이용하는 소비자 {PARTY_B}",
        ],
    ],
    "goods": [
        [
            "[물품매매계약서|중고물품 매매계약서|개인 간 물품 거래 계약서]",
            "@parties 매도인 {PARTY_A}과 매수인 {PARTY_B}은 다음 물품에 관하여 매매계약을 체결한다.",
            "@object 제1조(물품의 표시) 품명 : {OBJECT}",
            "@payment 제2조(대금) 매매대금은 {TOTAL}으로 한다.",
            "@payment 계약금 {DOWN}, 잔금 {BALANCE}",
            "@handover 제3조(인도) 매도인은 {HANDOVER}에 물품을 인도한다.",
            "@inspection 제4조(검수) 매수인은 인도일로부터 3일 이내에 상태를 확인한다.",
            "@refund 제5조(반품) {REFUND} 반품할 수 있다.",
            "@special 제6조(특약)",
            "#RISK",
            "{DATE}",
        ],
        [
            "[중고거래 계약서|자동차 외 물품 양도계약서|물품 거래 확인서]",
            "@parties 판매자 {PARTY_A} / 구매자 {PARTY_B}",
            "@object 물품명 및 상태: {OBJECT}",
            "@payment 거래금액: {TOTAL}",
            "@handover 인도일: {HANDOVER}",
            "@refund 환불 조건: {REFUND}",
            "@special 기타 약속",
            "#RISK",
            "작성일 {DATE}",
        ],
        [
            "물건 사고팔기 약속서",
            "@parties 파는 사람: {PARTY_A} / 사는 사람: {PARTY_B}",
            "@object 물건 {OBJECT}",
            "@payment 물건값 {TOTAL}",
            "@handover 주는 날 {HANDOVER}",
            "@refund 무를 수 있는 기간 {REFUND}",
            "@special 서로 약속한 것",
            "#RISK",
            "쓴 날 {DATE}",
        ],
        [
            "동산 양도 합의",
            "@object 목적물: {OBJECT}",
            "@payment 양도 대가: {TOTAL}",
            "@handover 점유 이전 기일: {HANDOVER}",
            "@refund 반환 허용 기한: {REFUND}",
            "@special 추가 합의사항",
            "#RISK",
            "{DATE} 체결",
            "@parties 양도하는 사람 {PARTY_A}, 양수하는 사람 {PARTY_B}",
        ],
    ],
    "loan": [
        [
            "[금전소비대차계약서|차용증|금전 차용 계약서]",
            "@parties 채권자(대여인) {PARTY_A}과 채무자(차용인) {PARTY_B}은 다음과 같이 금전소비대차계약을 체결한다.",
            "@payment 제1조(원금) 차용금액 : {PRINCIPAL}",
            "@payment 제2조(이자) 이자율은 {RATE}로 한다.",
            "@payment 이자 지급일 : {DUE}",
            "@period 제3조(변제기) 차용인은 {END}까지 원금을 변제한다.",
            "@penalty 제4조(지연손해금) 변제를 지체한 때에는 {PENALTY}의 비율로 지연손해금을 지급한다.",
            "@special 제5조(특약)",
            "#RISK",
            "{DATE}",
        ],
        [
            "[차용증서|현금 차용증|대여금 약정서]",
            "@parties 빌려준 사람 {PARTY_A}, 빌린 사람 {PARTY_B}",
            "@payment 원금 {PRINCIPAL}을 정히 차용합니다.",
            "@payment 이자는 {RATE}로 하며 {DUE} 지급합니다.",
            "@period 변제기일은 {END}로 합니다.",
            "@special 기타 약정",
            "#RISK",
            "차용일 {DATE}",
        ],
        [
            "돈 빌리는 약속서",
            "@parties 주는 사람: {PARTY_A} / 받는 사람: {PARTY_B}",
            "@payment 빌리는 돈 {PRINCIPAL}",
            "@payment 이자 {RATE}, 내는 날 {DUE}",
            "@period 갚는 날 {END}",
            "@special 서로 약속한 것",
            "#RISK",
            "쓴 날 {DATE}",
        ],
        [
            "자금 대여 합의",
            "@payment 대여 원금: {PRINCIPAL}",
            "@payment 약정 이율: {RATE} / 이자 납부 기일: {DUE}",
            "@period 상환 기한: {END}",
            "@penalty 연체 시 적용 이율: {PENALTY}",
            "@special 추가 합의사항",
            "#RISK",
            "{DATE} 체결",
            "@parties 대여하는 사람 {PARTY_A}, 차용하는 사람 {PARTY_B}",
        ],
    ],
}

SUR, GIV = (
    "김이박최정강조윤장임한오서신권황안송류홍",
    [
        "연습",
        "가상",
        "예시",
        "보기",
        "견본",
        "시험",
        "샘플",
        "하늘",
        "바다",
        "가온",
        "나래",
        "다온",
        "라온",
        "마루",
        "초롱",
        "새봄",
        "한결",
        "슬기",
    ],
)
CORP = [
    "(주)가상상사",
    "주식회사 예시소프트",
    "연습식당",
    "가상카페",
    "견본스튜디오",
    "예시헬스클럽",
    "(주)샘플커머스",
    "연습출판사",
    "가온디자인(가상)",
    "보기물류 주식회사",
]
JOBS = {
    "labor": [
        "매장 판매 및 재고 정리",
        "음료 제조와 고객 응대",
        "주방 보조",
        "사무 보조",
        "물류 상하차",
        "편의점 계산 업무",
        "웹사이트 운영",
        "전화 상담",
    ],
    "service": [
        "홈페이지 디자인 및 퍼블리싱",
        "모바일 앱 화면 개발",
        "홍보 영상 편집",
        "제품 사진 촬영",
        "번역(영한)",
        "로고 및 브랜드 디자인",
        "데이터 정리 자동화 프로그램 제작",
        "삽화 10컷 제작",
    ],
}
ITEMS = {
    "consumer": [
        "헬스 12개월 이용권",
        "온라인 강의 6개월 수강권",
        "프리미엄 구독 상품",
        "정수기 렌탈 서비스",
        "필라테스 30회권",
        "영상 스트리밍 연간권",
        "피부관리 10회권",
    ],
    "goods": [
        "중고 노트북 15인치 (사용감 있음)",
        "디지털 카메라와 렌즈",
        "소파 3인용",
        "자전거 1대",
        "공기청정기 (정상 작동)",
        "휴대전화 단말기 128GB",
    ],
}
PLACES = ["가상시 연습구 예시로 10 1층 매장", "본사 사무실", "연습역점 매장", "사업주가 지정한 가상물류센터", "예시빌딩 3층"]


def dstr(d, r, style):
    return [
        f"{d.year}년 {d.month}월 {d.day}일",
        f"{d.year}년 {d.month:02d}월 {d.day:02d}일",
        f"{d.year}. {d.month}. {d.day}.",
        f"{d.year}-{d.month:02d}-{d.day:02d}",
        f"{d.year}.{d.month:02d}.{d.day:02d}",
    ][style]


def money(n, r, style):
    if style == 3 and n % 10**4:
        style = 0
    return [
        f"{n:,}원",
        f"금 {n:,}원",
        f"금 {han_amount(n)}원정(₩{n:,})",
        f"{n // 10**4:,}만원" if n else "0원",
        f"금 {han_amount(n)}원정 ({n:,}원)",
    ][style]


def values(t, r, split):
    v, tr = {}, {}
    ms, ds = r.randrange(5), r.randrange(5)

    def M(k, n, pre="", post=""):
        v[k] = pre + money(n, r, ms if r.random() < 0.85 else r.randrange(5)) + post
        tr[k] = n

    def D(k, d):
        v[k] = dstr(d, r, ds)
        tr[k] = d.isoformat()

    person = lambda: r.choice(SUR) + r.choice(GIV)
    biz = r.choice(CORP) if t in ("labor", "service", "consumer") and r.random() < 0.8 else person()
    v["PARTY_A"], v["PARTY_B"] = biz, person()
    d0 = dt.date(r.choice([2025, 2026, 2026, 2027]), r.randint(1, 12), r.randint(1, 28))
    D("DATE", d0)
    s = d0 + dt.timedelta(days=r.randint(1, 60))
    D("START", s)
    months = {"lease": r.choice([12, 24, 24, 24, 36]), "labor": r.choice([3, 6, 12, 12]), "loan": r.choice([6, 12, 24])}.get(
        t, r.choice([1, 3, 6, 12])
    )
    e = s + dt.timedelta(days=int(months * 30.4) - 1)
    D("END", e)
    mid = d0 + (s - d0) / 2
    D("MIDDLE_DATE", mid)
    D("BALANCE_DATE", s)
    D("HANDOVER", s if t in ("lease", "sale", "goods") else e)
    v["DUE"] = (
        r.choice([f"매월 {r.randint(1, 28)}일", f"매월 {r.choice([5, 10, 15, 25])}일", "매월 말일"])
        if t != "service"
        else r.choice(
            [f"검수 완료 후 {r.choice([7, 10, 14, 30])}일 이내", f"납품일로부터 {r.choice([7, 15, 30, 60])}일 이내", "매월 말일"]
        )
    )
    gu = r.choice(["연습구", "가상구", "예시구", "보기동", "강남구", "수성구", "북구"])
    si = r.choice(["서울특별시", "대구광역시", "경기도 가상시", "부산광역시", "가상시"])
    v["OBJECT"] = (
        r.choice(ITEMS[t])
        if t in ITEMS
        else f"{si} {gu} {r.choice(['예시로', '가상로', '연습길', '대학로'])} {r.randint(1, 250)}{r.choice(['', f', {r.randint(101, 115)}동 {r.randint(1, 20)}0{r.randint(1, 6)}호', f' {r.randint(1, 5)}층 {r.randint(1, 5)}0{r.randint(1, 9)}호'])}"
    )
    v["M2"] = f"{r.randint(16, 120)}.{r.randint(0, 99):02d}"
    if t in ("lease", "sale", "service", "goods"):
        tot = {
            "lease": r.choice([r.randint(3, 50) * 10**6, r.randint(5, 40) * 10**7]),
            "sale": r.randint(8, 120) * 10**7,
            "service": r.randint(5, 300) * 10**5,
            "goods": r.randint(5, 200) * 10**4,
        }[t]
        down = tot // 10
        middle = tot * r.choice([2, 3, 4]) // 10 if r.random() < 0.8 else tot // 5
        if t in ("service", "goods"):
            down = tot * r.choice([3, 5]) // 10
        M("DEPOSIT" if t == "lease" else "TOTAL", tot)
        M("DOWN", down)
        M("MIDDLE", middle)
        M("BALANCE", tot - down - middle)
    if t == "lease":
        M("RENT", r.randint(20, 150) * 10**4)
        M("MGMT", r.randint(3, 20) * 10**4)
    if t == "consumer":
        M("TOTAL", r.randint(10, 300) * 10**4 - r.choice([0, 0, 1000]))
    if t == "loan":
        M("PRINCIPAL", r.randint(1, 100) * 10**6)
        x = r.choice([3, 5, 8, 10, 12, 15, 18, 20, 24, 30])
        v["RATE"] = r.choice([f"연 {x}%", f"연 {x}.0%", f"연 {x}퍼센트"])
        tr["RATE"] = x
    if t == "labor":
        h0 = r.choice([7, 8, 9, 10, 13, 17])
        n = r.choice([4, 5, 8, 9])
        br = 60 if n >= 8 else 30
        v["HOURS"] = r.choice(
            [f"{h0:02d}시 00분부터 {h0 + n:02d}시 00분까지", f"{h0:02d}:00 ~ {h0 + n:02d}:00", f"{h0}시부터 {h0 + n}시까지"]
        )
        v["BREAK"] = r.choice([f"{br}분", "1시간" if br == 60 else "30분"])
        tr["HOURS"], tr["BREAK"] = n * 60, br
        if r.random() < 0.7:
            w = r.choice([9860, 10030, 10320, 10700, 11000, 12000, 13500, 15000])
            M("WAGE", w, r.choice(["", "시간당 ", "시급 "]))
            tr["WAGE_UNIT"] = "hour"
        else:
            w = r.randint(180, 400) * 10**4
            M("WAGE", w, "월 ")
            tr["WAGE_UNIT"] = "month"
        v["HOLIDAY"] = r.choice(["일요일", "토요일", "매주 일요일", "매주 월요일"])
        v["PLACE"] = r.choice(PLACES)
    if t in JOBS:
        v["JOB"] = r.choice(JOBS[t])
    v["PENALTY"] = {
        "service": r.choice(["0.1%", "0.3%", "1000분의 1", "0.25%"]),
        "consumer": r.choice(["총 계약대금의 10%", "이용요금의 10%", "잔여 요금의 20%"]),
    }.get(t, f"연 {r.choice([5, 12, 15, 20])}%")
    v["REVISION"] = r.choice(["2회", "3회 이내", "총 2회", "1회"])
    v["REFUND"] = r.choice(["계약일로부터 7일 이내", "수령일로부터 7일 이내", "결제 후 14일 이내", "인도 후 3일 이내"])
    v["RENEWAL"] = r.choice(["만료 시 자동 종료", "회원이 신청한 경우에만 연장", "만료 30일 전 안내 후 동의 시 연장"])
    return v, tr


SKIP_FIELD = {"M2", "MIDDLE_DATE", "BALANCE_DATE"}


def generate(t, fam, seed, risk_p=0.75, real=None, plant=None):
    """plant: 강제로 심을 문제 집합 {'sum','date'} 또는 None(무작위)."""
    split = FAMILY_SPLIT[fam]
    r = random.Random(f"{t}-{fam}-{seed}")
    v, tr = values(t, r, split)
    issues = []
    ps = plant if plant is not None else {x for x in ("sum", "date") if r.random() < 0.15}
    tpl = T[t][fam]
    keys = set(re.findall(r"\{(\w+)\}", "\n".join(tpl)))
    big = "DEPOSIT" if t == "lease" else "TOTAL"
    if big in tr and "BALANCE" in keys and "MIDDLE" not in keys:
        n = tr[big] - tr["DOWN"]
        tr["BALANCE"] = n
        v["BALANCE"] = money(n, r, r.randrange(5))
    if "sum" in ps and {big, "DOWN", "BALANCE"} <= keys:
        n = tr["BALANCE"] + r.choice([1, 2, 5]) * 10 ** (len(str(tr[big])) - 2)
        tr["BALANCE"] = n
        v["BALANCE"] = money(n, r, r.randrange(5))
        issues.append("sum_mismatch")
    if "date" in ps and {"START", "END"} <= keys:
        v["START"], v["END"] = v["END"], v["START"]
        tr["START"], tr["END"] = tr["END"], tr["START"]
        issues.append("date_order")
    B = pick(split)
    own = [k for k in B if t in B[k][0]]
    clauses = []
    for k in r.sample(own, min(len(own), r.randint(2, 5))):
        if r.random() < risk_p / 1.6:
            clauses.append((r.choice(B[k][1]), k))
        else:
            clauses.append((r.choice(B[k][2]), "none"))
    if real:
        clauses += [(x, "none") for x in r.sample(real, min(len(real), r.randint(0, 2)))]
    r.shuffle(clauses)
    lines = []

    def fill(s, cat, att):
        s = re.sub(r"\[([^\[\]]*\|[^\[\]]*)\]", lambda m: r.choice(m[1].split("|")), s)
        out, spans, i = "", [], 0
        for m in re.finditer(r"\{(\w+)\}", s):
            out += s[i : m.start()]
            a = len(out)
            out += v[m[1]]
            i = m.end()
            if m[1] not in SKIP_FIELD:
                spans.append([a, len(out), m[1]])
        lines.append({"text": out + s[i:], "spans": spans, "clause": cat, "attention": att})

    drop = {k for k in ("DUE", "END", "HANDOVER", "HOLIDAY", "BREAK", "REFUND", "MGMT") if k in keys and r.random() < 0.06}
    missing = []
    for s in tpl:
        if s == "#RISK":
            for i, (c, k) in enumerate(clauses):
                fill(
                    r.choice(["", f"{i + 1}. ", f"{i + 1}) ", "- "])
                    + c.replace("[", "(").replace("]", ")").replace("{", "(").replace("}", ")"),
                    "special",
                    k,
                )
            continue
        ks = set(re.findall(r"\{(\w+)\}", s))
        if len(ks) == 1 and ks <= drop:
            missing += list(ks)
            continue
        m = re.match(r"@(\w+) (.*)", s, re.S)
        fill(m[2] if m else s, m[1] if m else "other", "none")
    present = {x[2] for l in lines for x in l["spans"]}
    return {
        "doc_id": f"syn-{t}-{fam}-{seed}",
        "type": t,
        "family": f"{t}{fam}",
        "split": split,
        "lines": lines,
        "synthetic": True,
        "truth": {k: x for k, x in tr.items() if k in present or k == "WAGE_UNIT"},
        "values": {k: x for k, x in v.items() if k in present},
        "missing": missing,
        "issues": issues + sorted({l["attention"] for l in lines} - {"none"}),
    }


def real_sentences(split):
    from textgen import family, split_of

    out = []
    for l in open(ROOT / "data/processed/forms.jsonl", encoding="utf8"):
        d = json.loads(l)
        f = family(d)
        if d["train_allowed"] and ("train" if f == "subcontract" else split_of(f)) == split:
            for a in d["articles"]:
                out += [x.strip() for x in a["body"].split("\n") if 20 <= len(x.strip()) <= 110]
    return sorted(set(out))


if __name__ == "__main__":
    n = {0: 170, 1: 170, 2: 25, 3: 40}
    for sp in ("train", "val", "test"):
        real = real_sentences(sp)
        docs = [generate(t, f, i, real=real) for t in T for f in range(4) if FAMILY_SPLIT[f] == sp for i in range(n[f])]
        with open(ROOT / f"data/processed/synth_{sp}.jsonl", "w", encoding="utf8") as fo:
            for d in docs:
                fo.write(json.dumps(d, ensure_ascii=False) + "\n")
        print(
            sp,
            len(docs),
            "lines",
            sum(len(d["lines"]) for d in docs),
            "real pool",
            len(real),
            "issues",
            sum(len(d["issues"]) for d in docs),
        )
    d = docs[45]
    print("\n".join(l["text"] for l in d["lines"]))
    print(d["issues"], d["truth"])
