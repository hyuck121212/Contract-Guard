"""법원 판결문에 인용된 실제 임대차·근로 계약 조항으로 확인 문구 표시를 잰다(저작권법 제7조).

판결 단위로 개발용과 최종용을 먼저 나누고, 모델의 답을 보지 않은 채 조항만 읽고 정답을 붙였다. 회사 이름은 바꿨다.
위험은 24개 개념에 드는 조항, out은 불리하지만 개념 밖인 조항(시설비 청구 포기 등), 빈칸은 평범한 조항이다.
뜻이 애매하거나 계약 조항이 아닌 문장은 뺐다. 정답은 "법원이 무효로 봤다"는 뜻이 아니다.

python ml/eval/court_clauses.py dev|final [기록이름]   # 결과: docs/results/court_clauses.json
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend")]
KINDS = {"lease": "임대차", "labor": "근로"}


def rows(split):
    """[(판결, lease 또는 labor, 정답, 조항)]"""
    return json.load(open(ROOT / "ml/eval/court_labels.json", encoding="utf8"))[split]


def measure(X, read):
    """read(문장들) → [(개념, 확률, 방법)]"""
    n = {k: dict.fromkeys(("risk", "flagged", "right_concept", "out", "out_flagged", "plain", "plain_flagged"), 0) for k in KINDS}
    miss = []
    for (_, kind, k, t), (got, c, _) in zip(X, read([x[3] for x in X])):
        d, hit = n[kind], got != "none"
        name = "plain" if not k else "out" if k == "out" else "risk"
        d[name] += 1
        d["flagged" if name == "risk" else name + "_flagged"] += hit
        if name == "risk":
            d["right_concept"] += got in k.split()
        if name == "risk" and got not in k.split() or name == "plain" and hit:
            miss.append((kind, k or "정상", got, c, t))
    return n, miss


if __name__ == "__main__":
    from contract_guard import nlp

    split = sys.argv[1] if len(sys.argv) > 1 else "dev"
    r, miss = measure(rows(split), nlp.clause_attention)
    for k in r:
        print(split, KINDS[k], r[k])
    if split == "dev" and "-v" in sys.argv:  # 틀린 예는 개발용만 본다
        for m in miss:
            print("  ", *m[:4], "|", m[4][:200])
    name = [a for a in sys.argv[2:] if a[0] != "-"]
    if name:
        f = ROOT / "docs/results/court_clauses.json"
        J = json.loads(f.read_text(encoding="utf8")) if f.exists() else {}
        J.setdefault(name[0], {})[split] = r
        f.write_text(json.dumps(J, ensure_ascii=False, indent=1), encoding="utf8")
