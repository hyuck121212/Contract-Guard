"""공식 근거 데이터베이스: 법령 조문·고시·양식 메타데이터를 SQLite로 만들고 BM25로 검색한다.

사용자 문서는 이 DB에 저장하지 않는다. 조문은 '기준일에 시행 중인' 버전만 적재한다.
"""

import json
import math
import re
import sqlite3
import urllib.parse
from collections import Counter
from functools import lru_cache

from .config import KNOWLEDGE_DB, ROOT

MW = "https://www.minimumwage.go.kr/minWage/policy/decisionMain.do"
# 최저임금위원회 '연도별 최저임금 결정현황' 표에서 2026-12-23에 확인한 시간급(원)
NOTICES = [
    {
        "id": f"minwage-{y}",
        "title": f"{y}년 적용 최저임금",
        "value": v,
        "from": f"{y}-01-01",
        "to": f"{y}-12-31",
        "url": MW,
        "text": f"{y}년 적용 최저임금은 시간급 {v:,}원입니다.",
    }
    for y, v in {2023: 9620, 2024: 9860, 2025: 10030, 2026: 10320, 2027: 10700}.items()
]
SCHEMA = """
CREATE TABLE source(id TEXT PRIMARY KEY,title TEXT,provider TEXT,url TEXT,kind TEXT,license TEXT,published_at TEXT,effective_from TEXT,effective_to TEXT,retrieved_at TEXT,sha256 TEXT,train_allowed TEXT,redistribute_allowed TEXT,status TEXT,snapshot TEXT);
CREATE TABLE article(id INTEGER PRIMARY KEY,source_id TEXT REFERENCES source(id),law TEXT,no TEXT,title TEXT,text TEXT,url TEXT,UNIQUE(law,no));
CREATE TABLE notice(id TEXT PRIMARY KEY,title TEXT,value INTEGER,effective_from TEXT,effective_to TEXT,url TEXT,text TEXT);
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
"""


def parse_law(md):
    body = md.split("---", 2)[2].split("\n## 부칙")[0]
    if not re.search(r"^#{4,6}\s*제\d+조", body, re.M):  # 조 번호가 없는 짧은 규정은 '본문'으로 저장한다
        t = re.sub(r"<개정[^>]*>", "", re.sub(r"^#.*$", "", body, flags=re.M)).strip()
        if t:
            yield "본문", "", t
    for m in re.finditer(r"^#{4,6}\s*제(\d+)조(?:의(\d+))?\s*(?:\(([^\n]*)\))?[^\n]*\n(.*?)(?=^#{1,6}\s|\Z)", body, re.M | re.S):
        t = re.sub(r"\*\*|\\", "", m[4])
        t = re.sub(r"<(개정|신설|본조신설|전문개정)[^>]*>|\[(본조신설|전문개정|제목개정)[^\]]*\]", "", t)
        t = "\n".join(x.strip() for x in t.split("\n") if x.strip())
        if t:
            yield m[1] + (f"의{m[2]}" if m[2] else ""), (m[3] or "").strip(), t


def build():
    KNOWLEDGE_DB.parent.mkdir(parents=True, exist_ok=True)
    tmp = KNOWLEDGE_DB.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    c = sqlite3.connect(tmp)
    c.executescript(SCHEMA)
    laws = json.loads((ROOT / "data/registry/laws.json").read_text(encoding="utf8"))
    n = 0
    for l in laws:
        c.execute(
            "INSERT INTO source VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                l["source_id"],
                l["title"],
                "국가법령정보센터(법제처)",
                l["origin_url"],
                l["kind"],
                l["license"],
                l["published_at"],
                l["effective_from"],
                None,
                l["retrieved_at"],
                l["sha256"],
                "true",
                "true",
                "fetched",
                l["snapshot_url"],
            ),
        )
        for no, title, text in parse_law((ROOT / "data/raw/laws" / l["file"]).read_text(encoding="utf8")):
            url = (
                "https://www.law.go.kr/법령/"
                + urllib.parse.quote(l["title"].replace(" ", ""))
                + "/"
                + (
                    urllib.parse.quote(f"제{no.split('의')[0]}조" + (f"의{no.split('의')[1]}" if "의" in no else ""))
                    if no != "본문"
                    else ""
                )
            )
            n += c.execute(
                "INSERT OR IGNORE INTO article(source_id,law,no,title,text,url) VALUES(?,?,?,?,?,?)",
                (l["source_id"], l["title"], no, title, text, url),
            ).rowcount
    for f in sorted((ROOT / "data/registry/forms").glob("*.json")):
        for r in json.loads(f.read_text(encoding="utf8")):
            c.execute(
                "INSERT OR IGNORE INTO source VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    r["source_id"],
                    r["title"],
                    r.get("provider"),
                    r["origin_url"],
                    "form",
                    r.get("license", "unknown"),
                    r.get("published_at"),
                    None,
                    None,
                    r.get("retrieved_at"),
                    r.get("sha256"),
                    str(r.get("train_allowed", "unknown")).lower(),
                    str(r.get("redistribute_allowed", "unknown")).lower(),
                    r["access_status"],
                    None,
                ),
            )
    for x in NOTICES:
        c.execute(
            "INSERT INTO notice VALUES(?,?,?,?,?,?,?)", (x["id"], x["title"], x["value"], x["from"], x["to"], x["url"], x["text"])
        )
    c.execute("INSERT INTO meta VALUES('as_of',?)", (laws[0]["as_of"],))
    c.commit()
    c.close()
    tmp.replace(KNOWLEDGE_DB)
    return {"laws": len(laws), "articles": n}


