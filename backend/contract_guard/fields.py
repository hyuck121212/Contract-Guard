"""필드 정의와 규칙 기반(키워드+정규식) 추출기. 학습 모델의 비교 기준이자 보조 추출기다."""

import re

FIELDS = {
    "PARTY_A": "당사자(갑)",
    "PARTY_B": "당사자(을)",
    "OBJECT": "목적물·상품",
    "DEPOSIT": "보증금",
    "RENT": "차임(월세)",
    "MGMT": "관리비",
    "TOTAL": "총 대금",
    "DOWN": "계약금·선금",
    "MIDDLE": "중도금",
    "BALANCE": "잔금",
    "PRINCIPAL": "원금",
    "RATE": "이자율",
    "PENALTY": "위약금·지체상금",
    "WAGE": "임금",
    "START": "시작일",
    "END": "종료일·변제기",
    "DATE": "계약일",
    "DUE": "지급일",
    "HANDOVER": "인도·납품일",
    "HOURS": "근로시간",
    "BREAK": "휴게시간",
    "HOLIDAY": "휴일",
    "JOB": "업무 내용",
    "PLACE": "근무장소",
    "REFUND": "철회·환불 기간",
    "REVISION": "수정 횟수",
    "RENEWAL": "갱신 조건",
}

NAMES = {
    "lease": {"PARTY_A": "임대인", "PARTY_B": "임차인", "OBJECT": "소재지"},
    "sale": {"PARTY_A": "매도인", "PARTY_B": "매수인", "OBJECT": "소재지"},
    "labor": {"PARTY_A": "사업주", "PARTY_B": "근로자"},
    "service": {"PARTY_A": "맡기는 사람(갑)", "PARTY_B": "맡은 사람(을)"},
    "consumer": {"PARTY_A": "사업자", "PARTY_B": "소비자", "OBJECT": "상품·서비스"},
    "goods": {"PARTY_A": "판매자", "PARTY_B": "구매자", "OBJECT": "물품"},
    "loan": {"PARTY_A": "빌려준 사람", "PARTY_B": "빌린 사람", "END": "갚는 날"},
}


def label(key, dtype="other"):
    """계약 유형에 맞는 항목 이름."""
    return NAMES.get(dtype, {}).get(key, FIELDS[key])


MONEY = r"(?:금\s*)?(?:[일이삼사오육칠팔구십백천만억]+\s*원정?\s*\(?\s*[₩￦\\]?\s*[\d,]+\s*원?\s*\)?|[₩￦]?\s*\d[\d,]*(?:\s*억)?(?:\s*\d[\d,]*)?\s*(?:천?만)?\s*원)"
DAY = r"\d{4}\s*[년.\-]\s*\d{1,2}\s*[월.\-]\s*\d{1,2}\s*[일.]?"
SEP = r"[\s\)\]]*(?:(?:은|는|이|가|를|을)(?=[\s:：\d금]))?[\s:：·]*(?:총\s*)?"  # 조사는 뒤에 공백·숫자가 올 때만 넘긴다
NAME = r"\s*[:：]?\s*(?!에게|으로|명의|까지|이하|각자|상호)"
LINE = r"[^\n]{2,60}"
RULES = {
    "DEPOSIT": [(r"(?:임대차?|임차|전세)?보증금(?:\s*총액)?" + SEP, MONEY)],
    "RENT": [(r"(?:차\s*임|월\s*세|월\s*차임|임대료)(?:\(월세\))?" + SEP, MONEY)],
    "MGMT": [(r"관리비(?:는|\s*월)?" + SEP, MONEY)],
    "TOTAL": [
        (
            r"(?:매매\s*대금|매매\s*금액|매매\s*가격|용역\s*대금|계약\s*금액|도급\s*금액|이용\s*요금|이용\s*금액|결제\s*금액|거래\s*금액|보수|대금)"
            + SEP,
            MONEY,
        )
    ],
    "DOWN": [(r"(?:계\s*약\s*금|선\s*금|착수금)(?!액)" + SEP, MONEY)],
    "MIDDLE": [(r"중\s*도\s*금" + SEP, MONEY)],
    "BALANCE": [(r"(?:잔\s*금|완료금)" + SEP, MONEY)],
    "PRINCIPAL": [(r"(?:원\s*금|차용\s*금액?|대여금)" + SEP, MONEY)],
    "WAGE": [(r"(?:시간급|시\s*급|월\s*급|임금|급여|월\(일,\s*시간\)급)" + SEP, r"(?:시간당\s*|시급\s*|월\s*)?" + MONEY)],
    "RATE": [(r"(?:이자율|이율|이자)" + SEP, r"연?\s*\d+(?:\.\d+)?\s*(?:%|퍼센트)")],
    "PENALTY": [
        (
            r"(?:지체상금|위약금|지연\s*배상|지연손해금|1일당)[^\n]{0,14}?",
            r"(?:연\s*|총\s*계약대금의\s*|이용요금의\s*|잔여\s*요금의\s*)?(?:\d+(?:\.\d+)?\s*%|\d+분의\s*\d+)",
        )
    ],
    "START": [(r"(?:기간|개시일)[^\n]{0,14}?", DAY)],
    "END": [(DAY + r"\s*(?:부터|~|-|에서)\s*", DAY), (r"(?:변제기일?은?|변제기\)\s*차용인은)\s*", DAY)],
    "DATE": [(r"(?:작성일|계약일자?|계약체결일|신청일|차용일)" + SEP, DAY), (r"^\s*", DAY + r"\s*$")],
    "HANDOVER": [
        (r"(?:인도일|납품\s*기한|납품일|배송·개시 예정일)" + SEP, DAY),
        (r"", DAY + r"(?=\s*(?:까지|에)\s*(?:임차인에게 인도|위 부동산을|목적물을|결과물을|물품을|부동산을))"),
    ],
    "DUE": [
        (r"(?:지급일|지급\s*시기|결제일|이자 지급일)" + SEP, r"(?:매월\s*(?:\d{1,2}일|말일)|[^\n]{2,24}이내)"),
        (r"", r"매월\s*(?:\d{1,2}일|말일)"),
    ],
    "HOURS": [(r"", r"\d{1,2}\s*(?:시|:)\s*(?:\d{2}분?)?\s*(?:부터|~|-)\s*\d{1,2}\s*(?:시|:)\s*(?:\d{2}분?)?(?:\s*까지)?")],
    "BREAK": [(r"휴게\s*시간" + SEP, r"(?:\d+\s*시간)?\s*(?:\d+\s*분)?")],
    "HOLIDAY": [(r"(?:주휴일|휴일)" + SEP, r"(?:매주\s*)?[월화수목금토일]요일")],
    "PLACE": [(r"(?:근무\s*장소|근무지|근무장소 및 업무\)\s*장소)" + SEP, LINE)],
    "JOB": [(r"(?:업무의?\s*내용|담당\s*업무)" + SEP, LINE)],
    "OBJECT": [(r"(?:소재지|주소|품명|물품명 및 상태|상품명|이용 상품|매매 목적물)" + SEP, LINE)],
    "REFUND": [(r"(?:환불 가능 기간|환불 조건|회원은|반품\))" + SEP, r"[^\n]{0,12}\d+일\s*이내")],
    "REVISION": [(r"(?:수정 횟수|무상 수정)" + SEP, r"(?:총\s*)?\d+회(?:\s*이내)?")],
    "RENEWAL": [(r"(?:갱신 조건|\(갱신\))" + SEP, LINE)],
    "PARTY_A": [
        (r"", r"(?:\(주\)|주식회사\s*)?[가-힣]{2,12}(?=\s*\(이하\s*[\"'“‘]?(?:사업주|사용자|갑|위탁자|발주자))"),
        (
            r"(?:임대인|매도인|사업주|사용자|위탁자|사업자|판매자|채권자\(대여인\)|빌려준 사람|\"갑\"\)|\(갑\))" + NAME,
            r"(?:\(주\)|주식회사\s*)?[가-힣]{2,10}(?:\(가상\)|\s*주식회사)?",
        ),
    ],
    "PARTY_B": [
        (r"", r"[가-힣]{2,5}(?=\s*\(이하\s*[\"'“‘]?(?:근로자|을|수탁자|수급인))"),
        (r"(?:임차인|매수인|근로자|수탁자|회원|구매자|채무자\(차용인\)|빌린 사람|\"을\"\)|\(을\))" + NAME, r"[가-힣]{2,4}"),
    ],
}


