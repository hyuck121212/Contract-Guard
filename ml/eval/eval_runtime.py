"""서비스에 실제로 쓰는 추론 경로(모델+규칙 결합)를 평가한다. 정책은 검증 자료에서만 고른다.

python ml/eval/eval_runtime.py text   # 정답 글자에 대해: 필드 값, 확인 문구, 문서 유형
python ml/eval/eval_runtime.py page   # 문서 그림 → OCR → 추출까지 종단 평가(오류 전파)
"""

import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ("backend", "ml/datasets", "ml/ocr", "ml/nlp")]
from contract_guard import ingest, nlp, structure  # noqa: E402
from contract_guard.attention import rule_attention  # noqa: E402
from contract_guard.normalize import AMOUNT_KEYS, DATE_KEYS, normalize  # noqa: E402

OUT = ROOT / "docs/results"


def used():
    """어떤 모델 파일로 쟀는지 결과에 남긴다."""
    import hashlib

    return {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest()[:16]
        for f in sorted((ROOT / "models/runtime").glob("*.*"))
        if f.suffix in (".onnx", ".npz")
    }


MODEL_FILES = used()
_read, _seen = nlp.attention, {}


def memo(texts):
    """가상 문서는 같은 문장이 되풀이되므로 한 번 읽은 답을 다시 쓴다. 모델과 방법은 서비스와 같다."""
    new = [t for t in dict.fromkeys(texts) if t not in _seen]
    if new and (a := _read(new)) is None:
        return None
    if new:
        _seen.update(zip(new, a))
    return [_seen[t] for t in texts]


def docs(sp):
    return [json.loads(l) for l in open(ROOT / f"data/processed/synth_{sp}.jsonl", encoding="utf8")]


def segs(lines):
    return [{"id": i, "page": 1, "text": t, "line_ids": [i], "map": [(0, len(t), i)]} for i, t in enumerate(lines)], [
        {"id": i, "page": 1, "text": t, "conf": 1.0, "digit_conflict": False, "boxes": []} for i, t in enumerate(lines)
    ]


def key(k, raw):
    v = normalize(k, raw)
    return (
        str(v)
        if v is not None and k in AMOUNT_KEYS | DATE_KEYS | {"HOURS", "BREAK", "RATE", "PENALTY"}
        else re.sub(r"[\s.,]", "", raw)
    )


def gold(d):
    g = {}
    for l in d["lines"]:
        for a, b, k in l["spans"]:
            g.setdefault(k, set()).add(key(k, l["text"][a:b]))
    return g


def prf(tp, fp, fn):
    p, r = tp / max(1, tp + fp), tp / max(1, tp + fn)
    return {"p": round(p, 4), "r": round(r, 4), "f1": round(2 * p * r / max(1e-9, p + r), 4)}


def field_scores(G, P):
    c, by = Counter(), defaultdict(Counter)
    for g, p in zip(G, P):
        for k in set(g) | set(p):
            ok = k in g and k in p and p[k] in g[k]
            grp = "amount" if k in AMOUNT_KEYS else "date" if k in DATE_KEYS else "other"
            for q in (c, by[grp], by[k]):
                q["tp"] += ok
                q["fp"] += k in p and not ok
                q["fn"] += k in g and not ok
    f = lambda q: prf(q["tp"], q["fp"], q["fn"])
    return f(c) | {
        "amount": f(by["amount"]),
        "date": f(by["date"]),
        "other": f(by["other"]),
        "per_field": {k: f(v)["f1"] for k, v in sorted(by.items()) if k.isupper()},
    }


def flagged(F, g):
    """틀린 값이 화면에서 '확인 필요'로 표시되는지 센다. (금액 여부, 틀림, 표시됨)"""
    return [
        (f["key"] in AMOUNT_KEYS, not (f["key"] in g and key(f["key"], f["raw"]) in g[f["key"]]), bool(f["review"])) for f in F
    ]


def flag_scores(rows):
    out = {}
    for n, xs in (("amount", [r for r in rows if r[0]]), ("all", rows)):
        bad = [r for r in xs if r[1]]
        out[n] = {"n": len(xs), "wrong": len(bad), "wrong_flagged": sum(r[2] for r in bad), "flagged": sum(r[2] for r in xs)}
    return out


def final_fields(lines):
    s, L = segs(lines)
    return nlp.fields(s, L, nlp.analyze(s, L), nlp.doc_type("\n".join(lines))[0])


def predict(lines):
    s, L = segs(lines)
    cand = nlp.analyze(s, L)
    t = nlp.doc_type("\n".join(lines))[0]  # 서비스와 같이 모델이 고른 유형에 맞는 항목만 남긴다
    return {
        n: {
            f["key"]: key(f["key"], f["raw"])
            for f in nlp.fields(s, L, [c for c in cand if by is None or c["by"] == by], t if by is None else "other")
        }
        for n, by in (("rule", "rule"), ("model", "model"), ("combined", None))
    }


def attention_scores(y, p):
    pos = [i for i, v in enumerate(y) if v != "none"]
    al = [i for i, v in enumerate(p) if v != "none"]
    hit = sum(p[i] == y[i] for i in pos)
    return {
        "recall": round(hit / len(pos), 4),
        "precision": round(hit / max(1, len(al)), 4),
        "miss": round(sum(p[i] == "none" for i in pos) / len(pos), 4),
        "false_flag": round(sum(y[i] == "none" for i in al) / max(1, sum(v == "none" for v in y)), 4),
        "n_pos": len(pos),
        "n": len(y),
    }