def _con():
    c = sqlite3.connect(f"file:{KNOWLEDGE_DB.as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


@lru_cache(maxsize=1)
def meta():
    with _con() as c:
        return {
            "as_of": c.execute("SELECT value FROM meta WHERE key='as_of'").fetchone()[0],
            "laws": c.execute("SELECT count(*) FROM source WHERE kind!='form'").fetchone()[0],
            "articles": c.execute("SELECT count(*) FROM article").fetchone()[0],
            "forms": c.execute("SELECT count(*) FROM source WHERE kind='form' AND status='fetched'").fetchone()[0],
        }


@lru_cache(maxsize=512)
def article(law, no, max_chars=420):
    """근거 카드. 없는 조문이면 KeyError — 존재하지 않는 근거를 인용할 수 없게 한다."""
    with _con() as c:
        r = c.execute(
            "SELECT a.*,s.effective_from,s.retrieved_at FROM article a JOIN source s ON s.id=a.source_id WHERE a.law=? AND a.no=?",
            (law, no),
        ).fetchone()
    if not r:
        raise KeyError(f"{law} 제{no}조")
    label = "본문" if no == "본문" else "제" + (f"{no.split('의')[0]}조의{no.split('의')[1]}" if "의" in no else f"{no}조")
    return {
        "law": law,
        "article": label,
        "title": r["title"],
        "quote": r["text"][:max_chars] + ("…" if len(r["text"]) > max_chars else ""),
        "effective_from": r["effective_from"],
        "checked_at": r["retrieved_at"],
        "url": r["url"],
    }


def minimum_wage(day):
    with _con() as c:
        r = c.execute(
            "SELECT * FROM notice WHERE id LIKE 'minwage%' AND effective_from<=? AND effective_to>=?", (day, day)
        ).fetchone()
    return dict(r) if r else None


def sources():
    with _con() as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT id,title,provider,url,kind,license,published_at,effective_from,retrieved_at,train_allowed,redistribute_allowed,status FROM source ORDER BY kind='form',title"
            )
        ]


STOP = {"경우", "있다", "한다", "하는", "때에", "대한", "관한", "또는", "그리고", "수", "것", "등"}


def tokens(s):
    """형태소 분석기 없이 어절과 문자 2-gram을 함께 쓴다(조사 변화에 강함)."""
    out = []
    for w in re.findall(r"[가-힣]+|[A-Za-z]+|\d+", s.lower()):
        if w in STOP:
            continue
        if re.match(r"[가-힣]", w):
            out += [w[i : i + 2] for i in range(len(w) - 1)] or [w]
        else:
            out.append(w)
    return out


class BM25:
    def __init__(self, docs, k1=1.4, b=0.6):
        self.tf = [Counter(tokens(d)) for d in docs]
        self.len = [sum(t.values()) for t in self.tf]
        self.avg = sum(self.len) / max(1, len(docs))
        self.k1, self.b = k1, b
        self.inv = {}
        for i, t in enumerate(self.tf):
            for w in t:
                self.inv.setdefault(w, []).append(i)
        self.idf = {w: math.log(1 + (len(docs) - len(p) + 0.5) / (len(p) + 0.5)) for w, p in self.inv.items()}

    def search(self, q, k=5):
        s = Counter()
        for w in set(tokens(q)):
            for i in self.inv.get(w, ()):
                f = self.tf[i][w]
                s[i] += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        return s.most_common(k)


