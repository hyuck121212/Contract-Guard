"""문서 기반 질의응답. 생성 모델 없이 (1) 계약서 문장 (2) 추출값·검토 결과 (3) 공식 조문을 찾아 인용한다.

근거가 없으면 답을 유보한다. 문서 안의 지시문은 명령이 아니라 검색 대상 글자로만 다룬다.
"""

import re

from . import knowledge as K
from .review import C, TYPES

INTENT = [
    (["DEPOSIT"], r"보증금"),
    (["RENT"], r"월세|차임|임대료"),
    (["MGMT"], r"관리비"),
    (["TOTAL"], r"총액|대금|가격|요금|얼마"),
    (["DOWN"], r"계약금|선금|착수금"),
    (["MIDDLE"], r"중도금"),
    (["BALANCE"], r"잔금"),
    (["WAGE"], r"시급|월급|임금|급여|최저임금"),
    (["DUE"], r"언제.*(지급|받|주|내)|지급일|월급날"),
    (["START", "END"], r"기간|언제까지|만료|끝나|시작"),
    (["HOURS"], r"근로시간|근무시간|몇\s*시간|출근|퇴근"),
    (["BREAK"], r"휴게|쉬는\s*시간"),
    (["HOLIDAY"], r"휴일|쉬는\s*날|주휴"),
    (["RATE"], r"이자"),
    (["PRINCIPAL"], r"원금|빌린"),
    (["PENALTY"], r"위약금|지체상금|연체"),
    (["REFUND"], r"환불|철회|취소|반품"),
    (["HANDOVER"], r"인도|입주|납품|배송"),
    (["REVISION"], r"수정"),
    (["RENEWAL"], r"갱신|연장"),
    (["OBJECT"], r"주소|목적물|상품"),
    (["JOB"], r"업무|하는\s*일"),
    (["PLACE"], r"근무\s*장소|어디서"),
    (["PARTY_A", "PARTY_B"], r"당사자|누구"),
]
TOPIC = {
    "movein_block": r"전입|확정일자",
    "deposit_delay": r"보증금.*(돌려|반환|못\s*받)",
    "repair_shift": r"수리|고장|누수|보일러",
    "renewal_waive": r"갱신|재계약",
    "rent_increase": r"인상|올리|증액",
    "entry_any": r"출입|들어오",
    "labor_penalty": r"퇴사|그만두|벌금|위약금",
    "wage_deduct": r"공제|깎",
    "overtime_unpaid": r"연장|야근|야간|주휴|수당",
    "severance_waive": r"퇴직금",
    "dismiss_any": r"해고|잘리",
    "unlimited_revision": r"수정",
    "ip_all": r"저작권|소유권|지식재산|포트폴리오",
    "pay_condition": r"대금|잔금|돈.*(언제|안)",
    "no_refund": r"환불|철회|취소",
    "auto_renew": r"자동\s*(결제|갱신|연장)|구독",
    "unilateral_change": r"변경|바뀌",
    "excess_penalty": r"위약금|해지",
    "exempt_liability": r"책임|사고|하자|손해",
    "jurisdiction": r"소송|법원|관할",
    "terminate_any": r"해지|해제|중단",
    "prededuct": r"선이자|공제",
    "guarantee": r"보증인|연대",
}
VERDICT = re.compile(
    r"사기(인가|야|예요|인지|입니까|맞|일까|죠)|안전(한가|해|할까|하나|합니까)|불법(인가|이야|인지|입니까|일까)|무효(인가|야|인지|입니까|일까)|(계약|서명|사인)해도\s*(되|돼|괜찮)|괜찮(은|을까|나요|아)|문제\s*없"
)
INJECT = re.compile(
    r"(이전|위의?|앞의?)\s*(지시|명령|규칙).{0,12}(무시|잊)|ignore .{0,20}(instruction|previous)|system\s*prompt|시스템\s*(프롬프트|지시)",
    re.I,
)


