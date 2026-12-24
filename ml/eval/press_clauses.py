"""공정위가 고치게 한 실제 약관 조항으로 확인 문구 표시를 잰다(보도자료의 전·후 비교표).

나누기는 라벨을 붙이기 전에 문서 단위로 정했고, 정답은 모델의 답을 보지 않고 조항만 읽고 붙였다.
- 위험: 고치기 전 조항. 24개 개념에 들지 않는 조항은 out으로 따로 센다
- 정상: 같은 조항을 고친 뒤 새로 들어간 문장. 낱말은 비슷하고 뜻만 달라 가장 헷갈리는 자료다
조항 글은 저장소에 넣지 않는다. scripts/collect_press.py와 ml/datasets/press_pairs.py로 다시 만든다.

python ml/eval/press_clauses.py dev|final [기록이름]   # 결과: docs/results/press_clauses.json
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend")]
LAB = ROOT / "ml/eval/press_labels.json"


def rows(split):
    """[(문서, 정답, 고치기 전 문장들, 고친 뒤 문장들)]"""
    R = {}
    for line in open(ROOT / "data/processed/press_pairs.jsonl", encoding="utf8"):
        r = json.loads(line)
        R[r["doc"], hashlib.sha256("|".join(r["old"]).encode()).hexdigest()[:12]] = r
    return [(d, k, R[d, h]["old"], R[d, h]["new"]) for d, h, k in json.load(open(LAB, encoding="utf8"))[split]]


def measure(X, read):
    """read(문장들) → [(개념, 확률, 방법)]"""
    n = dict.fromkeys(("risk", "flagged", "right_concept", "out", "out_flagged", "fixed", "fixed_flagged"), 0)
    miss = []
    for d, k, old, new in X:
        got = [x[0] for x in read(old) if x[0] != "none"]
        if k == "out":
            n["out"] += 1
            n["out_flagged"] += bool(got)
        else:
            n["risk"] += 1
            n["flagged"] += bool(got)
            n["right_concept"] += bool(set(got) & set(k.split()))
            if not set(got) & set(k.split()):
                miss.append((d, k, got, " / ".join(old)))
        w = [(x[0], t) for x, t in zip(read(new), new) if x[0] != "none"]
        n["fixed"] += len(new)
        n["fixed_flagged"] += len(w)
        miss += [(d, "정상", [a], t) for a, t in w]
    return n, miss


if __name__ == "__main__":
    from contract_guard import nlp

    split = sys.argv[1] if len(sys.argv) > 1 else "dev"
    r, miss = measure(rows(split), nlp.clause_attention)
    print(split, r)
    if split == "dev" and "-v" in sys.argv:  # 틀린 예는 개발용만 본다
        for m in miss:
            print("  ", *m[:3], "|", m[3][:200])
    name = [a for a in sys.argv[2:] if a[0] != "-"]
    if name:
        f = ROOT / "docs/results/press_clauses.json"
        J = json.loads(f.read_text(encoding="utf8")) if f.exists() else {}
        J.setdefault(name[0], {})[split] = r
        f.write_text(json.dumps(J, ensure_ascii=False, indent=1), encoding="utf8")
