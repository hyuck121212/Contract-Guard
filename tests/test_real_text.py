"""실제 약관과 새로 쓴 계약서에서 드러난 문제가 다시 생기지 않는지 본다."""

import numpy as np
import pytest

from contract_guard import nlp, structure
from contract_guard.attention import fair
from contract_guard.fields import rule_extract
from contract_guard.normalize import normalize
from contract_guard.ocr import GAP, word_gap


def test_two_digit_year_and_break_range():
    assert normalize("START", "26년 6월 1일") == "2026-06-01"
    assert normalize("START", "26. 6. 1.") is None  # '년'이 없으면 번호일 수도 있다
    assert normalize("BREAK", "12시 00분 ~ 13시 00분") == 60
    assert normalize("BREAK", "1시간 30분") == 90


@pytest.mark.parametrize(
    "line,want",
    [
        ("주는 분: 변솔아, 받는 분: 금나무", {"PARTY_A": "변솔아", "PARTY_B": "금나무"}),
        ("공급자 (주)해솔 / 구매자 이나라", {"PARTY_A": "(주)해솔", "PARTY_B": "이나라"}),
        ("임차인: 이하늘", {"PARTY_B": "이하늘"}),
        ("매도인과 매수인 쌍방은 계약을 체결한다", {}),
        ("회사 사정으로 변경될 수 있다", {}),
        ("고객 과실", {}),
    ],
)
def test_party_labels(line, want):
    got = {k: line[a:b] for _, a, b, k in rule_extract([line]) if k.startswith("PARTY")}
    assert got == want


def test_until_and_from_fix_start_and_end():
    s = "인도일로부터 2027년 3월 13일까지로 한다"
    a = s.index("2027")
    assert nlp.refine("START", s, a, a + 12)[0] == "END"
    s = "2026년 3월 14일부터 일한다"
    assert nlp.refine("END", s, 0, 12)[0] == "START"


def test_name_is_not_glued_to_its_label():
    s = "임대하는사람이마루 임차하는 사람황나래"
    k, a, b = nlp.refine("PARTY_A", s, 6, 7)
    assert s[a:b] == "이마루"
    i = s.index("황")
    k, a, b = nlp.refine("PARTY_B", s, i, i + 3)
    assert s[a:b] == "황나래"


def test_break_time_is_not_working_hours():
    s = "업무 종료 18시 30분 휴게 시간 15시 00분 ~ 15시 30분"
    a = s.index("15시")
    assert nlp.refine("HOURS", s, a, len(s))[0] == "BREAK"


def test_word_gap_follows_each_line():
    small = np.array([0.33, 0.36, 0.3, 0.62, 0.35, 0.7])  # 작은 글씨: 글자 사이도 넓게 보인다
    assert 0.36 < word_gap(small) < 0.62
    assert word_gap(np.array([0.05, 0.1, 0.12])) == pytest.approx(0.405, abs=0.02)
    even = np.array([0.27, 0.33, 0.39, 0.45, 0.5])  # 뚜렷한 경계가 없으면 기본값
    assert word_gap(even) == GAP


def test_long_paragraph_is_read_by_sentence():
    t = (
        "회사는 서비스의 내용을 변경하는 경우 적용일 7일 전에 공지합니다. 회원은 변경된 내용에 동의하지 않으면 해지할 수 있습니다. "
        "다만, 이미 납부한 이용료는 어떠한 사유로도 환불되지 않습니다."
    )
    assert len(nlp.sentences(t)) == 3
    assert nlp.sentences("이용료는 매월 1일에 낸다. 카드로 낸다.") == ["이용료는 매월 1일에 낸다. 카드로 낸다."]


def line(i, t, x, w, y):
    return {"id": i, "text": t, "boxes": [{"x": x, "y": y, "w": w, "h": 0.02}]}


def test_narrow_paragraph_is_joined():
    L = [
        line(0, "넓은 문단의 첫 줄은 쪽의 오른쪽 끝까지 글자가 가득 차 있습니다.", 0.05, 0.9, 0.05),
        line(1, "참가자는 홈페이지를 통한 신청 후 하루 안에 등록비를 지정한", 0.05, 0.6, 0.1),
        line(2, "계좌로 입금하고 일주일 안에 나머지 참가비를 모두 완납하여야", 0.05, 0.6, 0.13),
        line(3, "한다.", 0.05, 0.05, 0.16),
        line(4, "넓은 문단의 둘째 줄도 쪽의 오른쪽 끝까지 글자가 가득 차 있습니다.", 0.05, 0.9, 0.2),
        line(5, "넓은 문단의 셋째 줄도 쪽의 오른쪽 끝까지 글자가 가득 차 있습니다.", 0.05, 0.9, 0.23),
    ]
    S = [s["text"] for s in structure.segments([{"page": 1, "lines": L}])]
    assert any(s.startswith("참가자는") and s.endswith("완납하여야 한다.") for s in S), S


@pytest.mark.parametrize(
    "text,k,ok",
    [
        ("계약이 해제된 때에는 공급대금 총액의 10%는 위약금으로 갑에게 귀속된다", "excess_penalty", True),
        ("사업자는 이용요금의 배액을 손해배상액으로 이용자에게 지급합니다", "excess_penalty", True),
        ("지체일수 1일마다 대금의 5%를 납부한다", "excess_penalty", False),
        ("이용자는 사업자에게 총액의 30%를 지급한다", "excess_penalty", False),
        ("회사는 이용자의 손해에 책임을 지지 않습니다", "exempt_liability", False),
        ("연습용 가상 문서 · 실제 계약에 사용할수 없음", "ip_all", True),
        ("견본 제품의 사진은 을이 다른 곳에 사용할 수 없다", "ip_all", False),
    ],
)
def test_clearly_fair_clauses(text, k, ok):
    assert fair(text, k) is ok


@pytest.mark.parametrize(
    "text,k",
    [
        ("월 급여에는 연장근로수당과 야간근로수당이 모두 포함되어 있으며 별도로 청구할 수 없다.", "overtime_unpaid"),
        ("퇴직금은 매월 급여에 포함하여 지급하며 퇴사 시 따로 청구하지 않는다.", "severance_waive"),
        ("연습용 가상 문서 · 실제 계약에 사용할 수 없음", "none"),
        ("임차인은 계약이 끝나면 목적물을 원래 상태로 돌려주고 임대인은 보증금을 반환한다.", "none"),
    ],
)
def test_labor_and_lease_clauses(text, k):
    from contract_guard import nlp

    assert nlp.clause_attention([text])[0][0] == k
