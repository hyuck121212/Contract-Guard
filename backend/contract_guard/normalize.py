"""금액·날짜·시간·비율 정규화. 애매하면 None을 돌려주고 추정하지 않는다."""

import datetime as dt
import re
from decimal import Decimal, InvalidOperation

DIG = {c: i for i, c in enumerate("영일이삼사오육칠팔구")} | {"공": 0, "육": 6, "륙": 6}
SMALL = {"십": 10, "백": 100, "천": 1000}
BIG = {"만": 10**4, "억": 10**8, "조": 10**12}


def korean_number(s):
    """'오천삼백만' → 53000000. 한글 숫자가 아니면 None."""
    s = re.sub(r"[\s,]", "", s)
    if not s or any(c not in DIG and c not in SMALL and c not in BIG for c in s):
        return None
    total = sec = num = 0
    seen = False
    for c in s:
        if c in DIG:
            if seen and num:
                return None
            num, seen = DIG[c], True
        elif c in SMALL:
            sec += (num or 1) * SMALL[c]
            num, seen = 0, False
        else:
            total += ((sec + num) or 1) * BIG[c]
            sec = num = 0
            seen = False
    return total + sec + num


def _mixed(s):
    """'1억 2,500만' / '5,000만' / '50,000,000'"""
    s = re.sub(r"[\s,]", "", s)
    if re.fullmatch(r"\d+", s):
        return int(s)
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)억)?(?:(\d+(?:\.\d+)?)(천)?만)?(\d+)?", s)
    if not m or not any(m.groups()):
        return None
    v = Decimal(m[1] or 0) * 10**8 + Decimal(m[2] or 0) * (1000 if m[3] else 1) * 10**4 + Decimal(m[4] or 0)
    return int(v) if v == int(v) else None


AMOUNT = re.compile(
    r"(?<![A-Za-z\d,.])(?:[₩￦\\]\s*)?(\d[\d,]*(?:\.\d+)?(?:\s*억(?:\s*\d[\d,]*(?:\.\d+)?\s*천?\s*만)?|\s*천?\s*만)?(?:\s*\d[\d,]*)?)\s*(원)?"
)
HAN_AMOUNT = re.compile(r"([일이삼사오육륙칠팔구십백천만억조\s]{2,}?)\s*원")


def fix_separators(text):
    """원화에는 소수점이 없으므로 '5,000.000원'처럼 점으로 읽힌 천 단위 구분 기호와 ₩→w 오독을 되돌린다."""
    t = re.sub(r"(?<![A-Za-z])[wW](?=\s?\d)", "₩", text)

    def f(m):
        return re.sub(r"\s*[.,]\s*", ",", m[0])

    t = re.sub(r"(?<![\d.,])\d{1,3}(?:\s?[.,]\s?\d{3}){2,}(?![\d])", f, t)
    return re.sub(r"(?<![\d.,])\d{1,3}\s?[.,]\s?\d{3}(?=\s*원)", f, t)


def parse_amount(text):
    """{'value', 'mismatch'}: 한글 금액과 숫자 금액이 함께 있으면 서로 비교한다."""
    text = fix_separators(text)
    han = None
    m = HAN_AMOUNT.search(text)
    if m:
        han = korean_number(m[1])
    num = None
    t = re.sub(r"(?<=\d)[ ]*,[ ]*(?=\d)", ",", text)
    for m in AMOUNT.finditer(t):
        unit = m[2] or re.search(r"[₩￦\\]\s*$", t[: m.start(1)]) or re.search(r"만|억", m[1])
        tail = t[m.end() : m.end() + 1]
        if not unit and not re.fullmatch(r"\d{1,3}(,\d{3})+", m[1].strip()):
            continue
        if tail and tail in "%일월년개":
            continue
        if "," in m[1] and not re.fullmatch(r"\d{1,3}(,\d{3})*(\s*(억|천?\s*만).*)?", m[1].strip()):
            continue  # 자릿수 구분이 어긋난 숫자는 확정하지 않는다
        num = _mixed(m[1])
        if num is not None:
            break
    v = num if num is not None else han
    return {"value": v, "mismatch": han is not None and num is not None and han != num}


DATE = re.compile(
    r"(?:(\d{4})\s*[년.\-/]|(?<!\d)['’]?(\d{2})\s*년)\s*(\d{1,2})\s*[월.\-/]\s*(\d{1,2})\s*[일.]?"
)  # 두 자리 해는 '26년'처럼 '년'이 붙은 때만 읽는다


def parse_date(text):
    m = DATE.search(text)
    if not m:
        return None
    try:
        return dt.date(int(m[1] or f"20{m[2]}"), int(m[3]), int(m[4])).isoformat()
    except ValueError:
        return None


