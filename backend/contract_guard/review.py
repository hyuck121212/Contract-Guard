"""문서 유형별 검토 엔진.

사기 여부·적법성·유무효를 판정하지 않는다. 상태는 다음 다섯 가지뿐이다.
  needs_confirmation 확인 필요 / missing 정보 부족·판독 실패 / external_required 외부 확인 필요 / consistent 문서 내 일치 확인 / not_applicable 해당 없음
법령 근거는 knowledge.article()로만 붙이므로 DB에 없는 조문은 인용할 수 없다.
"""

import datetime as dt
import re

from . import knowledge as K
from .fields import label

JT, MB, LB, YK, EC, IL, SB = (
    "주택임대차보호법",
    "민법",
    "근로기준법",
    "약관의 규제에 관한 법률",
    "전자상거래 등에서의 소비자보호에 관한 법률",
    "이자제한법",
    "하도급거래 공정화에 관한 법률",
)
RATE_RULE = "이자제한법 제2조제1항의 최고이자율에 관한 규정"

TYPES = {
    "lease": "주택 임대차(전세·월세)",
    "sale": "부동산 매매",
    "labor": "근로·아르바이트",
    "service": "용역·외주·프리랜서",
    "consumer": "소비자 거래·구독",
    "goods": "개인 간 물품 매매",
    "loan": "금전 차용",
    "other": "기타·미정",
}
REQUIRED = {
    "lease": ["PARTY_A", "PARTY_B", "OBJECT", "DEPOSIT", "BALANCE", "START", "END", "HANDOVER", "DATE"],
    "sale": ["PARTY_A", "PARTY_B", "OBJECT", "TOTAL", "DOWN", "BALANCE", "HANDOVER", "DATE"],
    "labor": ["PARTY_A", "PARTY_B", "START", "PLACE", "JOB", "HOURS", "BREAK", "WAGE", "DUE", "HOLIDAY", "DATE"],
    "service": ["PARTY_A", "PARTY_B", "JOB", "TOTAL", "DUE", "START", "END", "HANDOVER", "REVISION", "DATE"],
    "consumer": ["PARTY_A", "OBJECT", "TOTAL", "START", "END", "REFUND", "DATE"],
    "goods": ["PARTY_A", "PARTY_B", "OBJECT", "TOTAL", "HANDOVER", "REFUND", "DATE"],
    "loan": ["PARTY_A", "PARTY_B", "PRINCIPAL", "RATE", "END", "DATE"],
    "other": ["PARTY_A", "PARTY_B", "DATE"],
}
MISSING_SRC = {("labor", k): [(LB, "17")] for k in ("WAGE", "HOURS", "HOLIDAY", "PLACE", "JOB")} | {
    ("labor", "BREAK"): [(LB, "54")],
    ("labor", "DUE"): [(LB, "43")],
    ("lease", "END"): [(JT, "4")],
    ("service", "DUE"): [(MB, "665")],
    ("consumer", "REFUND"): [(EC, "17")],
    ("loan", "END"): [(MB, "603")],
}

