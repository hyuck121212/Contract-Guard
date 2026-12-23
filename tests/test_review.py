import pytest
from contract_guard import knowledge as K
from contract_guard import review as R


def f(k, v, raw=None, **x):
    return {"key": k, "value": v, "raw": raw or str(v), "page": 1, "boxes": [], **x}


def ids(t, fs, seg=()):
    return {x["id"]: x for x in R.Review(t, fs, list(seg)).run()}


def test_every_citation_exists_in_db():
    refs = (
        [r for c in R.C.values() for r in c[4]]
        + [r for v in R.CHECK.values() for _, _, rs in v for r in rs]
        + [r for v in R.MISSING_SRC.values() for r in v]
    )
    for law, no in set(refs):
        a = K.article(law, no)
        assert a["quote"] and a["effective_from"] <= K.meta()["as_of"] and a["url"].startswith("https://www.law.go.kr/")
    with pytest.raises(KeyError):
        K.article("민법", "9999")


def test_no_future_or_repealed_law():
    assert all(s["effective_from"] <= K.meta()["as_of"] for s in K.sources() if s["effective_from"])
    assert K.article("근로기준법", "54")["effective_from"] > "2020" and K.article("이자제한법", "2")["effective_from"] > "2020"


def test_sum_and_dates():
    r = ids("lease", [f("DEPOSIT", 50_000_000), f("DOWN", 5_000_000), f("BALANCE", 40_000_000)])
    assert r["sum-mismatch"]["severity"] == "high" and "5,000,000원" in r["sum-mismatch"]["explanation"]
    assert "sum-ok" in ids(
        "lease", [f("DEPOSIT", 50_000_000), f("DOWN", 5_000_000), f("MIDDLE", 5_000_000), f("BALANCE", 40_000_000)]
    )
    assert "date-order" in ids("labor", [f("START", "2026-05-01"), f("END", "2026-04-01")])


def test_minimum_wage_uses_contract_year():
    assert "wage-ok" in ids("labor", [f("WAGE", 10_320, "시급 10,320원"), f("START", "2026-03-01")])
    assert "wage-min" in ids("labor", [f("WAGE", 10_320, "시급 10,320원"), f("START", "2027-03-01")])
    assert "wage-unknown" in ids("labor", [f("WAGE", 10_320, "시급 10,320원"), f("START", "2031-03-01")])


def test_break_and_rate():
    assert "break-short" in ids("labor", [f("HOURS", 540), f("BREAK", 30)]) and "break-short" not in ids(
        "labor", [f("HOURS", 540), f("BREAK", 60)]
    )
    assert (
        "rate-high" in ids("loan", [f("RATE", 24, "연 24%")])
        and "rate-high" in ids("loan", [f("RATE", 2, "월 2%")])
        and "rate-ok" in ids("loan", [f("RATE", 12, "연 12%")])
    )


def test_no_verdict_words():
    seg = [{"id": i, "attention": k, "text": "x", "page": 1, "boxes": [], "line_ids": []} for i, k in enumerate(R.C)]
    for t in R.TYPES:
        for x in R.Review(t, [f("RATE", 30, "연 30%")], seg).run():
            assert x["legal_conclusion"] is None and x["status"] in {
                "needs_confirmation",
                "missing",
                "external_required",
                "consistent",
                "not_applicable",
            }
            s = x["title"] + x["explanation"] + x["next_step"]
            assert not any(w in s for w in ("사기입니다", "불법입니다", "무효입니다", "안전합니다", "적법합니다", "사기 확률")), s


def test_type_specific_rules_do_not_leak():
    assert not {"wage-min", "break-short"} & set(
        ids("lease", [f("WAGE", 5000, "시급 5,000원"), f("HOURS", 540), f("BREAK", 0), f("START", "2026-01-01")])
    )


def test_rules_read_direction():
    """낱말이 같아도 약한 쪽을 보호하는 문장은 표시하지 않고, 위험한 문장은 그대로 표시한다."""
    from contract_guard.attention import rule_attention as f

    for risky, safe in [
        ("임차인은 전입신고를 하지 않기로 한다.", "임대인은 임차인의 전입신고를 막지 않는다."),
        ("회사는 언제든지 근로자를 해고할 수 있다.", "회사는 언제든지 근로자를 해고할 수 없다."),
        ("파손된 물건값은 급여에서 공제한다.", "회사는 물건이 파손돼도 급여에서 공제하지 않는다."),
        ("야근에 대해서는 따로 지급하지 않는다. 연장근로는 무급이다.", "연장수당은 기본급에 포함하지 않고 따로 지급한다."),
        ("결제 후에는 환불이 불가합니다.", "회사는 환불을 거부하지 않는다."),
    ]:
        assert f(risky) != "none", risky
        assert f(safe) == "none", safe
