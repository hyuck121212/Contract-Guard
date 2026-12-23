"""기준 모델: TF-IDF(문자 n-gram)+로지스틱 회귀, 키워드 규칙."""

import json
import sys
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline

sys.path.insert(0, str(Path(__file__).parent))
from data import ROOT, doc_sets, line_sets  # noqa: E402
from contract_guard.attention import rule_attention  # noqa: E402

OUT = ROOT / "models/trained" / (sys.argv[2] if len(sys.argv) > 2 else "tfidf")
OUT.mkdir(parents=True, exist_ok=True)


def scores(y, p):
    pos = [i for i, v in enumerate(y) if v != "none"]
    hit = sum(p[i] == y[i] for i in pos)
    al = sum(v != "none" for v in p)
    return {
        "acc": sum(a == b for a, b in zip(y, p)) / len(y),
        "macro_f1": f1_score(y, p, average="macro", labels=sorted(set(y)), zero_division=0),
        "n": len(y),
    } | (
        {
            "recall_attention": hit / len(pos),
            "precision_attention": hit / al if al else 0,
            "miss_any": sum(p[i] == "none" for i in pos) / len(pos),
        }
        if pos and "none" in y
        else {}
    )


if __name__ == "__main__":
    which = sys.argv[1]
    R = {}
    mk = lambda n: make_pipeline(
        TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 3), max_features=n, sublinear_tf=True),
        LogisticRegression(max_iter=300, C=8, class_weight="balanced"),
    )
    if which == "doc":
        D = doc_sets()
        m = mk(60000).fit([x[0][:3000] for x in D["train"]], [x[1] for x in D["train"]])
        joblib.dump(m, OUT / "doc.joblib")
        for sp in ("val", "test", "real_test"):
            p = list(m.predict([x[0][:3000] for x in D[sp]]))
            R[sp] = scores([x[1] for x in D[sp]], p)
            if sp == "real_test":
                R["real_errors"] = [(x[2], x[1], q) for x, q in zip(D[sp], p) if x[1] != q]
    else:
        L = line_sets()
        i = {"clause": 2, "att": 3}[which]
        g = lambda sp: [(x[0], x[i]) for x in L[sp] if x[i] is not None]
        tr = g("train")
        m = mk(50000).fit(*zip(*tr))
        joblib.dump(m, OUT / f"{which}.joblib")
        for sp in ("val", "test", "real_test"):
            if g(sp):
                X, y = zip(*g(sp))
                R[sp] = scores(list(y), list(m.predict(X)))
        if which == "att":
            for sp in ("val", "test"):
                X, y = zip(*g(sp))
                R["rule_" + sp] = scores(list(y), [rule_attention(x) for x in X])
            X = [x[0] for x in L["real_test"]]
            R["real_clause_flag_rate"] = {
                "tfidf": sum(p != "none" for p in m.predict(X)) / len(X),
                "rule": sum(rule_attention(x) != "none" for x in X) / len(X),
                "n": len(X),
            }
    (OUT / f"metrics_{which}.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf8")
    print(which, json.dumps(R, ensure_ascii=False))