# 개념: (제목, 왜 확인하는가, 다음 행동, 물어볼 질문, 근거, 적용 조건)
C = {
    "movein_block": (
        "전입신고·확정일자를 제한하는 문구",
        "전입신고와 확정일자는 임차인이 대항력과 우선변제권을 갖추는 절차와 연결됩니다.",
        "전입신고와 확정일자가 가능한지 계약 전에 서면으로 확인하세요.",
        "전입신고와 확정일자를 받을 수 없는 이유가 무엇이고, 이 문구를 삭제할 수 있나요?",
        [(JT, "3"), (JT, "3의2"), (JT, "10")],
        "주거용 건물의 임대차에 적용됩니다. 실제 용도에 따라 달라질 수 있습니다.",
    ),
    "deposit_delay": (
        "보증금 반환이 다른 조건에 묶여 있는 문구",
        "보증금 반환 시점이 후속 임차인이나 임대인의 사정에 달려 있으면 돌려받는 날이 불확실해집니다.",
        "반환일을 날짜로 정하고, 지연될 때의 처리 방법을 적어 달라고 요청하세요.",
        "계약 종료일에 바로 보증금을 반환하는 것으로 고칠 수 있나요?",
        [(JT, "4"), (JT, "3의3"), (MB, "536")],
        "임대차가 끝난 경우의 반환 문제입니다.",
    ),
    "repair_shift": (
        "수리 책임을 임차인에게 넓게 지우는 문구",
        "주요 설비의 노후·고장까지 임차인이 부담하는지 범위를 분명히 할 필요가 있습니다.",
        "주요 설비와 소모품을 구분해 누가 부담하는지 적으세요.",
        "보일러·누수처럼 큰 수리는 누가 부담하나요?",
        [(MB, "623"), (MB, "626")],
        "특약의 범위와 수선의 규모에 따라 판단이 달라질 수 있습니다.",
    ),
    "renewal_waive": (
        "계약갱신 요구를 제한하는 문구",
        "주택 임차인의 갱신요구권과 관련된 문구입니다.",
        "갱신요구권을 이미 사용했는지, 제한하는 이유가 무엇인지 확인하세요.",
        "갱신요구권을 제한하는 근거와 예외 사유가 있나요?",
        [(JT, "6의3"), (JT, "10")],
        "주택임대차이고 갱신요구권을 아직 사용하지 않은 경우를 전제로 합니다.",
    ),
    "rent_increase": (
        "차임·보증금 증액 조건",
        "증액 시기와 한도가 법령 기준과 맞는지 확인이 필요합니다.",
        "증액 한도와 시기를 숫자로 적고, 법령 기준과 비교하세요.",
        "증액 한도와 산정 기준을 명시할 수 있나요?",
        [(JT, "7"), (JT + " 시행령", "8")],
        "계약 기간 중 또는 갱신 때의 증액 청구에 관한 기준입니다.",
    ),
    "entry_any": (
        "임대인의 출입에 관한 문구",
        "임차인이 사용하는 공간에 동의 없이 출입하는 내용인지 확인이 필요합니다.",
        "긴급한 경우를 제외하고 사전 연락과 동의를 받는다고 적으세요.",
        "방문 전에 연락하고 동의를 받는 것으로 바꿀 수 있나요?",
        [(MB, "623"), (MB, "624")],
        "보존을 위한 행위인지, 단순 점검인지에 따라 다를 수 있습니다.",
    ),
    "labor_penalty": (
        "퇴사·결근에 위약금이나 배상액을 정한 문구",
        "근로계약 불이행에 대한 위약금·손해배상액 예정과 관련된 문구입니다.",
        "금액이 정해진 이유를 확인하고 고용노동부(1350)에 문의하세요.",
        "실제 손해와 관계없이 금액을 미리 정한 이유가 무엇인가요?",
        [(LB, "20")],
        "근로자에 해당하는 경우에 적용됩니다.",
    ),
    "wage_deduct": (
        "임금에서 공제하는 문구",
        "임금은 전액 지급이 원칙이므로 공제 항목의 근거를 확인할 필요가 있습니다.",
        "공제 항목·금액·근거를 적어 달라고 요청하세요.",
        "어떤 항목을 어떤 근거로 공제하나요?",
        [(LB, "43")],
        "법령이나 단체협약에 따른 공제는 예외가 될 수 있습니다.",
    ),
    "overtime_unpaid": (
        "연장·야간·휴일근로 수당에 관한 문구",
        "추가 근로의 대가를 지급하지 않는 내용인지 확인이 필요합니다.",
        "추가 근로가 생길 때의 계산 방법을 적으세요.",
        "연장·야간·휴일근로 수당은 어떻게 계산하나요?",
        [(LB, "56"), (LB, "11")],
        "상시 근로자 수 등에 따라 적용 범위가 달라집니다.",
    ),
    "severance_waive": (
        "퇴직금을 포기하거나 급여에 포함하는 문구",
        "퇴직급여의 발생 요건과 지급 방법을 확인할 필요가 있습니다.",
        "1년 이상 근무할 가능성이 있다면 퇴직급여 처리 방법을 따로 확인하세요.",
        "퇴직금은 언제, 어떤 기준으로 지급하나요?",
        [("근로자퇴직급여 보장법", "4"), ("근로자퇴직급여 보장법", "8")],
        "계속근로기간과 소정근로시간에 따라 적용 여부가 달라집니다.",
    ),
    "dismiss_any": (
        "예고 없는 해고에 관한 문구",
        "해고의 사유·예고·통지 방법과 관련된 문구입니다.",
        "해고 사유와 예고 기간을 문서로 확인하세요.",
        "해고 예고와 서면 통지는 어떻게 하나요?",
        [(LB, "23"), (LB, "26"), (LB, "27")],
        "근속 기간과 상시 근로자 수에 따라 적용 범위가 달라집니다.",
    ),
    "unlimited_revision": (
        "수정·추가 작업의 범위가 정해지지 않은 문구",
        "수정 횟수나 추가 비용이 없으면 작업량을 예측하기 어렵습니다.",
        "무상 수정 횟수와 추가 작업의 단가를 적으세요.",
        "무상 수정은 몇 회이고, 초과하면 비용은 얼마인가요?",
        [(MB, "664")],
        "하도급에 해당하면 하도급법의 추가 기준이 적용될 수 있습니다.",
    ),
    "ip_all": (
        "지식재산권을 넓게 넘기는 문구",
        "양도 범위에 2차적저작물작성권과 기존 저작물이 포함되는지 확인이 필요합니다.",
        "양도 대상·시점·대가와 2차적저작물작성권 포함 여부를 나누어 적으세요.",
        "대금 지급 전에도 권리가 넘어가나요? 시안과 기존 자료도 포함되나요?",
        [("저작권법", "45"), ("저작권법", "14")],
        "저작물에 해당하는 결과물인지에 따라 달라집니다.",
    ),
    "pay_condition": (
        "대금 지급이 불확실한 조건에 묶인 문구",
        "지급일이 제3자의 지급이나 내부 사정에 달려 있으면 받는 날을 알 수 없습니다.",
        "검수일 등을 기준으로 지급 기한을 날짜로 정하세요.",
        "납품·검수 후 며칠 이내에 지급하나요?",
        [(MB, "665"), (SB, "13")],
        "하도급법은 원사업자·수급사업자 요건을 충족할 때 적용됩니다.",
    ),
    "no_refund": (
        "환불·청약철회를 제한하는 문구",
        "거래 방식에 따라 법령상 청약철회나 중도해지 기준이 적용될 수 있습니다.",
        "거래 방식(온라인·방문·계속거래)과 상품 종류를 확인하고 기준과 비교하세요.",
        "사용하지 않은 부분의 환불 기준은 무엇인가요?",
        [(EC, "17"), ("방문판매 등에 관한 법률", "31")],
        "온라인·전화 등 통신판매 또는 1개월 이상 계속거래인지에 따라 다릅니다. 개인 간 거래에는 적용되지 않을 수 있습니다.",
    ),
    "auto_renew": (
        "자동 갱신·자동 결제 문구",
        "갱신 시점과 해지 방법을 모르면 원하지 않는 결제가 생길 수 있습니다.",
        "갱신 전 안내 여부, 해지 기한과 방법을 확인하고 일정을 기록하세요.",
        "갱신 며칠 전에 알려 주고, 어디서 해지하나요?",
        [(EC, "13"), (YK, "9")],
        "유료 전환·정기결제에는 별도 고지·동의 기준이 적용될 수 있습니다.",
    ),
    "unilateral_change": (
        "한쪽이 조건을 바꿀 수 있다는 문구",
        "동의 없이 요금이나 내용이 바뀔 수 있는지 확인이 필요합니다.",
        "변경 시 사전 통지와 거부·해지 권리를 적으세요.",
        "조건이 바뀌면 미리 알리고 동의를 받나요?",
        [(YK, "10")],
        "여러 사람에게 쓰려고 미리 만든 약관인 경우의 기준입니다.",
    ),
    "excess_penalty": (
        "부담이 클 수 있는 위약금·배상 문구",
        "위약금이 계약금액에 비해 큰지, 계산 방법이 분명한지 확인이 필요합니다.",
        "위약금 비율과 계산 예시를 요청하고 분쟁해결기준과 비교하세요.",
        "위약금은 어떤 근거로 정했고, 얼마가 되나요?",
        [(YK, "8"), (MB, "398")],
        "약관인지 개별 합의인지에 따라 적용 법령이 다릅니다.",
    ),
    "exempt_liability": (
        "한쪽의 책임을 면제하는 문구",
        "고의·과실이 있는 경우까지 책임을 면하는 내용인지 확인이 필요합니다.",
        "책임을 지지 않는 경우를 구체적으로 한정해 달라고 요청하세요.",
        "과실로 손해가 생긴 경우에도 책임을 지지 않나요?",
        [(YK, "7"), (MB, "580")],
        "약관인지, 물건의 하자에 관한 문구인지에 따라 다릅니다.",
    ),
    "jurisdiction": (
        "관할 법원·소송 제한 문구",
        "분쟁이 생겼을 때 이용할 수 있는 절차가 제한되는지 확인이 필요합니다.",
        "관할을 법령에 따른 법원으로 정할 수 있는지 문의하세요.",
        "분쟁조정이나 다른 관할 법원도 이용할 수 있나요?",
        [(YK, "14")],
        "약관인 경우의 기준입니다.",
    ),
    "terminate_any": (
        "한쪽이 언제든 끝낼 수 있다는 문구",
        "해지 사유·예고 기간과 이미 한 일의 정산 방법을 확인할 필요가 있습니다.",
        "해지 예고 기간과 기성 부분 정산을 적으세요.",
        "중간에 끝나면 이미 한 일이나 낸 돈은 어떻게 정산하나요?",
        [(YK, "9"), (MB, "673")],
        "약관인지, 도급 계약인지에 따라 다릅니다.",
    ),
    "prededuct": (
        "이자나 비용을 미리 떼는 문구",
        "실제로 받은 금액과 갚을 금액이 다를 수 있습니다.",
        "실수령액과 원금을 각각 적고 이자율을 다시 계산하세요.",
        "실제로 받는 금액은 얼마이고, 이자는 어떤 금액을 기준으로 하나요?",
        [(IL, "3"), (IL, "2"), (IL, "4")],
        "금전대차 계약에 적용됩니다.",
    ),
    "guarantee": (
        "보증 책임의 범위에 관한 문구",
        "보증 한도와 기간이 정해지지 않으면 부담이 얼마나 커질지 알기 어렵습니다.",
        "보증 최고액과 기간을 숫자로 적으세요.",
        "보증 최고액과 기간은 얼마인가요?",
        [("보증인 보호를 위한 특별법", "4"), (MB, "428의3"), (MB, "428의2")],
        "보증의 종류와 보증인의 지위에 따라 다릅니다.",
    ),
    "vague": (
        "구체적으로 정해지지 않은 문구",
        "금액·날짜·방법이 정해지지 않아 서로 다르게 이해할 수 있습니다.",
        "금액, 날짜, 방법을 숫자와 문장으로 확정해 달라고 요청하세요.",
        "이 부분을 지금 구체적으로 정할 수 있나요?",
        [],
        "표현의 명확성에 관한 확인 항목이며 법령 위반을 뜻하지 않습니다.",
    ),
}
LINKS = {
    "iros": ("인터넷등기소", "https://www.iros.go.kr/"),
    "gov": ("정부24", "https://www.gov.kr/"),
    "molit": ("국토교통부 실거래가 공개시스템", "https://rt.molit.go.kr/"),
    "hug": ("HUG 안심전세포털", "https://www.khug.or.kr/jeonse/web/s01/s010102.jsp"),
    "hometax": ("국세청 홈택스", "https://www.hometax.go.kr/"),
    "kca": ("한국소비자원 분쟁해결기준", "https://www.kca.go.kr/odr/cm/in/rsltnCrtral.do"),
    "moel": ("고용노동부 노동포털", "https://labor.moel.go.kr/"),
    "fss": ("금융감독원", "https://www.fss.or.kr/"),
    "klac": ("대한법률구조공단", "https://www.klac.or.kr/"),
    "copy": ("한국저작권위원회", "https://www.copyright.or.kr/"),
    "hldcc": ("주택임대차분쟁조정위원회", "https://www.hldcc.or.kr/"),
    "mw": ("최저임금위원회", K.MW),
}
# 문서만으로 알 수 없어 사용자가 직접 확인할 항목
CHECK = {
    "lease": [
        ("등기사항증명서에서 소유자와 임대인이 같은지, 근저당·압류가 있는지 확인", "iros", [(JT, "3의2")]),
        ("건축물대장에서 용도와 위반건축물 표시 확인", "gov", []),
        ("선순위 임차인·확정일자 정보와 임대인의 납세증명서 요청", "gov", [(JT, "3의6"), (JT, "3의7")]),
        ("주변 실거래가와 보증금 비교(참고용)", "molit", []),
        ("전세보증금 반환보증 가입 가능 여부 확인", "hug", []),
        ("입주 당일 전입신고와 확정일자 받기", "gov", [(JT, "3"), (JT, "3의2")]),
        ("신고 대상이면 체결일부터 30일 이내 임대차 신고", "gov", [("부동산 거래신고 등에 관한 법률", "6의2")]),
        ("대리인이 계약하면 위임장과 본인 의사 확인", "klac", [(MB, "114")]),
    ],
    "sale": [
        ("등기사항증명서에서 소유자와 근저당·가압류 확인(계약 전·잔금 전)", "iros", []),
        ("건축물대장·토지대장의 면적과 용도 확인", "gov", []),
        ("최근 실거래가 비교(참고용)", "molit", []),
        ("체결일부터 30일 이내 부동산 거래 신고", "gov", [("부동산 거래신고 등에 관한 법률", "3")]),
        ("계약금 해제 조건과 이행 착수 시점 확인", "klac", [(MB, "565")]),
    ],
    "labor": [
        ("근로계약서 사본을 받았는지 확인", "moel", [(LB, "17")]),
        ("적용 연도의 최저임금 확인", "mw", [("최저임금법", "6")]),
        ("사회보험 가입 여부 확인", "moel", []),
        ("상시 근로자 수(5인 이상 여부) 확인", "moel", [(LB, "11")]),
    ],
    "service": [
        ("상대방의 사업자 정보와 담당자 연락처 확인", "hometax", []),
        ("업무 범위·산출물 목록을 별지로 정리", None, [(MB, "664")]),
        ("하도급법 적용 대상인지 확인", "klac", [(SB, "2")]),
        ("저작권 양도·이용허락 범위 확인", "copy", [("저작권법", "45"), ("저작권법", "46")]),
    ],
    "consumer": [
        ("판매자의 상호·연락처·통신판매업 신고 정보 확인", "kca", [(EC, "13")]),
        ("거래 방식(온라인·방문·계속거래)에 맞는 철회·해지 기준 확인", "kca", [(EC, "17"), ("방문판매 등에 관한 법률", "31")]),
        ("품목별 소비자분쟁해결기준 확인", "kca", [("소비자기본법", "16")]),
        ("할부 결제라면 할부 철회·항변권 확인", "kca", [("할부거래에 관한 법률", "8"), ("할부거래에 관한 법률", "16")]),
    ],
    "goods": [
        ("물건의 상태를 사진으로 남기고 작동 여부 확인", None, []),
        ("판매자 본인 명의 계좌인지 확인", None, []),
        ("하자가 발견될 때의 처리 방법 합의", "klac", [(MB, "580"), (MB, "582")]),
    ],
    "loan": [
        ("실제 송금액과 원금이 같은지 이체 기록으로 확인", None, [(IL, "3")]),
        ("이자율이 최고이자율 이내인지 확인", "fss", [(IL, "2"), (RATE_RULE, "본문")]),
        ("대부업자라면 등록 여부 확인", "fss", [("대부업 등의 등록 및 금융이용자 보호에 관한 법률", "3")]),
    ],
    "other": [
        ("계약 유형을 직접 선택해 유형별 검토를 다시 실행", None, []),
        ("당사자 신원과 권한 확인", "klac", []),
        ("중요한 약속이 모두 문서에 적혔는지 확인", None, []),
    ],
}