def text():
    from data import line_sets

    R = {}
    T = line_sets()
    for sp in ("val", "test"):
        D = docs(sp)
        G = [gold(d) for d in D]
        R[sp] = {"docs": len(D)}
        P = [predict([l["text"] for l in d["lines"]]) for d in D]
        for n in ("rule", "model", "combined"):
            R[sp]["fields_" + n] = field_scores(G, [p[n] for p in P])
        R[sp]["review_flags"] = flag_scores(
            [r for d, g in zip(D, G) for r in flagged(final_fields([l["text"] for l in d["lines"]]), g)]
        )
        X = [(x[0], x[3]) for x in T[sp] if x[3] is not None]
        tx = [x[0] for x in X]
        y = [x[1] for x in X]
        m, c = raw_att(tx)
        R[sp]["attention"] = {k: attention_scores(y, f(tx, m, c)) for k, f in POLICY.items()}
        t = [nlp.doc_type("\n".join(l["text"] for l in d["lines"]))[0] for d in D]
        R[sp]["type_acc"] = round(float(np.mean([a == d["type"] for a, d in zip(t, D)])), 4)
        R[sp]["type_abstain"] = round(t.count("other") / len(t), 4)
    X = [x[0] for x in T["real_test"]]
    m, c = raw_att(X)
    R["real_clause_flag_rate"] = {k: round(sum(v != "none" for v in f(X, m, c)) / len(X), 4) for k, f in POLICY.items()} | {
        "n": len(X)
    }
    (OUT / "runtime_text.json").write_text(
        json.dumps(R | {"model_files": MODEL_FILES}, ensure_ascii=False, indent=1), encoding="utf8"
    )
    for sp in ("val", "test"):
        print(sp, {k: {a: b for a, b in v.items() if a != "per_field"} if isinstance(v, dict) else v for k, v in R[sp].items()})
    print(R["real_clause_flag_rate"])
    print("test per field", R["test"]["fields_combined"]["per_field"])


def raw_att(X):
    if (big := nlp.attention(X)) is not None:
        return [k for k, _ in big], [p for _, p in big]
    P, C = [None] * len(X), [0] * len(X)
    o = sorted(range(len(X)), key=lambda i: len(X[i]))
    for i in range(0, len(o), 32):
        b = o[i : i + 32]
        (_, _, a, _), _, lab = nlp._run([X[j] for j in b], 160)
        for j, q in zip(b, a):
            k = int(q.argmax())
            P[j], C[j] = lab["att"][k], float(q[k])
    return P, C


def union(t):
    return lambda X, m, c: [k if k != "none" or p >= t else rule_attention(x) for x, k, p in zip(X, m, c)]


POLICY = {
    "rule": lambda X, m, c: [rule_attention(x) for x in X],
    "model": lambda X, m, c: m,
    "union": union(1.1),
    "service": lambda X, m, c: [k for k, _, _ in nlp.clause_attention(X)],  # 서비스 함수 그대로. 긴 문단은 문장별로 읽는다
}


def page(n=4, conds=("scan", "photo")):
    import random
    from render_doc import render_synth

    D = {}
    for d in docs("test"):
        D.setdefault(d["type"], []).append(d)
    D = [d for v in D.values() for d in v[:n]]
    R = {}
    for c in conds:
        G, P, A, ms, cer, U = [], [], [], [], [], []
        for i, d in enumerate(D):
            ims, _ = render_synth(d, c, random.Random(900 + i))
            t = time.perf_counter()
            pg = [
                ingest.process(np.array(im) if np.array(im).ndim == 3 else np.stack([np.array(im)] * 3, -1), None)
                for im, _ in ims
            ]
            L = []
            for q, r in enumerate(pg):
                for l in r["lines"]:
                    l["id"], l["page"] = len(L), q + 1
                    L.append(l)
            s = structure.segments([{"page": q + 1, "lines": r["lines"]} for q, r in enumerate(pg)])
            F = nlp.fields(s, L, nlp.analyze(s, L), nlp.doc_type("\n".join(l["text"] for l in L))[0])
            ms.append(time.perf_counter() - t)
            G.append(gold(d))
            P.append({f["key"]: key(f["key"], f["raw"]) for f in F})
            U += flagged(F, G[-1])
            want = Counter(l["attention"] for l in d["lines"] if l["attention"] != "none")
            got = Counter(x["attention"] for x in s if x.get("attention", "none") != "none")
            A.append((sum((want & got).values()), sum(want.values()), sum(got.values())))
            from rapidfuzz.distance import Levenshtein as V

            a, b = re.sub(r"\s", "", "".join(l["text"] for l in d["lines"])), re.sub(r"\s", "", "".join(l["text"] for l in L))
            cer.append(V.distance(a, b) / len(a))
        a = np.array(A).sum(0)
        R[c] = {
            "docs": len(D),
            "page_cer": round(float(np.mean(cer)), 4),
            "fields": field_scores(G, P),
            "review_flags": flag_scores(U),
            "attention_recall": round(a[0] / a[1], 4),
            "attention_precision": round(a[0] / max(1, a[2]), 4),
            "sec_p50": round(float(np.percentile(ms, 50)), 2),
            "sec_p95": round(float(np.percentile(ms, 95)), 2),
        }
        print(
            c,
            {k: ({a: b for a, b in v.items() if a != "per_field"} if isinstance(v, dict) else v) for k, v in R[c].items()},
            flush=True,
        )
    (OUT / "runtime_page.json").write_text(
        json.dumps(R | {"model_files": MODEL_FILES}, ensure_ascii=False, indent=1), encoding="utf8"
    )


if __name__ == "__main__":
    nlp.attention = memo
    OUT.mkdir(parents=True, exist_ok=True)
    {"text": text, "page": page}[sys.argv[1]]()
