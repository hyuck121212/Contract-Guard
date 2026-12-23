"""NLP 학습 데이터 구성: 가상 계약서(필드·조항·확인개념) + 공식 양식 조항(제목 기반 약한 라벨)."""

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ("backend", "ml/datasets", "ml/ocr")]
from bank import CONCEPTS  # noqa: E402
from bank_aug import augmented  # noqa: E402
from bank_mirror import _held, leaks, mirrored  # noqa: E402
from layout_aug import NEED, doc as layout_doc  # noqa: E402
from textgen import family, split_of  # noqa: E402
from contract_guard.fields import FIELDS  # noqa: E402

DOC = ["lease", "sale", "labor", "service", "consumer", "goods", "loan", "other"]
CLAUSE = [
    "other",
    "parties",
    "purpose",
    "object",
    "scope",
    "deposit",
    "payment",
    "period",
    "handover",
    "repair",
    "inspection",
    "worktime",
    "wage",
    "holiday",
    "termination",
    "refund",
    "penalty",
    "liability",
    "change",
    "ip",
    "confidentiality",
    "dispute",
    "duty",
    "special",
]
ATT = ["none"] + list(CONCEPTS)
BIO = ["O"] + [f"{p}-{k}" for k in FIELDS for p in "BI"]

TITLE = [
    ("confidentiality", "비밀|개인정보|기술자료|정보보호|자료의 반환"),
    ("ip", "저작|지식재산|지적재산|권리의 귀속|저작권|2차적"),
    ("dispute", "분쟁|관할|재판|준거법|소송"),
    ("refund", "환불|환급|청약|철회|반환|반품"),
    ("termination", "해제|해지|종료|중지"),
    ("penalty", "위약|지체상금|지연|손해배상|배상"),
    ("liability", "책임|면책|보증책임|담보책임"),
    ("change", "변경|갱신|개정|연장|재계약|조정"),
    ("inspection", "검사|검수|하자|품질"),
    ("repair", "수선|수리|유지|관리|원상"),
    ("wage", "임금|급여|보수"),
    ("worktime", "근로시간|휴게|근무시간"),
    ("holiday", "휴일|휴가"),
    ("deposit", "보증금|담보금"),
    ("payment", "대금|요금|지급|납부|선급금|비용|이자|수수료|정산|결제|계약금액"),
    ("period", "기간|기한|효력"),
    ("handover", "인도|납품|운송|배송|수령|입주|소유권 이전|이행"),
    ("purpose", "목적|정의|적용|해석|원칙|구성"),
    ("scope", "범위|업무|서비스|제공|이용|내용"),
    ("duty", "의무|금지|준수|협조|협력"),
    ("special", "특약|기타|추가"),
]


def title_label(t):
    for k, p in TITLE:
        if re.search(p, t):
            return k
    return None


HOLD = {
    "moj-lease-pdf": "lease",
    "moj-lease-hwp": "lease",
    "moel-2025-labor": "labor",
    "moel-2019-labor": "labor",
    "ftc-201-11100": "sale",
    "ftc-201-11126": "loan",
    "ftc-201-11127": "loan",
    "mcst-17": "service",
}
KNOWN = {
    "ftc-201-11098": "lease",
    "ftc-201-11194": "sale",
    "ftc-201-11138": "sale",
    "ftc-201-11182": "loan",
    "ftc-201-11201": "loan",
    "ftc-201-11200": "loan",
    "ftc-201-11128": "loan",
    "ftc-201-11129": "loan",
    "ftc-201-11156": "loan",
    "ftc-201-11155": "loan",
    "mcst-11": "labor",
    "mcst-12": "service",
    "mcst-15": "service",
    "mcst-24": "service",
    "ftc-201-11142": "service",
    "ftc-201-11141": "service",
}
OTHER = {
    "ftc-201-11153",
    "ftc-201-11146",
    "ftc-201-11137",
    "ftc-201-11106",
    "ftc-201-11160",
    "ftc-201-11159",
    "ftc-201-11119",
    "ftc-201-11118",
    "ftc-201-11117",
    "ftc-201-11116",
    "ftc-201-11147",
    "ftc-201-11099",
    "ftc-201-11202",
    "ftc-201-11192",
    "ftc-201-11158",
    "ftc-201-11105",
    "ftc-201-11104",
}