def src(refs):
    return [K.article(*r) for r in refs]


def won(n):
    return f"{n:,}원"


def day(s):
    try:
        return dt.date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


class Review:
    def __init__(self, dtype, fields, segments, pages=()):
        self.t, self.F, self.S, self.pages, self.out = (
            dtype,
            {f["key"]: f for f in fields if f.get("value") not in (None, "")},
            segments,
            pages,
            [],
        )
        self.raw = {f["key"]: f for f in fields}

    def v(self, k):
        return self.F[k]["value"] if k in self.F else None

    def ev(self, *keys):
        return [
            {
                "page": self.F[k]["page"],
                "quote": self.F[k]["raw"],
                "boxes": self.F[k].get("boxes", []),
                "label": label(k, self.t),
                "line_ids": self.F[k].get("line_ids", []),
                "unsure": bool(self.F[k].get("review")),
            }
            for k in keys
            if k in self.F
        ]

    def add(
        self,
        id,
        status,
        title,
        why,
        step,
        evidence=(),
        sources=(),
        severity="medium",
        applies="",
        question="",
        category="consistency",
    ):
        if any(e.get("unsure") for e in evidence):
            why += " 읽은 값 가운데 확신이 낮은 것이 있으니 원문의 값부터 확인하세요."
        self.out.append(
            {
                "id": id,
                "status": status,
                "severity": severity,
                "category": category,
                "title": title,
                "explanation": why,
                "next_step": step,
                "question": question,
                "evidence": list(evidence),
                "sources": list(sources),
                "applies_when": applies,
                "legal_conclusion": None,
            }
        )

    def run(self):
        self.amounts()
        self.dates()
        getattr(self, "t_" + self.t, lambda: None)()
        self.clauses()
        self.missing()
        self.page_checks()
        order = {"needs_confirmation": 0, "missing": 1, "external_required": 2, "consistent": 3, "not_applicable": 4}
        sv = {"high": 0, "medium": 1, "low": 2}
        return sorted(self.out, key=lambda f: (order[f["status"]], sv[f["severity"]]))

    def amounts(self):
        for k, f in self.F.items():
            if f.get("mismatch"):
                self.add(
                    f"mismatch-{k}",
                    "needs_confirmation",
                    f"{label(k, self.t)}의 한글 금액과 숫자 금액이 다릅니다",
                    "같은 항목에 적힌 두 금액이 서로 다르게 읽혔습니다.",
                    "원문을 확대해 확인하고, 실제로 다르면 어느 금액이 맞는지 정정하세요.",
                    self.ev(k),
                    severity="high",
                )
        big = "DEPOSIT" if self.t == "lease" else "TOTAL"
        if self.v(big) and self.v("BALANCE") is not None and self.v("DOWN") is not None:
            parts = [k for k in ("DOWN", "MIDDLE", "BALANCE") if self.v(k) is not None]
            s = sum(self.v(k) for k in parts)
            calc = " + ".join(f"{label(k, self.t)} {won(self.v(k))}" for k in parts) + f" = {won(s)}"
            if s == self.v(big):
                self.add(
                    "sum-ok",
                    "consistent",
                    "지급 항목의 합계가 총액과 일치합니다",
                    f"{calc}, 총액 {won(self.v(big))}",
                    "금액이 원문과 같은지 눈으로 한 번 더 확인하세요.",
                    self.ev(big, *parts),
                    severity="low",
                )
            else:
                self.add(
                    "sum-mismatch",
                    "needs_confirmation",
                    f"지급 항목의 합계가 {label(big, self.t)}과 다릅니다",
                    f"{calc}이지만 {label(big, self.t)}은 {won(self.v(big))}입니다. 차이는 {won(abs(s - self.v(big)))}입니다.",
                    "중도금 누락, 판독 오류, 금액 기재 오류 중 무엇인지 확인하세요.",
                    self.ev(big, *parts),
                    severity="high",
                    question="각 지급 항목의 금액과 총액 중 어느 것이 맞나요?",
                )

    def dates(self):
        a, b, c, h = (day(self.v(k)) for k in ("START", "END", "DATE", "HANDOVER"))
        if a and b:
            if b < a:
                self.add(
                    "date-order",
                    "needs_confirmation",
                    "종료일이 시작일보다 빠릅니다",
                    f"시작일 {a}, 종료일 {b}로 읽혔습니다.",
                    "날짜 판독과 원문 기재를 확인하세요.",
                    self.ev("START", "END"),
                    severity="high",
                )
            else:
                self.add(
                    "date-ok",
                    "consistent",
                    "계약 기간의 앞뒤가 맞습니다",
                    f"{a}부터 {b}까지 {(b - a).days + 1}일입니다.",
                    "기간이 합의한 내용과 같은지 확인하세요.",
                    self.ev("START", "END"),
                    severity="low",
                )
        if c and b and b < c:
            self.add(
                "date-expired",
                "needs_confirmation",
                "종료일이 계약일보다 빠릅니다",
                f"계약일 {c}, 종료일 {b}로 읽혔습니다.",
                "연도를 잘못 적었거나 잘못 읽었는지 확인하세요.",
                self.ev("DATE", "END"),
                severity="high",
            )
        if self.t == "lease" and a and h and h > a:
            self.add(
                "handover-late",
                "needs_confirmation",
                "인도일이 임대차 시작일보다 늦습니다",
                f"시작일 {a}, 인도일 {h}로 읽혔습니다.",
                "입주 전 기간의 차임을 내야 하는지 확인하세요.",
                self.ev("START", "HANDOVER"),
            )

    def t_lease(self):
        a, b = day(self.v("START")), day(self.v("END"))
        if a and b and 0 < (b - a).days + 1 < 729:
            self.add(
                "lease-term",
                "needs_confirmation",
                "임대차 기간이 2년보다 짧습니다",
                f"문서의 기간은 약 {round(((b - a).days + 1) / 30.4)}개월입니다. 법령에는 2년 미만으로 정한 주택 임대차 기간에 관한 규정이 있습니다.",
                "짧은 기간을 원하는지, 2년을 주장할 수 있는지 확인하세요.",
                self.ev("START", "END"),
                src([(JT, "4")]),
                applies="주거용 건물의 임대차인 경우입니다. 일시사용 임대차에는 적용되지 않을 수 있습니다.",
                question="기간을 2년보다 짧게 정한 이유가 있나요?",
            )
        if self.v("DEPOSIT") and self.v("DOWN") and self.v("DOWN") > self.v("DEPOSIT") * 0.2:
            self.add(
                "lease-down",
                "needs_confirmation",
                "계약금 비중이 큽니다",
                f"계약금이 보증금의 {self.v('DOWN') / self.v('DEPOSIT') * 100:.0f}%입니다. 법정 기준 위반을 뜻하지 않으며, 계약이 해제될 때 돌려받는 조건을 미리 볼 필요가 있습니다.",
                "계약금 반환 조건과 해제 조건을 확인하세요.",
                self.ev("DOWN", "DEPOSIT"),
                src([(MB, "565")]),
                severity="low",
            )

    def t_sale(self):
        if self.v("TOTAL") and self.v("DOWN") and self.v("DOWN") > self.v("TOTAL") * 0.2:
            self.add(
                "sale-down",
                "needs_confirmation",
                "계약금 비중이 큽니다",
                f"계약금이 매매대금의 {self.v('DOWN') / self.v('TOTAL') * 100:.0f}%입니다.",
                "해제 시 계약금 처리 조건을 확인하세요.",
                self.ev("DOWN", "TOTAL"),
                src([(MB, "565")]),
                severity="low",
            )

    def t_labor(self):
        w, h, br = self.v("WAGE"), self.v("HOURS"), self.v("BREAK")
        raw = self.F.get("WAGE", {}).get("raw", "")
        ln = " ".join(self.F.get("WAGE", {}).get("context", [])) + raw
        start = self.v("START") or self.v("DATE")
        mw = K.minimum_wage(start) if start else None
        monthly = bool(re.search(r"월\s*(급|\d|금)|월급|/월", ln)) or (w or 0) >= 300000
        hourly = not monthly and (bool(re.search(r"시급|시간급|시간당", ln)) or (w or 0) < 60000)
        notice = lambda m: [
            {
                "law": m["title"],
                "article": "고시",
                "title": "시간급 최저임금액",
                "quote": m["text"],
                "effective_from": m["effective_from"],
                "checked_at": K.meta()["as_of"],
                "url": m["url"],
            }
        ]
        if w and mw and hourly:
            if w < mw["value"]:
                self.add(
                    "wage-min",
                    "needs_confirmation",
                    f"시급이 {mw['effective_from'][:4]}년 최저임금보다 낮게 적혀 있습니다",
                    f"문서의 시급은 {won(w)}, 해당 연도의 최저임금은 시간급 {won(mw['value'])}입니다.",
                    "판독이 맞는지, 수습 등 예외가 적용되는지 확인하세요.",
                    self.ev("WAGE"),
                    notice(mw) + src([("최저임금법", "6"), ("최저임금법", "5")]),
                    severity="high",
                    applies="근로자에게 적용됩니다. 1년 이상 계약의 수습 기간 등에는 별도 기준이 있습니다.",
                    question="시급이 최저임금보다 낮은 이유가 무엇인가요?",
                )
            else:
                self.add(
                    "wage-ok",
                    "consistent",
                    "시급이 해당 연도 최저임금 이상으로 적혀 있습니다",
                    f"문서 {won(w)}, {mw['effective_from'][:4]}년 최저임금 {won(mw['value'])}입니다.",
                    "주휴수당 포함 여부를 확인하세요.",
                    self.ev("WAGE"),
                    notice(mw),
                    severity="low",
                )
        elif w and monthly and mw and h:
            wk = min((h - (br or 0)) / 60, 8) * 5
            if wk >= 40 and w < mw["value"] * 209:
                self.add(
                    "wage-month",
                    "needs_confirmation",
                    "월급을 시간급으로 환산해 확인할 필요가 있습니다",
                    f"주 40시간(월 209시간) 기준 최저임금 월 환산액은 {won(mw['value'] * 209)}이고, 문서의 월급은 {won(w)}입니다.",
                    "실제 근무일수와 수당 구성을 확인해 다시 계산하세요.",
                    self.ev("WAGE", "HOURS"),
                    notice(mw) + src([("최저임금법", "6")]),
                    applies="주 5일, 주 40시간 근무로 가정한 계산입니다.",
                )
        if w and not mw and start:
            self.add(
                "wage-unknown",
                "external_required",
                "해당 연도의 최저임금을 확인해야 합니다",
                f"{start[:4]}년 기준값이 이 프로그램에 없습니다.",
                "최저임금위원회에서 해당 연도 기준을 확인하세요.",
                self.ev("WAGE"),
            )
        if h:
            work = h - (br or 0)
            need = 60 if work >= 480 else 30 if work >= 240 else 0
            if br is not None and br < need:
                self.add(
                    "break-short",
                    "needs_confirmation",
                    "근로시간에 비해 휴게시간이 짧습니다",
                    f"근로 {work / 60:g}시간에 휴게 {br}분으로 읽혔습니다.",
                    "휴게시간과 실제 근무시간을 확인하세요.",
                    self.ev("HOURS", "BREAK"),
                    src([(LB, "54")]),
                    severity="high",
                    applies="근로시간이 4시간이면 30분 이상, 8시간이면 1시간 이상입니다. 4시간 근무는 근로자의 명시적 요청에 따른 예외가 있습니다.",
                )
            if work > 480:
                self.add(
                    "hours-long",
                    "needs_confirmation",
                    "하루 근로시간이 8시간을 넘습니다",
                    f"휴게시간을 뺀 근로시간이 {work / 60:g}시간으로 계산됩니다.",
                    "연장근로 합의와 가산수당을 확인하세요.",
                    self.ev("HOURS", "BREAK"),
                    src([(LB, "50"), (LB, "53"), (LB, "56")]),
                    applies="상시 5인 이상 사업장 여부와 근로시간 특례에 따라 다를 수 있습니다.",
                )

    def t_loan(self):
        r = self.v("RATE")
        raw = self.F.get("RATE", {}).get("raw", "")
        if r is not None:
            y = r * 12 if re.search(r"^\s*월", raw) else r
            if y > 20:
                self.add(
                    "rate-high",
                    "needs_confirmation",
                    "이자율이 연 20%를 넘게 적혀 있습니다",
                    f"문서의 이자율은 {raw}" + (f"이고 연 {y:g}%로 환산됩니다." if y != r else "입니다."),
                    "단위(연·월)와 판독이 맞는지 확인하고, 최고이자율 기준과 비교하세요.",
                    self.ev("RATE"),
                    src([(IL, "2"), (RATE_RULE, "본문")]),
                    severity="high",
                    applies="금전대차이고 원금이 10만원 이상인 경우입니다. 약정한 시점의 최고이자율이 기준입니다.",
                    question="이자율의 단위는 연인가요, 월인가요?",
                )
            else:
                self.add(
                    "rate-ok",
                    "consistent",
                    "이자율이 연 20% 이내로 적혀 있습니다",
                    f"문서의 이자율은 {raw}입니다. 수수료 등 다른 비용은 포함하지 않은 값입니다.",
                    "별도 수수료나 공제가 있는지 확인하세요.",
                    self.ev("RATE"),
                    src([(RATE_RULE, "본문")]),
                    severity="low",
                )

    def t_consumer(self):
        r = self.raw.get("REFUND", {}).get("raw") or ""
        m = re.search(r"(\d+)\s*일", r)
        if m and int(m[1]) < 7:
            self.add(
                "refund-short",
                "needs_confirmation",
                "철회·환불 기간이 7일보다 짧습니다",
                f"문서의 기간은 {r}입니다.",
                "온라인 등 통신판매라면 법령의 청약철회 기간과 비교하세요.",
                self.ev("REFUND"),
                src([(EC, "17")]),
                applies="통신판매인 경우의 기준이며 예외 사유가 있습니다.",
            )
        p = self.v("PENALTY")
        if p and p > 10:
            self.add(
                "penalty-rate",
                "needs_confirmation",
                "중도해지 위약금 비율을 확인하세요",
                f"문서의 비율은 {self.F['PENALTY']['raw']}입니다. 품목별 분쟁해결기준과 다를 수 있습니다.",
                "한국소비자원에서 해당 품목의 기준을 확인하세요.",
                self.ev("PENALTY"),
                src([(YK, "8")]),
                applies="품목과 계약 방식에 따라 기준이 다릅니다.",
            )

    def clauses(self):
        for s in self.S:
            k = s.get("attention")
            if not k or k == "none":
                continue
            title, why, step, q, refs, ap = C[k]
            hi = k in (
                "movein_block",
                "deposit_delay",
                "labor_penalty",
                "severance_waive",
                "prededuct",
                "guarantee",
                "ip_all",
                "pay_condition",
                "no_refund",
                "excess_penalty",
                "exempt_liability",
            )
            self.add(
                f"clause-{k}-{s['id']}",
                "needs_confirmation",
                title,
                why,
                step,
                [{"page": s["page"], "quote": s["text"], "boxes": s["boxes"], "label": "조항 원문", "line_ids": s["line_ids"]}],
                src(refs),
                "high" if hi else "low" if k == "vague" else "medium",
                ap,
                q,
                "clause",
            )
            self.out[-1]["concept"], self.out[-1]["confidence"], self.out[-1]["detected_by"] = (
                k,
                s.get("attention_conf"),
                s.get("attention_by"),
            )

    def missing(self):
        for k in REQUIRED[self.t]:
            if k in self.F:
                continue
            f = self.raw.get(k)
            if k == "BALANCE" and self.t == "lease" and not self.v("DEPOSIT"):
                continue
            self.add(
                f"missing-{k}",
                "missing",
                f"{label(k, self.t)} 항목을 찾지 못했습니다",
                (
                    f"'{f['raw']}'를 정확한 값으로 읽지 못했습니다."
                    if f and f.get("raw")
                    else "문서에 없거나, 글자를 읽지 못했거나, 다른 표현으로 적혔을 수 있습니다."
                ),
                "원문을 확인해 값을 직접 입력하거나, 빠진 내용이면 추가를 요청하세요.",
                [],
                src(MISSING_SRC.get((self.t, k), [])),
                "medium" if (self.t, k) in MISSING_SRC else "low",
                category="missing",
            )

    def page_checks(self):
        for p in self.pages:
            if p.get("warnings"):
                self.add(
                    f"page-{p['page']}",
                    "missing",
                    f"{p['page']}쪽의 판독 상태를 확인하세요",
                    " ".join(p["warnings"]),
                    "밝은 곳에서 문서 전체가 나오도록 다시 촬영하거나 값을 직접 확인하세요.",
                    [],
                    severity="medium",
                    category="quality",
                )
        nums = [p["printed"] for p in self.pages if p.get("printed")]
        if nums:
            total = max(n[1] for n in nums)
            have = {n[0] for n in nums}
            lost = [i for i in range(1, total + 1) if i not in have]
            if lost and len(have) == len(self.pages):
                self.add(
                    "page-missing",
                    "missing",
                    "빠진 페이지가 있을 수 있습니다",
                    f"문서에 적힌 쪽 번호 기준으로 {', '.join(map(str, lost))}쪽이 없습니다.",
                    "빠진 쪽을 추가로 올려 주세요.",
                    [],
                    severity="high",
                    category="quality",
                )


def checklist(dtype):
    return [
        {"id": f"{dtype}-{i}", "text": t, "link": {"name": LINKS[l][0], "url": LINKS[l][1]} if l else None, "sources": src(r)}
        for i, (t, l, r) in enumerate(CHECK[dtype])
    ]