def parse_percent(text):
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|퍼센트|프로)", text)
    if m:
        try:
            return float(Decimal(m[1]))
        except InvalidOperation:
            return None
    m = re.search(r"(\d+)\s*분의\s*(\d+(?:\.\d+)?)", text)
    return float(Decimal(m[2]) / Decimal(m[1]) * 100) if m and int(m[1]) else None


CLOCK = re.compile(r"(\d{1,2})\s*(?:시|:)\s*(?:(\d{2})\s*분?)?\s*(?:부터|에서|~|-|–)\s*(\d{1,2})\s*(?:시|:)\s*(?:(\d{2})\s*분?)?")


def parse_minutes(text):
    """'1시간 30분' 또는 '12시 00분 ~ 13시 00분' → 분."""
    if CLOCK.search(text):
        return parse_hours(text)
    m = re.search(r"(?:(\d+)\s*시간)?\s*(?:(\d+)\s*분)?", re.sub(r"^\D+", "", text))
    return int(m[1] or 0) * 60 + int(m[2] or 0) if m and any(m.groups()) else None


def parse_hours(text):
    """'09시 00분부터 18시 00분까지' → 540(분). 자정을 넘기면 다음 날로 계산한다."""
    ts = re.findall(r"(\d{1,2})\s*(?:시|:)\s*(\d{2})?", text)
    if len(ts) < 2:
        return None
    a, b = (int(h) * 60 + int(m or 0) for h, m in ts[:2])
    if max(a, b) > 24 * 60:
        return None
    return (b - a) % (24 * 60) or None


AMOUNT_KEYS = {"DEPOSIT", "RENT", "MGMT", "TOTAL", "DOWN", "MIDDLE", "BALANCE", "PRINCIPAL", "WAGE"}
DATE_KEYS = {"START", "END", "DATE", "HANDOVER"}


def normalize(key, raw):
    if key in AMOUNT_KEYS:
        return parse_amount(raw)["value"]
    if key in DATE_KEYS:
        return parse_date(raw)
    if key in ("RATE", "PENALTY"):
        return parse_percent(raw)
    if key == "HOURS":
        return parse_hours(raw)
    if key == "BREAK":
        return parse_minutes(raw)
    return re.sub(r"\s+", " ", raw).strip() or None


_KN = "[일이삼사오육륙칠팔구십백천만억조]"
_NUM = r"\d(?:[\d,.]|\s(?=[,.]\s?\d)|(?<=[,.])\s(?=\d))*(?:\s*억(?:\s*\d[\d,]*\s*천?\s*만)?|\s*천?\s*만)?"
_HAN = rf"{_KN}(?:\s?{_KN})+\s*원\s*정?"
_DIGIT = rf"(?:[₩￦\\]\s*{_NUM}(?:\s*원\s*정?)?|{_NUM}\s*원\s*정?|\d{{1,3}}(?:,\d{{3}})+)"
MONEY = re.compile(
    rf"(?<![\d,.])(?:(?<![가-힣])금\s*)?(?:{_HAN}(?:\s*\(\s*(?:금\s*)?{_DIGIT}\s*\))?|{_DIGIT}(?:\s*\(\s*(?:금\s*)?{_HAN}\s*\))?)"
)
SPAN = re.compile(CLOCK.pattern + r"|\d+\s*시간(?:\s*\d+\s*분)?|\d+\s*분")
DUE = re.compile(
    r"(?:매월|매달|매주|익월|다음\s?달)\s*(?:\d{1,2}\s*일|말일|[월화수목금토일]요일)|(?:[가-힣]+\s*){1,3}(?:후|날부터|다음\s*날부터)\s*\d+\s*(?:영업)?일\s*(?:이내|안|내)?"
)


def whole(key, text, a, b):
    """모델이 찍은 구간을 온전한 금액·날짜 표현으로 넓힌다. '4,900,000원'의 '900,000'만 값으로 쓰는 일을 막는다.

    → (시작, 끝, 온전한 표현인지). 겹치는 표현이 없으면 원래 구간을 그대로 돌려준다."""
    rx = MONEY if key in AMOUNT_KEYS else DATE if key in DATE_KEYS else DUE if key == "DUE" else SPAN if key == "BREAK" else None
    if rx is None:
        return a, b, True
    m = max(rx.finditer(text), key=lambda m: min(b, m.end()) - max(a, m.start()), default=None)
    if m and min(b, m.end()) > max(a, m.start()):
        return m.start(), m.end(), True
    return a, b, key == "DUE"
