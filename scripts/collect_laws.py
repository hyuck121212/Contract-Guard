"""legalize-kr(국가법령정보센터 원문의 Git 미러)에서 '오늘 시행 중인' 법령 버전을 골라 내려받는다.

같은 경로에 폐지본이 섞여 있거나 HEAD가 아직 시행되지 않은 개정본인 경우가 있어,
시행일자 <= 기준일인 가장 최근 커밋을 찾아 커밋 해시로 고정한다.
"""

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/raw/laws"
CACHE = ROOT / "data/cache/laws"
REPO = "legalize-kr/legalize-kr"
LAWS = """민법/법률
주택임대차보호법/법률
주택임대차보호법/시행령
상가건물임대차보호법/법률
공인중개사법/법률
부동산거래신고등에관한법률/법률
근로기준법/법률(법률)
근로기준법/시행령
최저임금법/법률
최저임금법/시행령
기간제및단시간근로자보호등에관한법률/법률
근로자퇴직급여보장법/법률
하도급거래공정화에관한법률/법률
저작권법/법률
약관의규제에관한법률/법률
전자상거래등에서의소비자보호에관한법률/법률
전자상거래등에서의소비자보호에관한법률/시행령
방문판매등에관한법률/법률
할부거래에관한법률/법률
소비자기본법/법률
이자제한법/법률(법률)
이자제한법제2조제1항의최고이자율에관한규정/대통령령
대부업등의등록및금융이용자보호에관한법률/법률
보증인보호를위한특별법/법률
전자서명법/법률
개인정보보호법/법률
예술인복지법/법률""".split("\n")


def api(path):
    for wait in (1, 3, 6, None):
        r = subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf8", timeout=40)
        if not r.returncode:
            return json.loads(r.stdout)
        if wait is None or "HTTP 5" not in r.stderr:
            raise RuntimeError(path + ": " + r.stderr.strip())
        time.sleep(wait)


def raw(ref, path):
    u = f"https://raw.githubusercontent.com/{REPO}/{ref}/{urllib.parse.quote(path)}"
    return u, urllib.request.urlopen(u, timeout=40).read()


def meta(b):
    head = b.decode("utf8").split("---")[1]
    g = lambda k: (re.search(rf"^{k}:\s*'?\"?([^'\"\n]+)", head, re.M) or [None, ""])[1].strip()
    return {k: g(k) for k in ("제목", "법령MST", "법령ID", "법령구분", "공포일자", "공포번호", "시행일자", "상태", "출처")}


def fetch(name, today, head):
    """HEAD 버전이 시행 중이면 그대로, 미시행본이면 그때만 (느린) 경로 이력을 조회한다. 법령별로 캐시한다."""
    path = f"kr/{name}.md"
    cache = CACHE / (name.replace("/", "_") + ".json")
    f = OUT / (name.replace("/", "_").replace("(법률)", "") + ".md")
    if cache.exists() and f.exists():
        r = json.loads(cache.read_text(encoding="utf8"))
        if r["as_of"] == today and hashlib.sha256(f.read_bytes()).hexdigest() == r["sha256"]:
            return r
    skipped = []

    def candidates():
        yield head
        for c in api(f"repos/{REPO}/commits?path={urllib.parse.quote(path)}&per_page=6"):
            yield c["sha"]

    for sha in candidates():
        url, body = raw(sha, path)
        m = meta(body)
        if m["시행일자"] > today:
            skipped.append(m["시행일자"])
            continue
        f.write_bytes(body)
        r = {
            "source_id": "law-" + m["법령ID"],
            "file": f.name,
            "title": m["제목"],
            "commit": sha,
            "snapshot_url": url,
            "origin_url": m["출처"],
            "mst": m["법령MST"],
            "kind": m["법령구분"],
            "published_at": m["공포일자"],
            "promulgation_no": m["공포번호"],
            "effective_from": m["시행일자"],
            "future_versions_skipped": sorted(set(skipped)),
            "sha256": hashlib.sha256(body).hexdigest(),
            "retrieved_at": today,
            "as_of": today,
            "license": "저작권법 제7조(보호받지 못하는 저작물: 법령)",
            "jurisdiction": "KR",
        }
        cache.write_text(json.dumps(r, ensure_ascii=False), encoding="utf8")
        return r
    raise RuntimeError("no version in force: " + name)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of", default=dt.date.today().isoformat())
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    head = api(f"repos/{REPO}/commits/main")["sha"]
    rows, bad = [], []
    with ThreadPoolExecutor(6) as ex:
        for name, fu in [(n, ex.submit(fetch, n, a.as_of, head)) for n in LAWS]:
            try:
                rows.append(fu.result())
            except Exception as e:
                bad.append((name, str(e)[-60:]))
    (ROOT / "data/registry/laws.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf8")
    for r in rows:
        s = r["future_versions_skipped"]
        print(r["effective_from"], r["kind"], r["title"], "| 미시행본 제외: " + ",".join(s) if s else "")
    print(len(rows), "ok;", "실패:", bad)
