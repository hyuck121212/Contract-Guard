"""공정거래위원회 보도자료 가운데 불공정약관 시정 자료를 모은다(공공누리 제1유형).

보도자료에는 시정하기 전과 후의 약관 조항이 표로 실려 있다. 글자를 뽑아 쓰는 데 필요한 첨부 문서 하나만 받는다.
이미 받은 파일은 다시 받지 않는다. 원본은 data/raw/ftc_press, 목록은 data/registry/press.json

python scripts/collect_press.py [--pages 40]
"""

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from collect_forms import ROOT, get, kind

OUT = ROOT / "data/raw/ftc_press"
REG = ROOT / "data/registry/press.json"
BASE = "https://www.ftc.go.kr/www/"
VIEW = BASE + "selectBbsNttView.do?bordCd=3&key=12&nttSn="
WANT = re.compile(r"약관")
SKIP = re.compile(r"표준약관|설명회|연수|간담회|업무협약|MOU")
clean = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()  # noqa: E731


def listing(page):
    q = f"selectBbsNttList.do?bordCd=3&key=12&searchCnd=all&searchKrwd=%EC%95%BD%EA%B4%80&pageUnit=50&pageIndex={page}"
    t = get(BASE + q).decode("utf8", "ignore")
    time.sleep(0.3)
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", t, re.S):
        a = re.search(r"nttSn=(\d+)[^>]*>(.*?)</a>", tr, re.S)
        d = re.search(r"\d{4}[-.]\d\d[-.]\d\d", tr)
        if a:
            out.append((a[1], re.sub(r"\s*New -->$", "", clean(a[2])), d[0].replace(".", "-") if d else None))
    return out


def one(r):
    n, title, day = r
    rec = {
        "source_id": f"ftc-press-{n}",
        "title": title,
        "provider": "공정거래위원회",
        "origin_url": VIEW + n,
        "published_at": day,
    }
    try:
        t = get(VIEW + n).decode("utf8", "ignore")
        if "공공누리 제1유형" not in clean(t):
            return dict(rec, access_status="excluded_license")
        F = re.findall(r'downloadBbsFile\.do\?atchmnflNo=(\d+)"[^>]*>(.*?)</a>', t, re.S)
        F = [(i, clean(x)) for i, x in F]
        pick = next((f for e in ("hwpx", "hwp", "pdf") for f in F if re.search(rf"\.{e}\b", f[1], re.I)), None)
        if not pick:
            return dict(rec, access_status="no_document")
        old = list(OUT.glob(f"{n}.*"))
        b = old[0].read_bytes() if old else get(f"{BASE}downloadBbsFile.do?atchmnflNo={pick[0]}", VIEW + n)
        k = kind(b)
        if not k:
            return dict(rec, access_status="rejected_not_a_document")
        (OUT / f"{n}.{k}").write_bytes(b)
        time.sleep(0.3)
        return dict(
            rec,
            file=f"{n}.{k}",
            bytes=len(b),
            sha256=hashlib.sha256(b).hexdigest(),
            retrieved_at=dt.date.today().isoformat(),
            license="공공누리 제1유형(출처표시)",
            train_allowed=True,
            access_status="fetched",
        )
    except Exception as e:
        return dict(rec, access_status=f"failed: {e!r}"[:120])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=40)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rows, seen = [], set()
    for p in range(1, a.pages + 1):
        L = [r for r in listing(p) if r[0] not in seen]
        if not L:
            break
        seen |= {r[0] for r in L}
        rows += L
    take = [r for r in rows if WANT.search(r[1]) and not SKIP.search(r[1])]
    print("목록", len(rows), "약관", len(take), rows[-1] if rows else "", flush=True)
    with ThreadPoolExecutor(3) as ex:
        R = list(ex.map(one, take))
    R.sort(key=lambda r: int(r["source_id"].split("-")[-1]))
    REG.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf8")
    S = {}
    for r in R:
        S[r["access_status"][:40]] = S.get(r["access_status"][:40], 0) + 1
    print(S, sum(r.get("bytes", 0) for r in R) // 10**6, "MB")
