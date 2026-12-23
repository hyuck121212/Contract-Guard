"""학습 전용 배치 증강: 항목 이름의 동의어, 번호, 구분 기호, 문장 틀을 무작위로 조합한다.

검증·시험 양식(계열 2, 3)에 나오는 항목 이름은 held_out()으로 찾아 자동으로 뺀다.
"""

import random
import re

from synth import T, values

LAB = {
    "PARTY_A": {
        "lease": "임대인|임대인(갑)|갑(임대인)|건물주|임대인 성명|빌려주는 분",
        "sale": "매도인|매도인(갑)|파는 분|매도인 성명|양도인",
        "labor": "사업주|사용자|사용자(갑)|고용주|업체명|사업체명|회사명|대표자",
        "service": "위탁자|발주자|의뢰인|발주처|갑|갑(위탁자)|도급인|클라이언트",
        "consumer": "사업자|판매자|업체명|서비스 제공자|판매업체|상호",
        "goods": "매도인|판매자|판매인|파는 분|양도인",
        "loan": "채권자|대여인|빌려준 사람|대주|채권자 성명",
    },
    "PARTY_B": {
        "lease": "임차인|임차인(을)|을(임차인)|입주자|임차인 성명|빌리는 분",
        "sale": "매수인|매수인(을)|사는 분|매수인 성명|양수인",
        "labor": "근로자|직원|근로자(을)|근로자 성명|피고용인",
        "service": "수탁자|수급인|프리랜서|을|을(수탁자)|작업자|개발자",
        "consumer": "회원|구매자|이용자|신청인|고객|가입자",
        "goods": "매수인|구매자|구매인|사는 분|양수인",
        "loan": "채무자|차용인|빌린 사람|차주|채무자 성명",
    },
    "OBJECT": {
        "lease": "소재지|주소|임대 목적물|임차 주택|물건지|주택 소재지|부동산 소재지",
        "sale": "소재지|매매 목적물|물건 소재지|부동산 주소|매매 대상",
        "consumer": "상품명|이용 상품|서비스명|신청 상품|가입 상품|품명|과정명",
        "goods": "품명|물품명|거래 물품|모델명|물품명 및 상태|상품",
    },
    "DEPOSIT": "보증금|임대보증금|전세금|전세보증금|임차보증금|보증금액|보증금 총액",
    "RENT": "차임|월세|월 임대료|월 차임|임대료|월차임|매월 차임",
    "MGMT": "관리비|월 관리비|공용관리비|관리비(월)|정액 관리비",
    "TOTAL": {
        "sale": "매매대금|매매금액|총 매매대금|매매가격|매매 대금 총액",
        "service": "용역대금|계약금액|총 계약금액|용역비|보수|도급금액 합계|제작비|총 보수",
        "consumer": "이용요금|결제금액|총 이용금액|판매가격|구독료|수강료|총액|월 이용료",
        "goods": "매매대금|거래금액|판매가격|판매금액|대금",
    },
    "DOWN": "계약금|선금|착수금|선급금|계약 보증금|1차 대금",
    "MIDDLE": "중도금|1차 중도금|2차 대금",
    "BALANCE": "잔금|잔액|잔여 대금|완료금|최종 잔금",
    "PRINCIPAL": "원금|차용금|차용금액|대여금|대여금액|빌린 금액",
    "RATE": "이자율|이율|연 이자율|약정이자|이자|연이율",
    "PENALTY": "위약금|지체상금|지연손해금|연체이자|위약금 비율|지체상금률|해지 위약금",
    "WAGE": "시급|시간급|임금|월급|급여|기본급|월 급여|통상시급|임금(시급)",
    "START": "시작일|개시일|계약 시작일|근무 시작일|착수일|이용 개시일",
    "END": {"loan": "변제기|변제기일|변제일|만기일|상환일", "": "종료일|만료일|계약 만료일|계약 종료일|완료일"},
    "DATE": "작성일|계약일|계약 체결일|계약일자|체결일|작성일자|신청일",
    "DUE": {
        "lease": "차임 지급일|월세 납부일|지급일|납부일|매월 지급일",
        "labor": "임금 지급일|급여일|월급날|지급일|급여 지급일",
        "loan": "이자 지급일|이자 납입일|지급일",
        "": "지급일|지급 시기|결제일|대금 지급일|지급 기한",
    },
    "HANDOVER": {
        "service": "납품일|납품 기한|납기|납품 예정일|최종 납품일",
        "consumer": "배송 예정일|배송일|제공 개시일",
        "": "인도일|입주일|인도 예정일|명도일|인수일",
    },
    "HOURS": "근로시간|근무시간|소정근로시간|출퇴근 시간|업무시간",
    "BREAK": "휴게시간|휴게|점심시간 및 휴게|휴식시간",
    "HOLIDAY": "주휴일|휴일|휴무일|정기휴일|주휴",
    "JOB": {
        "labor": "업무|담당 업무|업무 내용|직종|업무의 내용|맡은 일",
        "": "업무 내용|용역 내용|업무 범위|작업 내용|과업 내용|용역명|프로젝트명",
    },
    "PLACE": "근무장소|근무지|근무 장소|일하는 장소|사업장|근로 장소",
    "REFUND": "청약철회 기간|환불 기간|환불 가능 기간|반품 기간|취소 가능 기간|환불 조건",
    "REVISION": "수정 횟수|무상 수정|수정 가능 횟수|무료 수정|수정",
    "RENEWAL": "갱신|갱신 조건|재계약|갱신 여부|계약 갱신",
}
CL = {
    "DEPOSIT": "deposit",
    "START": "period",
    "END": "period",
    "DATE": "other",
    "HANDOVER": "handover",
    "HOURS": "worktime",
    "BREAK": "worktime",
    "HOLIDAY": "holiday",
    "JOB": "scope",
    "PLACE": "scope",
    "OBJECT": "object",
    "PARTY_A": "parties",
    "PARTY_B": "parties",
    "REFUND": "refund",
    "REVISION": "scope",
    "RENEWAL": "change",
    "PENALTY": "penalty",
    "WAGE": "wage",
}
NEED = {
    "lease": "PARTY_A PARTY_B OBJECT DEPOSIT DOWN MIDDLE BALANCE RENT MGMT START END HANDOVER DUE DATE",
    "sale": "PARTY_A PARTY_B OBJECT TOTAL DOWN MIDDLE BALANCE HANDOVER DATE",
    "labor": "PARTY_A PARTY_B START END PLACE JOB HOURS BREAK WAGE DUE HOLIDAY DATE",
    "service": "PARTY_A PARTY_B JOB TOTAL DOWN BALANCE START END HANDOVER DUE REVISION PENALTY DATE",
    "consumer": "PARTY_A PARTY_B OBJECT TOTAL DUE START END HANDOVER REFUND PENALTY RENEWAL DATE",
    "goods": "PARTY_A PARTY_B OBJECT TOTAL HANDOVER REFUND DATE",
    "loan": "PARTY_A PARTY_B PRINCIPAL RATE DUE END PENALTY DATE",
}
TITLE = {
    "lease": "주택 전세계약서|월세 계약서|주택임대차 계약서|원룸 임대차계약서|전세 계약서",
    "sale": "부동산 매매계약서|아파트 매매계약서|토지 매매계약서|부동산매매 계약서",
    "labor": "근로계약서|단시간 근로계약서|아르바이트 계약서|연봉 근로계약서",
    "service": "용역 계약서|디자인 용역계약서|개발 용역 계약서|업무 위탁 계약서|외주 계약서",
    "consumer": "이용 계약서|회원 이용계약서|구독 신청서|렌탈 계약서|수강 신청서",
    "goods": "물품 매매계약서|중고 거래 계약서|물품 양도 계약서|중고물품 거래서",
    "loan": "금전소비대차 계약서|차용증|금전차용증서|현금보관 및 차용증",
}
NOISE = [
    "중개보수 {a}은 별도로 지급한다.",
    "등기사항증명서 열람일 {d}",
    "전용면적 {m}㎡",
    "사업자등록번호 000-00-0000{n}",
    "연락처 010-0000-{n4}",
    "생년월일 {d}",
    "출력일시 {d}",
    "중도금 지급 예정일 {d}",
    "잔금 지급 예정일 {d}",
    "보험 가입 금액 {a}",
    "시설물 목록 {n}개",
    "첨부 서류 {n}부",
    "계약서는 {n}부를 작성하여 각각 1부씩 보관한다.",
    "입금 계좌 가상은행 000-0000-{n4}",
    "재산세 과세기준일 {d}",
    "카드 할부 {n}개월",
    "대출 잔액 {a}",
    "주차 {n}대 가능",
    "면적 {m}㎡ 구조 철근콘크리트",
    "배송비 {a} 별도",
    "교통비 {a} 이내 실비 지급",
    "식대 {a} 포함 여부는 별도 협의한다.",
]


