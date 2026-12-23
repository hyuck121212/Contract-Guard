"""확인 필요 문구 전용 모델. KoELECTRA-base를 문장 하나씩 24개 개념 또는 none으로 분류하도록 학습한다.

다른 작업과 나눠 배우는 소형 모델은 위험 문장과 보호 문장을 함께 잘 구분하지 못해 따로 만들었다.
고르는 기준은 검증 문구(중복 제거)와 방향 점검 개발용 문장뿐이다. 시험과 holdout은 마지막에 한 번 잰다.
"""

import argparse
import json
import random
import re
import sys
import time

import legacy
import numpy as np
import torch
import torch.nn as nn
from data import ATT, ROOT, line_sets
from train_multi import LM, encode, noise
from transformers import ElectraConfig, ElectraModel

sys.path.insert(0, str(ROOT / "ml/eval"))
import mirror as M  # noqa: E402

PRE = ROOT / "models/cache/koelectra-base/pytorch_model.bin"
NO = re.compile(r"^[-\d.) ]+")


def config(layers):
    return ElectraConfig(
        vocab_size=35000,
        embedding_size=768,
        hidden_size=768,
        intermediate_size=3072,
        num_attention_heads=12,
        num_hidden_layers=layers,
        max_position_embeddings=512,
        type_vocab_size=2,
    )


class Att(nn.Module):
    def __init__(self, layers=12):
        super().__init__()
        self.enc = ElectraModel(config(layers))
        self.drop = nn.Dropout(0.1)
        self.head = nn.Linear(1536, len(ATT))

    def forward(self, ids, mask):
        h = self.enc(input_ids=ids, attention_mask=mask).last_hidden_state
        w = mask.unsqueeze(-1).to(h.dtype)
        return self.head(self.drop(torch.cat([h[:, 0], (h * w).sum(1) / w.sum(1)], -1)))


def unique(rows):
    """번호만 다른 같은 문장을 하나로 센다. [(문장, 정답)]"""
    out = {}
    for x in rows:
        if x[3] is not None:
            out.setdefault(NO.sub("", x[0]), x[3])
    return list(out.items())


@torch.no_grad()
def probs(m, texts, bs=64):
    m.eval()
    o = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    out = np.zeros((len(texts), len(ATT)), np.float32)
    for i in range(0, len(o), bs):
        j = o[i : i + bs]
        out[j] = m(*encode([texts[k] for k in j], LM)[:2]).softmax(-1).numpy()
    m.train()
    return out


def count(p, y):
    a = [ATT[i] for i in p.argmax(1)]
    pos = [i for i, v in enumerate(y) if v != "none"]
    neg = [i for i, v in enumerate(y) if v == "none"]
    return {
        "risk_n": len(pos),
        "hit": sum(a[i] == y[i] for i in pos),
        "seen": sum(a[i] != "none" for i in pos),
        "none_n": len(neg),
        "false": sum(a[i] != "none" for i in neg),
    }


def direction_rows(split):
    R, S = (M.RISK_DEV, M.DEV) if split == "dev" else (M.RISK_HOLD, M.HOLD)
    return [(t, k) for k, v in R.items() for t in v] + [(t, "none") for v in S.values() for t in v]


def measure(m, rows):
    return count(probs(m, [t for t, _ in rows]), [k for _, k in rows])