def real_docs():
    n = 0
    for l in open(ROOT / "data/processed/forms.jsonl", encoding="utf8"):
        d = json.loads(l)
        s = d["source_id"]
        key = re.sub(r"-\d+$", "", s) if s.startswith("mcst") else s
        f = family(d)
        sp = "train" if f == "subcontract" else split_of(f)
        if s.startswith("ftc-202"):
            n += 1
            ty, use = "service", n <= 16
        elif key in HOLD:
            ty, use, sp = HOLD[key], True, "real_test"
        elif key in KNOWN:
            ty, use, sp = KNOWN[key], True, "train"
        elif s in OTHER:
            ty, use = "other", True
        elif s.startswith("ftc-201"):
            ty, use = "consumer", True
        else:
            continue
        if sp in ("val", "test"):
            sp = "real_test"
        yield {
            "doc_id": d["doc_id"],
            "type": ty,
            "split": sp,
            "use_doc": use,
            "text": d["text"],
            "articles": d["articles"],
            "train_ok": d["train_allowed"],
            "title": d["title"],
        }


LAYOUT = 130  # 유형별 배치 증강 문서 수(학습 전용). 0이면 1차 실험과 같다


def doc_sets(seed=0):
    r = random.Random(seed)
    S = {"train": [], "val": [], "test": [], "real_test": []}
    for sp in ("train", "val", "test"):
        for l in open(ROOT / f"data/processed/synth_{sp}.jsonl", encoding="utf8"):
            d = json.loads(l)
            L = [x["text"] for x in d["lines"]]
            S[sp].append(("\n".join(L), d["type"], d["doc_id"]))
    S["train"] += [("\n".join(x[0] for x in layout_doc(t, i)), t, f"layout-{t}-{i}") for t in NEED for i in range(LAYOUT)]
    for d in real_docs():
        if not d["use_doc"]:
            continue
        ls = [x.strip() for x in d["text"].split("\n") if len(x.strip()) > 1]
        if d["split"] == "real_test":
            S["real_test"].append(("\n".join(ls), d["type"], d["doc_id"] + " " + d["title"]))
        elif d["train_ok"]:
            for _ in range(6):  # 긴 문서는 여러 위치에서 잘라 쓴다
                i = 0 if r.random() < 0.4 else r.randint(0, max(0, len(ls) - 20))
                S["train"].append(("\n".join(ls[i : i + 30]), d["type"], d["doc_id"]))
    laws = [
        x.strip()
        for f in sorted((ROOT / "data/raw/laws").glob("*.md"))
        for x in f.read_text(encoding="utf8").split("---", 2)[2].split("\n")
        if len(x.strip()) > 20
    ]
    for sp, n in (("train", 180), ("val", 15), ("test", 25)):
        lo, hi = {"train": (0, 0.7), "val": (0.7, 0.8), "test": (0.8, 1)}[sp]
        pool = laws[int(lo * len(laws)) : int(hi * len(laws))]
        for i in range(n):
            j = r.randrange(len(pool) - 12)
            S[sp].append(("\n".join(pool[j : j + 12]), "other", f"law-{sp}-{i}"))
    return S


def line_sets(mirror=True):
    """(text, spans, clause|None, attention|None, 출처). mirror=False면 2차 실험까지의 자료와 같다."""
    S = {"train": [], "val": [], "test": [], "real_test": []}
    for sp in ("train", "val", "test"):
        seen = set()
        for l in open(ROOT / f"data/processed/synth_{sp}.jsonl", encoding="utf8"):
            for x in json.loads(l)["lines"]:
                k = (x["text"], x["clause"])
                if k not in seen:
                    seen.add(k)
                    S[sp].append((x["text"], x["spans"], x["clause"], x["attention"], "syn"))
    seen = set()
    for t in NEED:
        for i in range(LAYOUT):
            for x in layout_doc(t, i):
                if x[0] not in seen:
                    seen.add(x[0])
                    S["train"].append((*x, "syn"))
    held = _held() if mirror else []
    S["train"] += [(s, [], "special", k, "aug") for s, k in augmented() if not mirror or not leaks(s, held)]
    if mirror:  # 조항 종류는 배우지 않고 확인 필요 여부만 배운다
        S["train"] += [(s, [], None, k, "mirror") for s, k in mirrored()]
    seen = set()
    for d in real_docs():
        if d["split"] == "train" and not d["train_ok"]:
            continue
        for a in d["articles"]:
            c = title_label(a["title"])
            t = re.sub(r"\s+", " ", a["body"])[:220]
            h = re.sub(r"\W", "", t)[:60]
            if c and h not in seen:
                seen.add(h)
                S[d["split"]].append((t, [], c, None, "real"))
    return S


if __name__ == "__main__":
    from collections import Counter

    D, L = doc_sets(), line_sets()
    for k in D:
        print(k, len(D[k]), dict(Counter(x[1] for x in D[k])))
    for k in L:
        print(
            k, len(L[k]), "real", sum(x[4] == "real" for x in L[k]), Counter(x[2] for x in L[k] if x[4] == "real").most_common(8)
        )