def norm(s):
    return re.sub(r"[\s:：()\-·./,]|^\d+|^[가-하]\.", "", s)


def held_out():
    out = set()
    for ts in T.values():
        for l in "\n".join(ts[2] + ts[3]).split("\n"):
            for m in re.finditer(r"([^{}]*)\{\w+\}", re.sub(r"^@\w+ ", "", l)):
                w = norm(re.split(r"[/,]", m[1])[-1])
                if w:
                    out.add(w)
    return out


BAN = held_out()


def label(k, t, r):
    v = LAB[k]
    v = v if isinstance(v, str) else v.get(t) or v.get("")
    xs = [x for x in v.split("|") if norm(x) not in BAN]
    return r.choice(xs or [v.split("|")[0]])


def doc(t, seed):
    """→ [(글자, [[시작, 끝, 필드]], 조항, 확인 개념)]"""
    r = random.Random(f"layout-{t}-{seed}")
    v, _ = values(t, r, "train")
    out = [(r.choice(TITLE[t].split("|")), [], "other", "none")]
    ks = [k for k in NEED[t].split() if k in v and r.random() < 0.88]
    if r.random() < 0.5:
        r.shuffle(ks)
    style, sep, i, n = r.randrange(5), r.choice([" : ", ": ", " ", "  ", " | ", " - "]), 0, 0

    def add(parts, c):
        s, sp = "", []
        [(s := s + p) if isinstance(p, str) else (sp.append([len(s), len(s) + len(p[1]), p[0]]), s := s + p[1]) for p in parts]
        out.append((s, sp, c, "none"))

    while i < len(ks):
        k = ks[i]
        n += 1
        c = CL.get(k, "wage" if t == "labor" else "payment")
        L = label(k, t, r)
        V = (k, v[k])
        pre = {0: "", 1: f"{n}. ", 2: "- ", 3: r.choice("가나다라마바사아") + ". ", 4: ""}[style]
        if k == "START" and "END" in ks and r.random() < 0.75:
            e = ks.index("END")
            ks.pop(e)
            i -= e < i
            add(
                [
                    pre,
                    r.choice(["계약기간", "기간", "임대차 기간", "근로계약기간", "수행기간", "이용 기간", "용역기간"]),
                    sep,
                    V,
                    r.choice(["부터 ", " ~ ", "~", " - ", " 부터 "]),
                    ("END", v["END"]),
                    r.choice(["까지", "", "까지로 한다."]),
                ],
                "period",
            )
        elif k == "PARTY_A" and "PARTY_B" in ks[i + 1 :] and r.random() < 0.6:
            ks.remove("PARTY_B")
            b = label("PARTY_B", t, r)
            f = r.randrange(3)
            add(
                [
                    L,
                    " ",
                    V,
                    "과 ",
                    b,
                    " ",
                    ("PARTY_B", v["PARTY_B"]),
                    r.choice(["은 다음과 같이 계약한다.", "은 아래 내용에 합의한다."]),
                ]
                if f == 0
                else [L, sep, V, r.choice([" / ", "  ", ", "]), b, sep, ("PARTY_B", v["PARTY_B"])]
                if f == 1
                else [V, f'(이하 "{L}")와 ', ("PARTY_B", v["PARTY_B"]), f'(이하 "{b}")는 다음과 같이 계약한다.'],
                "parties",
            )
        elif style == 4 and r.random() < 0.6:
            add([f"제{n}조({L}) ", L, r.choice(["은 ", "는 ", "을 "]), V, r.choice(["으로 한다.", "로 정한다.", "로 한다."])], c)
        elif k in ("DOWN", "MIDDLE", "BALANCE") and r.random() < 0.5:
            add(
                [
                    pre,
                    L,
                    sep,
                    V,
                    r.choice(["", " "]),
                    r.choice(
                        [
                            f"은 {v['BALANCE_DATE']}에 지급한다",
                            f"({v['MIDDLE_DATE']} 지급)",
                            "은 계약 시 지급",
                            f"을 {v['BALANCE_DATE']}까지 지불한다.",
                        ]
                    ),
                ],
                c,
            )
        elif i + 1 < len(ks) and r.random() < 0.12 and ks[i + 1] not in ("PARTY_B", "START"):
            m = ks[i + 1]
            i += 1
            add([pre, L, sep, V, r.choice([" / ", ", ", "   "]), label(m, t, r), sep, (m, v[m])], c)
        else:
            add(
                [pre, L, sep, V, r.choice(["", "", "", "으로 한다.", " 이내" if k == "REVISION" and "이내" not in v[k] else ""])],
                c,
            )
        if r.random() < 0.16:
            add(
                [
                    pre,
                    r.choice(NOISE).format(
                        a=f"{r.randint(1, 400) * 5000:,}원",
                        d=v["MIDDLE_DATE"],
                        m=v["M2"],
                        n=r.randint(1, 9),
                        n4=f"{r.randint(0, 9999):04d}",
                    ),
                ],
                "other",
            )
        i += 1
    return out


if __name__ == "__main__":
    print(len(BAN), "개 항목 이름 제외:", sorted(BAN)[:40])
    drop = {x for v in LAB.values() for s in ([v] if isinstance(v, str) else v.values()) for x in s.split("|") if norm(x) in BAN}
    print("빠진 동의어", drop)
    for t in T:
        for l in doc(t, 1):
            print(t, l)
