"""공정위 보도자료의 전·후 비교표에서 실제 약관 조항을 꺼낸다(공공누리 제1유형).

고치면서 사라진 문장(old), 새로 들어간 문장(new), 그대로 남은 문장(same)으로 나눈다. 정답 라벨은 여기서 붙이지 않는다.
결과: data/processed/press_pairs.jsonl. 한 줄에 {doc, day, title, reason, old, new, same}

python ml/datasets/press_pairs.py
"""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import hwp_text  # noqa: E402

RAW, OUT = ROOT / "data/raw/ftc_press", ROOT / "data/processed/press_pairs.jsonl"
key = lambda s: re.sub(r"\W", "", s)  # noqa: E731
OLD = re.compile(r"(?:시정|수정|변경|개정|자진시정)전|현행|종전|기존|심사대상")
NEW = re.compile(r"(?:시정|수정|변경|개정|자진시정)후|개정안|자진시정안|수정약관|시정내용")
ONLY = re.compile(r"^(?:주요)?(?:불공정)?약관조항(?:예시?)?$")
WHY = re.compile(r"사유|이유")
SENT = re.compile(r"(?<=[다요음함임])\s?[.。]\s*|\n+|(?=[①-⑳])|(?=\s\d{1,2}[.)]\s*[가-힣])|;\s*")
HEAD = re.compile(
    r"^\s*(?:제\s*\d+\s*조(?:의\s*\d+)?\s*(?:[\[(（【][^\])）】]{1,40}[\])）】])?|[①-⑳]|\(?\d{1,2}\s*[.)]|[가-하]\s*[.)]|[-·•∙※*ㅇ○□◦▪☞])\s*"
)
JUNK = re.compile(
    r"^(?:\(?(?:삭\s*제|신\s*설|좌\s*동|현행과\s*같음|생\s*략|동일|이하\s*생략|중략|해당\s*없음)\)?\W*)+$|^[\W\d]*$"
)


def sents(t):
    """칸 글을 문장으로. 줄바꿈이 문장 가운데 있으면 잇는다."""
    t = re.sub(r"[ \t\u00a0\u3000]+", " ", t.replace("\r", "\n"))
    out = []
    for x in SENT.split(t):
        x = (x or "").strip()
        while (m := HEAD.match(x)) and m.end():
            x = x[m.end() :].strip()
        x = re.sub(r"\s+", " ", x).strip(" .·…")
        if len(key(x)) >= 10 and not JUNK.match(x):
            out.append(x)
    return out


def split(old, new):
    A, B = sents(old), sents(new)
    ka, kb = [key(x) for x in A], [key(x) for x in B]
    same = [x for x, k in zip(A, ka) if any(fuzz.ratio(k, j) >= 97 for j in kb)]
    gone = [x for x, k in zip(A, ka) if not any(fuzz.ratio(k, j) >= 97 for j in kb)]
    come = [x for x, k in zip(B, kb) if not any(fuzz.ratio(k, j) >= 97 for j in ka)]
    return gone, come, same


def pairs(g):
    """표 하나에서 (전 글, 후 글, 사유)"""
    rows = defaultdict(dict)
    for (r, c), x in g.items():
        rows[r][c] = x
    head = None
    for r in sorted(rows):
        H = {c: key(x) for c, x in rows[r].items()}
        o = [c for c, x in H.items() if OLD.search(x) and len(x) < 26 and not NEW.search(x)]
        n = [c for c, x in H.items() if NEW.search(x) and len(x) < 26]
        s = [c for c, x in H.items() if ONLY.match(x)]
        w = [c for c, x in H.items() if WHY.search(x) and len(x) < 20]
        if o and n and o[0] != n[0]:
            head = o[0], n[0], w[0] if w else None
            continue
        if s and (w or n):
            head = s[0], n[0] if n else None, w[0] if w else None
            continue
        if head:
            x = rows[r]
            if len(key(x.get(head[0], ""))) >= 10:
                yield x[head[0]], x.get(head[1], "") if head[1] is not None else None, x.get(head[2], "") if head[2] else ""


if __name__ == "__main__":
    reg = {
        r["file"].split(".")[0]: r for r in json.load(open(ROOT / "data/registry/press.json", encoding="utf8")) if r.get("file")
    }
    R, seen, n = [], set(), Counter()
    for f in sorted(RAW.glob("*.hwp*"), key=lambda f: int(f.stem)):
        for g in hwp_text.tables(f):
            for a, b, why in pairs(g):
                if key(a) in seen:
                    continue
                seen.add(key(a))
                o, w, s = split(a, b or "")
                if not o:
                    continue
                m = reg[f.stem]
                R.append(
                    {"doc": int(f.stem), "day": m["published_at"], "title": m["title"], "reason": re.sub(r"\s+", " ", why)[:300]}
                    | {"old": o, "new": w, "same": s, "paired": b is not None}
                )
                n.update(rows=1, old=len(o), new=len(w), same=len(s))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in R)
    print(dict(n), "문서", len({r["doc"] for r in R}))
