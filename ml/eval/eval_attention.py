"""확인 필요 문구 모델 비교. 여러 후보를 같은 문장으로 재고 docs/results/attention.json에 남긴다.

후보는 검증(val)과 방향 점검 개발용(dev)으로만 고른다. test·holdout·official은 고른 뒤의 확인용이다.
번호만 다른 같은 문장은 하나로 세되, 줄 수 기준 재현율(line_recall)도 함께 적는다.
"""

import json
import sys

import numpy as np
import torch

sys.path[:0] = ["ml/nlp", "ml/eval"]
import train_multi as T  # noqa: E402
from data import ATT, ROOT, line_sets  # noqa: E402
from train_att import NO, Att, count, direction_rows, probs, real_dev, unique  # noqa: E402


def small(name):
    c = torch.load(ROOT / "models/trained" / name / "best.pt", weights_only=True)
    cfg = T.ElectraConfig.from_pretrained(T.PRE)
    cfg.num_hidden_layers = c["layers"]
    m = T.Multi(cfg)
    m.load_state_dict(c["model"])

    class One(torch.nn.Module):
        def forward(self, ids, mask):
            return m(ids, mask)[2]

    m.eval()
    return One()


def base(name):
    c = torch.load(ROOT / "models/trained" / name / "best.pt", weights_only=True)
    m = Att(c["layers"])
    m.load_state_dict({k: v.float() if v.is_floating_point() else v for k, v in c["model"].items()})
    m.eval()
    return m


if __name__ == "__main__":
    torch.set_num_threads(8)
    L = line_sets(mirror=False)
    S = {k: unique(L[k]) for k in ("val", "test")}
    S |= {"dev": direction_rows("dev"), "holdout": direction_rows("holdout")}
    S["official"] = [(t, "none") for t in dict.fromkeys(NO.sub("", x[0]) for x in L["real_test"])]
    S["real_dev"] = real_dev()  # 실제 약관 조항(개발용)
    P, out = {}, {}
    for n in ("multitask_v2", "multitask_v3", "multitask_v4", "attention_base", "attention_v2"):
        m = base(n) if n.startswith("att") else small(n)
        f, w = ROOT / "data/cache" / f"att_{n}.npz", ROOT / "models/trained" / n / "best.pt"
        old = dict(np.load(f)) if f.exists() and f.stat().st_mtime > w.stat().st_mtime else {}  # 모델이 그대로면 다시 재지 않는다
        P[n] = {k: old[k] if k in old and len(old[k]) == len(X) else probs(m, [t for t, _ in X]) for k, X in S.items()}
        np.savez(f, **P[n])
        del m
    P["mix_v2_v4"] = {k: (P["multitask_v2"][k] + P["multitask_v4"][k]) / 2 for k in S}
    for n, D in P.items():
        out[n] = {k: count(D[k], [y for _, y in S[k]]) for k in S}
        for k in ("val", "test"):
            at = {t: ATT[i] for (t, _), i in zip(S[k], D[k].argmax(1))}
            pos = [x for x in L[k] if x[3] not in (None, "none")]
            out[n][k]["line_recall"] = sum(at[NO.sub("", x[0])] == x[3] for x in pos) / len(pos)
        print(n, json.dumps(out[n]))
    bad = [(t, y, ATT[i]) for k in ("val", "dev") for (t, y), i in zip(S[k], P["attention_v2"][k].argmax(1)) if ATT[i] != y]
    print(*bad, sep="\n")
    (ROOT / "docs/results/attention.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf8")