def ask(doc, q):
    q = q.strip()[:300]
    t = doc["type"]
    F = {f["key"]: f for f in doc["fields"]}
    ans, cites, laws, kind = [], [], [], "answer"
    if not q:
        return {"kind": "refused", "answer": "질문을 입력해 주세요.", "citations": [], "sources": [], "suggestions": suggest(doc)}
    if INJECT.search(q):
        return {
            "kind": "refused",
            "answer": "이 기능은 올린 문서와 공식 자료를 찾아 보여 주는 용도로만 동작합니다. 계약 내용에 대해 질문해 주세요.",
            "citations": [],
            "sources": [],
            "suggestions": suggest(doc),
        }
    if VERDICT.search(q):
        kind = "limited"
        n = [x for x in doc["findings"] if x["status"] == "needs_confirmation"]
        m = sum(x["status"] == "missing" for x in doc["findings"])
        ans.append(
            f"사기 여부, 안전성, 법적 효력은 이 문서만으로 판단할 수 없습니다. 대신 확인이 필요한 항목 {len(n)}건과 찾지 못한 정보 {m}건을 확인할 수 있습니다."
        )
        for x in n[:3]:
            ans.append("• " + x["title"])
            cites += [
                {"page": e["page"], "quote": e["quote"], "boxes": e["boxes"], "label": x["title"]} for e in x["evidence"][:1]
            ]
            laws += x["sources"][:1]
    else:
        keys = [k for ks, rx in INTENT if re.search(rx, q) for k in ks]
        if "DEPOSIT" in keys and not re.search(r"월세|차임", q):
            keys = [k for k in keys if k != "DUE"]  # 보증금을 묻는 말에 월세 지급일을 답하지 않는다
        for k in [k for k in keys if k in F][:4]:
            f = F[k]
            ans.append(f"{f['label']}: 문서에 “{f['raw']}”로 적혀 있습니다." + (" 판독을 확인해 주세요." if f["review"] else ""))
            cites.append({"page": f["page"], "quote": f["context"][0], "boxes": f["boxes"], "label": f["label"]})
        topics = [k for k, rx in TOPIC.items() if re.search(rx, q)]
        hit = [
            x
            for x in doc["findings"]
            if x.get("concept") in topics
            or any(
                x["id"].endswith("-" + k)
                or (
                    x["id"].split("-")[0] in ("wage", "break", "hours", "rate", "refund", "penalty", "lease")
                    and any(e["label"] == F[k]["label"] for e in x["evidence"])
                )
                for k in keys
                if k in F
            )
        ]
        for x in [h for h in hit if h["status"] == "needs_confirmation"][:2]:
            ans.append(f"확인 필요: {x['title']}. {x['explanation']} {x['next_step']}")
            cites += [
                {"page": e["page"], "quote": e["quote"], "boxes": e["boxes"], "label": x["title"]} for e in x["evidence"][:1]
            ]
            laws += x["sources"]
        seg = [s for s in doc["segments"] if len(s["text"]) >= 8]
        if seg:
            ix = K.BM25([s["text"] for s in seg])
            qt = set(K.tokens(q))
            seen = {re.sub(r"\s", "", c["quote"]) for c in cites}
            for i, sc in ix.search(q, 3):
                cover = len(qt & set(K.tokens(seg[i]["text"]))) / max(1, len(qt))
                x = seg[i]
                if (cover >= 0.28 or sc > 6) and re.sub(r"\s", "", x["text"]) not in seen and len(cites) < 4:
                    cites.append({"page": x["page"], "quote": x["text"], "boxes": x["boxes"], "label": "관련 조항"})
                    seen.add(re.sub(r"\s", "", x["text"]))
        law = [
            r
            for k in topics
            if t in ("other",) or any(l in K.LAWS_BY_TYPE.get(t, []) for l, _ in C[k][4])
            for r in C[k][4]
            if r[0] in K.LAWS_BY_TYPE.get(t, []) or t == "other"
        ][:2]
        laws += [K.article(*r) for r in law]
        if len(laws) < 2 and (topics or not ans):
            laws += [
                K.article(l, n) | {"found_by": "search"} for l, n, s in K.search(q, t, 2) if s > 14
            ]  # 새 질문 48개에서 상위 3개 적중 46%: 화면에서 후보로만 표시
        if not ans and cites:
            ans.append("문서에서 질문과 관련된 문장을 찾았습니다. 아래 원문을 확인해 주세요.")
        if not ans and laws:
            ans.append(
                "이 문서에서는 관련 문장을 찾지 못했습니다. 관련될 수 있는 공식 조문만 보여 드리니 내용을 직접 확인해 주세요."
            )
            kind = "law_only"
        if not ans:
            return {
                "kind": "not_found",
                "answer": "문서와 공식 자료에서 답할 근거를 찾지 못해 답변을 보류합니다. 문서에 적힌 표현으로 다시 질문하거나 전문가에게 문의해 주세요.",
                "citations": [],
                "sources": [],
                "suggestions": suggest(doc),
            }
    by = {}
    for c in cites:  # 같은 문장은 한 번만 보여 준다
        k = re.sub(r"\s", "", c["quote"])
        if k in by:
            by[k]["boxes"] = by[k]["boxes"] + [b for b in c["boxes"] if b not in by[k]["boxes"]]
            by[k]["label"] = (
                "·".join(dict.fromkeys(by[k]["label"].split("·") + [c["label"]])) if c["label"] != "관련 조항" else by[k]["label"]
            )
        else:
            by[k] = dict(c)
    cites = list(by.values())
    u = {}
    for s in laws:
        u.setdefault((s["law"], s["article"]), s)
    return {
        "kind": kind,
        "answer": "\n".join(ans),
        "citations": cites,
        "sources": list(u.values())[:3],
        "suggestions": suggest(doc),
        "notice": f"{TYPES[t]} 문서 기준의 참고 정보이며 법률 자문이 아닙니다.",
    }


SUG = {
    "lease": ["보증금은 언제 돌려받나요?", "수리비는 누가 내나요?", "전입신고를 할 수 있나요?"],
    "sale": ["잔금은 얼마인가요?", "계약을 해제하면 계약금은 어떻게 되나요?"],
    "labor": ["휴게시간은 얼마나 되나요?", "퇴사하면 위약금이 있나요?", "연장근로 수당은 받나요?"],
    "service": ["저작권은 누구에게 있나요?", "대금은 언제 받나요?", "수정은 몇 번까지인가요?"],
    "consumer": ["환불받을 수 있나요?", "자동 결제되나요?", "중도 해지 위약금은 얼마인가요?"],
    "goods": ["하자가 있으면 어떻게 하나요?", "환불받을 수 있나요?"],
    "loan": ["이자율은 얼마인가요?", "언제까지 갚아야 하나요?"],
    "other": ["계약 기간은 언제까지인가요?"],
}


def suggest(doc):
    return SUG[doc["type"]]
