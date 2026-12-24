"""공정위 보도자료의 고치기 전·후 조항 가운데 학습용 문서에서 뽑은 문장과 라벨.

- 고치기 전: 문장마다 읽고 붙인 개념(또는 none). 24개 개념 밖이거나 애매한 문장은 넣지 않는다
- 고친 뒤: 낱말은 비슷하지만 문제가 없어진 문장이라 none으로 쓴다. 고친 뒤에도 문장만 보면 위험해 보이는 것은 뺀다
라벨 파일에는 문장의 해시만 있다. 글은 scripts/collect_press.py와 press_pairs.py로 다시 만든다.

python ml/datasets/press_train.py   # 개수와, 평가 문장과 비슷한 문장이 섞이지 않았는지 확인
"""

import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAB = Path(__file__).with_name("press_train.json")


def key(t):
    return re.sub(r"\W", "", t)


def sha(t):
    return hashlib.sha256(key(t).encode()).hexdigest()[:12]


def rows():
    """[(문장, 개념 또는 none, 고친 뒤 문장인지)]"""
    lab = json.load(open(LAB, encoding="utf8"))
    split = json.load(open(ROOT / "ml/eval/press_labels.json", encoding="utf8"))["split"]
    out, done = [], set()
    for line in open(ROOT / "data/processed/press_pairs.jsonl", encoding="utf8"):
        r = json.loads(line)
        if split[str(r["doc"])] != "train":
            continue
        for name, texts in (("old", r["old"] + r["same"]), ("fixed", r["new"])):
            for t in texts:
                h = sha(t)
                k = lab["old"].get(h) if name == "old" else "none" if h in lab["fixed"] else None
                if k and h not in done:
                    done.add(h)
                    out.append((t, k, name == "fixed"))
    return out


if __name__ == "__main__":
    from rapidfuzz import fuzz, process

    sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ml/eval")]
    import fresh_docs
    import press_clauses
    import real_clauses

    X = rows()
    lab = json.load(open(LAB, encoding="utf8"))
    assert len(X) == len(lab["old"]) + len(lab["fixed"]), "라벨 수와 문장 수가 다르다"
    ev = [t for s in ("dev", "final") for _, _, o, n in press_clauses.rows(s) for t in o + n]
    ev += [t for s in ("dev", "final") for *_, t in real_clauses.rows(s)]
    ev += [t for s in ("dev", "final") for d in fresh_docs.split(s) for t in fresh_docs.parse(d)[0]]
    ev = [k for k in map(key, ev) if len(k) >= 12]
    m = process.cdist([key(t) for t, *_ in X], ev, scorer=fuzz.ratio, score_cutoff=80, workers=4).max(1)
    print("고치기 전", dict(collections.Counter(k for _, k, f in X if not f).most_common()), "고친 뒤", sum(f for *_, f in X))
    print("평가 문장과 80% 넘게 비슷한 문장", int((m > 80).sum()))
