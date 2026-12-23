"""공식 표준계약서·표준약관 수집: 공정거래위원회, 문화체육관광부(공공누리 1유형만), 고용노동부, 법무부.

이미 받은 파일은 다시 받지 않는다. 기관별로 나눠 실행할 수 있다: --only ftc_terms
"""

import argparse
import datetime as dt
import hashlib
import html
import http.cookiejar
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/raw/forms"
REG = ROOT / "data/registry/forms"
UA = {"User-Agent": "Mozilla/5.0 (contract-guard dataset collector)"}
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def get(url, referer=None, tries=3):
    for i in range(tries):
        try:
            h = dict(UA, **({"Referer": referer} if referer else {}))
            return opener.open(urllib.request.Request(url, headers=h), timeout=40).read()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def kind(b):
    if b[:4] == b"\xd0\xcf\x11\xe0":
        return "hwp"
    if b[:4] == b"%PDF":
        return "pdf"
    if b[:2] == b"PK":
        return "hwpx" if b"hwp" in b[:200] else "zip"
    return None


def save(group, sid, title, url, page, lic, published, note="", referer=None):
    d = OUT / group
    d.mkdir(parents=True, exist_ok=True)
    old = [p for p in d.glob(sid + ".*")]
    b = old[0].read_bytes() if old else get(url, referer)
    k = kind(b)
    if not k:
        return {"source_id": sid, "title": title, "origin_url": page, "access_status": "rejected_not_a_document"}
    f = d / f"{sid}.{k}"
    f.write_bytes(b)
    open_ok = lic["open"]
    return {
        "source_id": sid,
        "title": title,
        "provider": lic["provider"],
        "origin_url": page,
        "download_url": url,
        "file": f"{group}/{f.name}",
        "format": k,
        "bytes": len(b),
        "sha256": hashlib.sha256(b).hexdigest(),
        "published_at": published,
        "retrieved_at": dt.date.today().isoformat(),
        "jurisdiction": "KR",
        "license": lic["name"],
        "train_allowed": open_ok,
        "redistribute_allowed": open_ok,
        "weights_allowed": open_ok,
        "access_status": "fetched",
        "notes": note,
    }


def ftc(bord, key, group, limit):
    lic = {
        "provider": "공정거래위원회",
        "open": True,
        "name": "게시판 고지: 표준계약서 서식은 저작권법 제24조의2에 따라 자유롭게 이용 가능",
    }
    base = "https://www.ftc.go.kr/www/"
    rows = []
    for page in (1, 2):
        t = get(f"{base}selectBbsNttList.do?bordCd={bord}&key={key}&pageUnit=50&pageIndex={page}").decode("utf8", "ignore")
        for tr in re.findall(r"<tr>(.*?)</tr>", t, re.S):
            a = re.search(r'href="\./(selectBbsNttView\.do[^"]*nttSn=(\d+))"[^>]*>(.*?)</a>', tr, re.S)
            d = re.search(r'href="\./(downloadBbsFile\w*\.do\?atchmnflNo=\d+)"', tr)
            if a and d:
                title = html.unescape(re.sub(r"<[^>]+>|\s+", " ", a[3])).strip()
                day = re.search(r"\d{4}-\d\d-\d\d", tr)
                rows.append(
                    (
                        f"ftc-{bord}-{a[2]}",
                        re.sub(r"\s+", " ", title),
                        base + d[1],
                        f"{base}selectBbsNttView.do?key={key}&bordCd={bord}&nttSn={a[2]}",
                        day[0] if day else None,
                    )
                )
    rows = list({r[0]: r for r in rows}.values())[:limit]
    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(lambda r: save(group, r[0], r[1], r[2], r[3], lic, r[4]), rows))


