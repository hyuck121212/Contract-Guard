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
from train_multi import encode, noise
from transformers import ElectraConfig, ElectraModel

sys.path.insert(0, str(ROOT / "ml/eval"))
import mirror as M  # noqa: E402

PRE = ROOT / "models/cache/koelectra-base/pytorch_model.bin"
NO = re.compile(r"^[-\d.) ]+")
LM = 128  # 실제 약관 조항은 길다. 80에서 자르면 "환불하지 않는다" 같은 끝부분을 놓친다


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


def load(name):
    """학습한 모델을 읽는다. blend.json이 있으면 적힌 비율로 여러 모델의 가중치를 섞는다."""
    d = ROOT / "models/trained"
    f = d / name / "blend.json"
    parts = json.loads(f.read_text(encoding="utf8"))["weights"] if f.exists() else {name: 1.0}
    sd, layers = {}, None
    for n, w in parts.items():
        c = torch.load(d / n / "best.pt", weights_only=True)
        layers = c["layers"]
        for k, v in c["model"].items():
            sd[k] = sd.get(k, 0) + v.float() * w if v.is_floating_point() else v
    m = Att(layers)
    m.load_state_dict(sd)
    return m.eval()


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


def split_words(t, r):
    """작은 글씨를 읽을 때 낱말 가운데 끼어드는 띄어쓰기를 흉내 낸다('환불되 지 않습니 다')."""
    p = r.choice((0.04, 0.1, 0.2, 0.35))
    return re.sub(r"(?<=[가-힣])(?=[가-힣])", lambda m: " " if r.random() < p else "", t)


def real_dev():
    """실제 약관 조항 개발용. 정답이 여럿이면 첫째만 쓴다. 범위 밖 문구는 뺀다."""
    from real_clauses import OUT, rows

    return [(t, (k or "none").split()[0]) for _, k, t in rows("dev") if k != OUT]


def press_dev():
    """시정된 약관 개발용. → [(문장, 줄 번호, 위험 조항의 문장인지)]. 범위 밖 조항은 뺀다."""
    from press_clauses import rows

    out = []
    for i, (_, k, old, new) in enumerate(rows("dev")):
        out += [(t, i, True) for t in old if k != "out"] + [(t, i, False) for t in new]
    return out


def measure_press(m, X):
    """위험 조항은 줄 단위로 하나라도 알아채면 맞은 것으로, 고친 뒤 문장은 문장마다 센다."""
    risky = probs(m, [t for t, *_ in X]).argmax(1) != ATT.index("none")
    n = {i for _, i, o in X if o}
    fixed = [bool(q) for q, (_, _, o) in zip(risky, X) if not o]
    seen = {i for q, (_, i, o) in zip(risky, X) if o and q}
    return {"risk_n": len(n), "seen": len(seen), "none_n": len(fixed), "false": sum(fixed)}


def court_dev():
    """판결문에 인용된 실제 임대차·근로 조항 개발용. 범위 밖 조항은 뺀다."""
    from court_clauses import rows

    return [(t, k.split()[0] if k else "none") for _, _, k, t in rows("dev") if k != "out"]


def official():
    """공식 양식(학습 허용분)의 문장. 규칙에 걸리는 문장은 정답이 애매해 뺀다. → (정상 문장, 앞에 붙일 말)"""
    from contract_guard.attention import rule_attention
    from data import real_docs

    S = {}
    for d in real_docs():
        if d["split"] == "train" and d["train_ok"]:
            for x in d["articles"]:
                for t in re.split(r"(?<=다\.)\s+|\n", x["body"][:900]):
                    t = re.sub(r"\s+", " ", t).strip()
                    if 14 <= len(t) <= 220 and rule_attention(t) == "none":
                        S[re.sub(r"\W", "", t)[:50]] = t
    S = [S[k] for k in sorted(S)]
    head = [m[0] for t in S if (m := re.match(r"^.{12,70}?(?:하며|하고|하되|으며)[, ]+", t))]
    return S, head


def measure(m, rows):
    return count(probs(m, [t for t, _ in rows]), [k for _, k in rows])