def loose(p):
    """항목 이름 안에 띄어쓰기가 끼어도('작성 일', '관리 비') 찾도록 한글 사이에 선택적 공백을 넣는다."""
    return re.sub(r"(?<=[가-힣])(?=[가-힣])", r"\\s?", p)


COMPILED = {k: [re.compile(f"(?P<p>{loose(p)})(?P<v>{v})") for p, v in rs] for k, rs in RULES.items()}


def rule_extract(lines):
    """[(줄 번호, 시작, 끝, 필드)] — 필드마다 문서에서 처음 나온 값 하나."""
    out = []
    for k, rs in COMPILED.items():
        hit = None
        for rx in rs:
            for i, l in enumerate(lines):
                m = rx.search(l)
                if m and m["v"].strip():
                    a, b = m.span("v")
                    raw = l[a:b]
                    a += len(raw) - len(raw.lstrip())
                    b -= len(raw) - len(raw.rstrip())
                    hit = (i, a, b, k)
                    break
            if hit:
                break
        if hit:
            out.append(hit)
    return out


# 유형마다 뜻이 있는 항목. 전월세 계약서의 관리비를 '총 대금'으로 읽는 것 같은 엉뚱한 항목을 막는다
COMMON = {"PARTY_A", "PARTY_B", "DATE"}
ALLOWED = {
    "lease": {"OBJECT", "DEPOSIT", "RENT", "MGMT", "DOWN", "MIDDLE", "BALANCE", "START", "END", "HANDOVER", "DUE"},
    "sale": {"OBJECT", "TOTAL", "DOWN", "MIDDLE", "BALANCE", "HANDOVER"},
    "labor": {"START", "END", "PLACE", "JOB", "HOURS", "BREAK", "HOLIDAY", "WAGE", "DUE"},
    "service": {"JOB", "TOTAL", "DOWN", "MIDDLE", "BALANCE", "START", "END", "HANDOVER", "DUE", "REVISION", "PENALTY"},
    "consumer": {"OBJECT", "TOTAL", "START", "END", "HANDOVER", "DUE", "REFUND", "RENEWAL", "PENALTY"},
    "goods": {"OBJECT", "TOTAL", "DOWN", "BALANCE", "HANDOVER", "REFUND"},
    "loan": {"PRINCIPAL", "RATE", "START", "END", "DUE", "PENALTY"},
}


def allowed(key, dtype):
    return dtype not in ALLOWED or key in COMMON or key in ALLOWED[dtype]