def mcst():
    out = []
    base = "https://www.mcst.go.kr/site/s_data/generalData/"

    def one(seq):
        page = f"{base}dataView.jsp?pMenuCD=0405050000&pSeq={seq}"
        t = get(page).decode("utf8", "ignore")
        title = re.search(r"<title>(.*?)</title>", t, re.S)
        title = html.unescape(re.sub(r"\s+", " ", title[1])).strip() if title else str(seq)
        lic = re.search(r"공공누리 (\d)유형[^<\"]*", t)
        res = []
        for i, m in enumerate(re.finditer(r"file_download\('([^']+)', *'([^']+)', *'(\d+)'\)", t)):
            name = urllib.parse.unquote_plus(m[1])
            if not re.search(r"\.(hwpx?|pdf)$", name, re.I):
                continue
            sid = f"mcst-{seq}-{i}"
            rec = {"source_id": sid, "title": name, "provider": "문화체육관광부", "origin_url": page}
            if not lic or lic[1] != "1":
                res.append(dict(rec, access_status="excluded_license", license=lic[0] if lic else "unknown", train_allowed=False))
                continue
            url = "https://www.mcst.go.kr/servlets/eduport/front/upload/UplDownloadFile?" + urllib.parse.urlencode(
                {"pFileName": name, "pRealName": m[2], "pPath": m[3]}
            )
            try:
                res.append(
                    save(
                        "mcst",
                        sid,
                        name,
                        url,
                        page,
                        {"provider": "문화체육관광부", "open": True, "name": lic[0]},
                        None,
                        title,
                        page,
                    )
                )
            except Exception as e:
                res.append(dict(rec, access_status=f"failed: {e}"))
        return res

    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(one, range(8, 63)):
            out += r
    return out


def ministries():
    moel = "https://www.moel.go.kr"
    L = {"provider": "고용노동부", "open": "unknown", "name": "게시물에 공공누리 표시 없음 (원문 재배포하지 않음)"}
    J = {"provider": "법무부", "open": True, "name": "공공누리 1유형(출처표시)"}
    v = moel + "/policy/policydata/view.do?bbs_seq=20250300356"
    w = moel + "/policy/policydata/view.do?bbs_seq=20190700008"
    m = "https://www.moj.go.kr/moj/314/subview.do"
    get(m)
    return [
        save(
            "moel",
            "moel-2025-labor",
            "개정 표준근로계약서(2025년)",
            moel + "/common/downloadFile.do?file_seq=20250800411&bbs_seq=20250300356&bbs_id=29&file_ext=hwp",
            v,
            L,
            "2025-08",
            referer=v,
        ),
        save(
            "moel",
            "moel-2019-labor",
            "표준 근로계약서 7종(2019.6월)",
            moel + "/common/downloadFile.do?file_seq=20190700012&bbs_seq=20190700008&bbs_id=29&file_ext=hwp",
            w,
            L,
            "2019-06",
            "구버전: 비교용",
            referer=w,
        ),
        save(
            "moj",
            "moj-lease-pdf",
            "주택임대차 표준계약서(원본게시용)",
            "https://www.moj.go.kr/sites/moj/download/20231006_01.pdf",
            m,
            J,
            "2023-10-06",
            referer=m,
        ),
        save(
            "moj",
            "moj-lease-hwp",
            "주택임대차 표준계약서(사용용)",
            "https://www.moj.go.kr/sites/moj/download/20231006_02.hwp",
            m,
            J,
            "2023-10-06",
            referer=m,
        ),
    ]


JOBS = {
    "ftc_terms": lambda: ftc(201, 202, "ftc_terms", 99),
    "ftc_subcontract": lambda: ftc(202, 203, "ftc_subcontract", 70),
    "mcst": mcst,
    "ministries": ministries,
}
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=JOBS)
    a = ap.parse_args()
    REG.mkdir(parents=True, exist_ok=True)
    for k in [a.only] if a.only else JOBS:
        t0 = time.time()
        rows = JOBS[k]()
        (REG / f"{k}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf8")
        st = {}
        for r in rows:
            s = r["access_status"].split(":")[0]
            st[s] = st.get(s, 0) + 1
        print(k, len(rows), st, f"{time.time() - t0:.0f}s")
