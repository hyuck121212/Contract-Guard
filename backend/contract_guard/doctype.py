"""문서 유형 선형 모델. scikit-learn의 TF-IDF(글자 1~3개, 단어 경계)와 같은 계산을 numpy로만 한다."""

import re
from collections import Counter
from functools import lru_cache

import numpy as np

from .config import MODELS

FILE = MODELS / "doctype.npz"


@lru_cache(maxsize=1)
def _load():
    z = np.load(FILE, allow_pickle=False)
    return (
        {t: i for i, t in enumerate(str(z["terms"]).split("\n"))},
        z["idf"],
        z["coef"],
        z["bias"],
        [str(c) for c in z["classes"]],
    )


def grams(text):
    for w in re.sub(r"\s\s+", " ", text.lower()).split():
        w = f" {w} "
        for n in (1, 2, 3):
            yield w[:n]
            for i in range(1, len(w) - n + 1):
                yield w[i : i + n]


def predict(text):
    """→ {유형: 확률}. 모델 파일이 없으면 빈 dict."""
    if not FILE.exists():
        return {}
    vocab, idf, coef, bias, classes = _load()
    c = Counter(g for g in grams(text[:3000]) if g in vocab)
    i = np.array([vocab[g] for g in c], int)
    v = (1 + np.log(np.array(list(c.values()), np.float64))) * idf[i] if len(i) else np.zeros(0)
    v = v / (np.linalg.norm(v) or 1)
    s = coef[:, i] @ v + bias
    e = np.exp(s - s.max())
    return dict(zip(classes, (e / e.sum()).tolist()))
