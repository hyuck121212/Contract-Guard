import pytest

from contract_guard.normalize import korean_number, normalize, parse_amount, parse_date, parse_hours, parse_minutes, parse_percent


def test_amounts():
    for s, v in {
        "50,000,000원": 50_000_000,
        "금 5,000만원": 50_000_000,
        "금 오천만원정(₩50,000,000)": 50_000_000,
        "1억 2,500만원": 125_000_000,
        "3억원": 300_000_000,
        "금 일억이천삼백만원정": 123_000_000,
        "월 2,000,000원": 2_000_000,
        "₩10,320": 10_320,
        "105,000만원": 1_050_000_000,
    }.items():
        assert parse_amount(s)["value"] == v, s


def test_amount_uncertain_is_none():
    for s in ("5O,000,000", "2026년 3월 1일", "50,00,000원", "매월 25일", "10%", ""):
        assert parse_amount(s)["value"] is None, s


def test_korean_and_digit_mismatch():
    assert parse_amount("금 오천만원정(₩5,000,000)")["mismatch"]
    assert not parse_amount("금 오천만원정(₩50,000,000)")["mismatch"]


def test_dates_and_times():
    assert parse_date("2026. 3. 1.") == parse_date("2026년 03월 01일") == parse_date("2026-03-01") == "2026-03-01"
    assert parse_date("2026년 2월 30일") is None
    assert (
        parse_hours("09시 00분부터 18시 00분까지") == 540 and parse_hours("22:00 ~ 06:00") == 480 and parse_hours("9시") is None
    )
    assert parse_minutes("1시간") == 60 and parse_minutes("30분") == 30 and parse_minutes("1시간 30분") == 90


def test_percent_and_dispatch():
    assert parse_percent("연 24%") == 24 and parse_percent("1000분의 1") == 0.1 and korean_number("가나") is None
    assert normalize("RENT", "금 600,000원") == 600_000 and normalize("END", "없음") is None


def test_ocr_separator_confusion():
    for s, v in {
        "금5,000.000원": 5_000_000,
        "(w50.000.000)": 50_000_000,
        "600.000원": 600_000,
        "금오천만원정(w50.000.000)": 50_000_000,
    }.items():
        assert parse_amount(s)["value"] == v, s
    assert parse_amount("2026.10.15")["value"] is None and parse_amount("59.84")["value"] is None


def test_fragment_grows_to_whole_expression():
    from contract_guard.normalize import whole

    for text, part, want in [
        ("- 계약할 때 4,900,000원", "900,000원", "4,900,000원"),
        ("매달 내는 돈 금 일백이십육만원정 (1,260,000원), 내는 날은 매월 말일", "260,000", "금 일백이십육만원정 (1,260,000원)"),
        ("- 이사하는 날(2025년 8월 26일) 29,700만원", "700만", "29,700만원"),
        ("보증금 ₩50,000,000 (금 오천만원정)", "50", "₩50,000,000 (금 오천만원정)"),
        ("잔금 5,000,000원 및 중도금 3,000,000원", "3,000", "3,000,000원"),
    ]:
        a = text.index(part)
        x, y, ok = whole("DOWN", text, a, a + len(part))
        assert ok and text[x:y].strip() == want, (text, text[x:y])
    assert whole("DOWN", "- 이사하는 날(2025년 8월 26일)", 16, 18)[2] is False  # 날짜 조각은 금액이 아니다
    t = "열쇠 넘겨주는 날 2026. 3. 19."
    x, y, ok = whole("HANDOVER", t, t.index("19"), len(t))
    assert ok and t[x:y].startswith("2026. 3. 19")


@pytest.mark.parametrize(
    "text,name",
    [
        ("파는 곳: (주)가상상사 / 쓰는 사람: 조다온", "(주)가상상사"),
        ("임대인 : 김연습과", "김연습"),
        ("(이하 갑) 박예시는", "박예시"),
    ],
)
def test_party_name_keeps_company_mark(text, name):
    from contract_guard.nlp import trim

    a = text.index(name)
    for start in {a, max(0, a - 1)}:
        x, y = trim("PARTY_A", text, start, a + len(name))
        assert text[x:y] == name


def test_digit_cross_check():
    from contract_guard.ocr import checkable, digits, digits_differ

    sure = lambda t, p=0.95: (t, [p] * len(t))  # noqa: E731
    assert digits_differ("금 이천칠백만원정 (427,000,000)", sure("금 이천칠백만원정 (₩27,000,000)"))  # ₩를 4로 읽은 실수
    assert not digits_differ("금 이천칠백만원정 (427,000,000)", sure("(₩27,000,000)", 0.3))  # 보조 인식기도 자신이 없으면 무시
    assert not digits_differ("전용면적 84.53m2", sure("전용면적 84.53㎡"))
    assert digits("③ 제3항") == "33" and not checkable("1/ 3") and checkable("2026. 1. 1.")