def score(v, d):
    return float(
        np.mean([v["hit"] / v["risk_n"], d["hit"] / d["risk_n"], 1 - d["false"] / d["none_n"]]) - 5 * v["false"] / v["none_n"]
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--lr", type=float, default=4e-5)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--layers", type=int, default=12)
    ap.add_argument("--freeze", type=int, default=4, help="학습하지 않는 아래쪽 층 수(임베딩은 항상 고정)")
    ap.add_argument("--none", type=int, default=5000, help="epoch마다 뽑는 평범한 조항 문장 수")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--bench", type=int, default=0)
    ap.add_argument("--out", default="attention_base")
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    torch.manual_seed(a.seed)
    r = random.Random(a.seed)
    OUT = ROOT / "models/trained" / a.out
    L = line_sets()
    keep = [(x[0], x[1], x[3]) for x in L["train"] if x[4] in ("aug", "mirror")]
    syn = unique([x for x in L["train"] if x[4] == "syn"])
    keep += [(t, [], k) for t, k in syn if k != "none"] * 2
    plain = [(t, [], k) for t, k in syn if k == "none"]
    val, dev = unique(L["val"]), direction_rows("dev")
    m = Att(a.layers)
    sd = {k[8:]: v for k, v in legacy.load(PRE).items() if k.startswith("electra.")}
    miss = m.enc.load_state_dict(sd, strict=False)
    print("missing", miss.missing_keys[:3], "unexpected", len(miss.unexpected_keys))
    del sd
    for q in [m.enc.embeddings, *m.enc.encoder.layer[: a.freeze]]:
        q.requires_grad_(False)
    body = [p for p in m.enc.parameters() if p.requires_grad]
    opt = torch.optim.AdamW([{"params": body, "lr": a.lr}, {"params": m.head.parameters(), "lr": a.lr * 10}], weight_decay=0.01)
    per = (len(keep) + min(a.none, len(plain))) // a.bs + 1
    steps = a.epochs * per
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / 150) * max(0.02, 1 - s / steps))
    ce = nn.CrossEntropyLoss(label_smoothing=0.05)
    print("train", len(keep), "+", min(a.none, len(plain)), "of", len(plain), "val", len(val), "steps", steps, flush=True)
    s, t0, best, run = 0, time.time(), -9, []
    if not a.bench:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "train_log.jsonl").unlink(missing_ok=True)
    for ep in range(a.epochs):
        rows = []
        for t, sp, k in keep + r.sample(plain, min(a.none, len(plain))):
            q, _ = noise(t, sp, r)
            # 문장 끝이 잘리면 방향을 알 수 없으므로 원문을 쓴다
            rows.append((t if len(q.replace(" ", "")) < len(t.replace(" ", "")) - 3 else q, k))
        r.shuffle(rows)
        bl = []
        for i in range(0, len(rows), a.bs * 30):
            c = sorted(rows[i : i + a.bs * 30], key=lambda x: len(x[0]))
            bl += [c[j : j + a.bs] for j in range(0, len(c), a.bs)]
        r.shuffle(bl)
        for n, b in enumerate(bl, 1):
            loss = ce(m(*encode([t for t, _ in b], LM)[:2]), torch.tensor([ATT.index(k) for _, k in b]))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_([p for p in m.parameters() if p.requires_grad], 1.0)
            opt.step()
            sch.step()
            s += 1
            run.append(loss.item())
            if a.bench and s >= a.bench:
                print(f"{(time.time() - t0) / s:.2f}s/step")
                sys.exit()
            if s % 100 == 0:
                print(s, round(float(np.mean(run[-100:])), 3), f"{(time.time() - t0) / 60:.1f}m", flush=True)
            if n in (len(bl) // 2, len(bl)):
                v, d = measure(m, val), measure(m, dev)
                rec = {
                    "step": s,
                    "epoch": ep + 1,
                    "loss": float(np.mean(run)),
                    "min": (time.time() - t0) / 60,
                    "score": score(v, d),
                }
                rec |= {"val": v, "direction_dev": d}
                run = []
                print(json.dumps(rec), flush=True)
                with open(OUT / "train_log.jsonl", "a") as f:
                    f.write(json.dumps(rec) + "\n")
                if rec["score"] > best:
                    best = rec["score"]
                    torch.save(
                        {"model": {k: v.half() if v.is_floating_point() else v for k, v in m.state_dict().items()}, "att": ATT}
                        | {"layers": a.layers, "args": vars(a), "step": s},
                        OUT / "best.pt",
                    )