LAWS_BY_TYPE = {
    "lease": ["주택임대차보호법", "주택임대차보호법 시행령", "부동산 거래신고 등에 관한 법률", "공인중개사법", "민법"],
    "sale": ["민법", "부동산 거래신고 등에 관한 법률", "공인중개사법"],
    "labor": [
        "근로기준법",
        "근로기준법 시행령",
        "최저임금법",
        "최저임금법 시행령",
        "기간제 및 단시간근로자 보호 등에 관한 법률",
        "근로자퇴직급여 보장법",
    ],
    "service": ["하도급거래 공정화에 관한 법률", "저작권법", "예술인 복지법", "민법"],
    "consumer": [
        "전자상거래 등에서의 소비자보호에 관한 법률",
        "약관의 규제에 관한 법률",
        "방문판매 등에 관한 법률",
        "할부거래에 관한 법률",
        "소비자기본법",
        "전자상거래 등에서의 소비자보호에 관한 법률 시행령",
    ],
    "goods": ["민법", "전자상거래 등에서의 소비자보호에 관한 법률"],
    "loan": [
        "이자제한법",
        "이자제한법 제2조제1항의 최고이자율에 관한 규정",
        "보증인 보호를 위한 특별법",
        "대부업 등의 등록 및 금융이용자 보호에 관한 법률",
        "민법",
    ],
    "other": ["민법", "약관의 규제에 관한 법률"],
}


@lru_cache(maxsize=16)
def _index(dtype):
    with _con() as c:
        q = LAWS_BY_TYPE.get(dtype) or LAWS_BY_TYPE["other"]
        rows = [
            (r["law"], r["no"], r["title"], r["text"])
            for r in c.execute(f"SELECT law,no,title,text FROM article WHERE law IN ({','.join('?' * len(q))})", q)
        ]
    # 민법은 계약·채권 중심(제103~166조, 제373~766조)만 검색 대상으로 한다
    rows = [r for r in rows if r[0] != "민법" or 103 <= int(r[1].split("의")[0]) <= 166 or 373 <= int(r[1].split("의")[0]) <= 766]
    return rows, BM25([f"{t} {t} {t} {x[:900]}" for _, _, t, x in rows])


# 일상어 → 법령 용어. 질문에 일상어가 있으면 법령 용어를 덧붙여 찾는다
LEGAL = [
    (r"집주인|건물주", "임대인"),
    (r"세입자", "임차인"),
    (r"월세|임대료", "차임"),
    (r"올리|올릴|인상", "증액 증감청구"),
    (r"수리|고장|고치|고친", "수선 상환청구 비용 사용 수익"),
    (r"전입신고", "주민등록 대항력"),
    (r"확정일자|먼저 돌려|우선", "우선변제 보증금의 회수"),
    (r"환불|돌려받|돌려주", "환급 반환 상환"),
    (r"밀리|밀린|연체", "연체 지체"),
    (r"그만두|퇴사", "퇴직"),
    (r"짤|잘리|해고", "해고 해고의 예고"),
    (r"월급|급여|시급", "임금"),
    (r"공제|깎", "임금 지급 전액 공제"),
    (r"야근|야간|연장", "연장 야간 휴일 근로 가산"),
    (r"쉬는 시간|휴게", "휴게시간 휴게"),
    (r"쉬는 날|주휴", "휴일 유급휴일"),
    (r"며칠|언제까지|기한|기간", "이내 기간"),
    (r"중간에|중도|그만", "해지"),
    (r"온라인|인터넷", "통신판매 청약철회"),
    (r"책임지지|책임을 지지", "면책"),
    (r"소송|법원", "소송 제기 관할"),
    (r"일방적|마음대로", "상당한 이유 없이 일방적"),
    (r"빌린|빌려", "소비대차 차주 대주"),
    (r"갚", "반환시기 변제"),
    (r"보증인|연대보증", "보증채무"),
    (r"선이자|떼고|떼면", "사전공제 선이자"),
    (r"외주|프리랜서", "도급 수급인"),
    (r"저작권", "저작재산권 양도"),
    (r"하자|고장 난|불량", "하자 담보책임"),
]


def expand(q):
    return q + " " + " ".join(b for a, b in LEGAL if re.search(a, q))


def search(q, dtype, k=5):
    rows, ix = _index(dtype)
    q = expand(q)
    return [(rows[i][0], rows[i][1], s) for i, s in ix.search(q, k)]


if __name__ == "__main__":
    print(build())
    print(meta())