def score(v, d, *real):
    if real := [e for e in real if e]:  # 실제 약관: 알아챈 비율과 정상 문장을 그대로 둔 비율
        return score(v, d) + sum(e["seen"] / e["risk_n"] - e["false"] / e["none_n"] for e in real)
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
    ap.add_argument("--formal", action="store_true", help="격식체 문구(bank_formal)와 공식 양식 문장을 더한다")
    ap.add_argument("--press", type=int, default=0, help="시정된 약관 문장을 더한다. 위험 문장을 이 수만큼 되풀이한다")
    ap.add_argument(
        "--court", type=int, default=0, help="임대차·근로 문장과 판결문 조항을 더한다. 실제 위험 조항을 이 수만큼 되풀이한다"
    )
    ap.add_argument("--resume", action="store_true", help="state.pt가 있으면 멈춘 곳부터 잇는다. 100 step마다 저장한다")
    ap.add_argument("--init", help="이어서 배울 모델 이름(models/trained)")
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
    real, head, rdev = [], [], None
    if a.formal:
        from bank_formal import formal

        keep += [(t, [], k) for t, k in formal()]
        (real, head), rdev = official(), real_dev()
    pdev = None
    if a.press:
        sys.path.insert(0, str(ROOT / "ml/datasets"))
        from press_train import rows as press_rows

        X = press_rows()
        keep += [(t, [], k) for t, k, _ in X if k != "none"] * a.press + [(t, [], k) for t, k, _ in X if k == "none"]
        pdev = press_dev()
    cdev = None
    if a.court:
        from bank_home_work import home_work

        X = json.load(open(ROOT / "ml/datasets/court_train.json", encoding="utf8"))["train"]
        keep += [(t, [], k) for t, k in home_work()] + [
            (t, [], k) for *_, k, t in X for _ in range(a.court if k != "none" else 2)
        ]
        cdev = court_dev()
    m = Att(a.layers)
    sd = {k[8:]: v for k, v in legacy.load(PRE).items() if k.startswith("electra.")}
    miss = m.enc.load_state_dict(sd, strict=False)
    print("missing", miss.missing_keys[:3], "unexpected", len(miss.unexpected_keys))
    del sd
    if a.init:
        c = torch.load(ROOT / "models/trained" / a.init / "best.pt", weights_only=True)["model"]
        m.load_state_dict({k: v.float() if v.is_floating_point() else v for k, v in c.items()})
        del c
    for q in [m.enc.embeddings, *m.enc.encoder.layer[: a.freeze]]:
        q.requires_grad_(False)
    body = [p for p in m.enc.parameters() if p.requires_grad]
    opt = torch.optim.AdamW([{"params": body, "lr": a.lr}, {"params": m.head.parameters(), "lr": a.lr * 10}], weight_decay=0.01)
    per = (len(keep) + min(a.none, len(plain)) + min(a.none, len(real))) // a.bs + 1
    steps = a.epochs * per
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / 150) * max(0.02, 1 - s / steps))
    ce = nn.CrossEntropyLoss(label_smoothing=0.05)
    print(
        "train",
        len(keep),
        "+",
        min(a.none, len(plain)),
        "of",
        len(plain),
        "official",
        len(real),
        "val",
        len(val),
        "steps",
        steps,
        flush=True,
    )
    s, t0, best, run = 0, time.time(), -9, []
    state, done = OUT / "state.pt", 0
    if not a.bench:
        OUT.mkdir(parents=True, exist_ok=True)
        if a.resume and state.exists():
            c = torch.load(state, weights_only=True)
            m.load_state_dict({k: v.float() for k, v in c["model"].items()}, strict=False)
            sch.load_state_dict(c["sch"])
            done, best = c["step"], c["best"]
            print("resume", done, best, flush=True)
            del c
        else:
            (OUT / "train_log.jsonl").unlink(missing_ok=True)
    for ep in range(a.epochs):
        rows = []
        for t, sp, k in keep + r.sample(plain, min(a.none, len(plain))):
            q, _ = noise(t, sp, r)
            # 문장 끝이 잘리면 방향을 알 수 없으므로 원문을 쓴다
            q = t if len(q.replace(" ", "")) < len(t.replace(" ", "")) - 3 else q
            if head and r.random() < 0.15:  # 앞에 다른 내용이 길게 붙은 조항
                q = r.choice(head) + q
            if a.formal and r.random() < 0.3:
                q = split_words(q, r)
            rows.append((q, k))
        for t in r.sample(real, min(a.none, len(real))):
            rows.append((split_words(t, r) if r.random() < 0.3 else t, "none"))
        r.shuffle(rows)
        bl = []
        for i in range(0, len(rows), a.bs * 30):
            c = sorted(rows[i : i + a.bs * 30], key=lambda x: len(x[0]))
            bl += [c[j : j + a.bs] for j in range(0, len(c), a.bs)]
        r.shuffle(bl)
        for n, b in enumerate(bl, 1):
            if s < done:  # 이어 배울 때: 자료 순서는 그대로 지나간다
                s += 1
                continue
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
            if s % 100 == 0:  # 디스크를 아끼려고 배우는 층만 반정밀도로 남긴다. 옵티마이저의 이동 평균은 이을 때 새로 쌓인다
                w = {k: v.detach().half() for k, v in m.named_parameters() if v.requires_grad}
                c = {"model": w, "sch": sch.state_dict(), "step": s, "best": best}
                torch.save(c, OUT / "state.tmp")
                (OUT / "state.tmp").replace(state)
                del c
            if s % 50 == 0:
                print(s, round(float(np.mean(run[-50:])), 3), f"{(time.time() - t0) / 60:.1f}m", flush=True)
            if n in (len(bl) // 2, len(bl)):
                v, d = measure(m, val), measure(m, dev)
                e = measure(m, rdev) if rdev else None
                g = measure_press(m, pdev) if pdev else None
                h = measure(m, cdev) if cdev else None
                rec = {
                    "step": s,
                    "epoch": ep + 1,
                    "loss": float(np.mean(run)),
                    "min": (time.time() - t0) / 60,
                    "score": score(v, d, e, g, h),
                }
                rec |= {"val": v, "direction_dev": d} | ({"real_dev": e} if e else {}) | ({"press_dev": g} if g else {})
                rec |= {"court_dev": h} if h else {}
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
