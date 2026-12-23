"""문서 유형 모델 선택과 내보내기. TF-IDF 선형 모델, KoELECTRA, 두 확률의 평균을 검증 자료로만 비교한다.

python ml/nlp/doc_type.py            # 비교 → docs/results/doc_type.json, 선형 모델을 models/runtime/doctype.npz로 저장
"""

import json
import sys
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import f1_score

sys.path.insert(0, str(Path(__file__).parent))
from data import ROOT, doc_sets  # noqa: E402  (backend 경로도 추가한다)
from contract_guard import doctype, nlp  # noqa: E402

SRC = ROOT / "models/trained/tfidf_v2/doc.joblib"


def export():
    p = joblib.load(SRC)
    v, m = p[0], p[1]
    names = np.array(sorted(v.vocabulary_, key=v.vocabulary_.get))
    np.savez_compressed(
        doctype.FILE,
        terms="\n".join(names),
        idf=v.idf_.astype(np.float32),
        coef=m.coef_.astype(np.float32),
        bias=m.intercept_.astype(np.float32),
        classes=m.classes_.astype(str),
    )
    return p


def thresholds(P, y):
    """보류 기준마다 정답률, 보류율, 틀린 유형을 확정해 보여 준 건수를 센다. nlp.SURE는 이 표로 정했다."""
    out = {}
    for t in (0, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5):
        a = [max(p, key=p.get) if max(p.values()) >= t else "other" for p in P]
        out[str(t)] = {
            "acc": round(float(np.mean([i == j for i, j in zip(a, y)])), 4),
            "abstain": round(float(np.mean([max(p.values()) < t for p in P])), 4),
            "wrong_type_shown": sum(i != j and i != "other" for i, j in zip(a, y)),
        }
    return out


def main():
    p = export()
    D, R = doc_sets(), {}
    for sp in ("val", "test", "real_test"):
        X, y = [x[0] for x in D[sp]], [x[1] for x in D[sp]]
        a = [doctype.predict(x) for x in X]
        ref = p.predict_proba([x[:3000] for x in X])
        gap = max(abs(d[c] - r) for d, q in zip(a, ref) for c, r in zip(p[1].classes_, q))
        b = [nlp.encoder_doc_type(x) for x in X]
        pick = {"tfidf": a, "koelectra": b, "mean": [{k: (u[k] + w[k]) / 2 for k in u} for u, w in zip(a, b)]}
        R[sp] = {"n": len(X), "export_max_prob_gap": float(gap)}
        for n, P in pick.items():
            t = [max(q, key=q.get) for q in P]
            R[sp][n] = {
                "acc": round(float(np.mean([i == j for i, j in zip(t, y)])), 4),
                "macro_f1": round(f1_score(y, t, average="macro", labels=sorted(set(y)), zero_division=0), 4),
            }
        if sp == "val":
            R["threshold_on_val"] = thresholds(a, y)
        print(sp, R[sp], flush=True)
    R["chosen_on_val"] = max(("tfidf", "koelectra", "mean"), key=lambda n: R["val"][n]["macro_f1"])
    (ROOT / "docs/results/doc_type.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf8")
    print(R["chosen_on_val"])


if __name__ == "__main__":
    main()
