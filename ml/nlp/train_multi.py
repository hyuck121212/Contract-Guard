"""KoELECTRA-small 미세조정(다중 과제): 문서 유형 + 조항 분류 + 확인 개념 + 필드 BIO 태깅.

줄 단위 배치 3번마다 문서 단위 배치 1번을 섞는다. 검증 점수 평균이 가장 높은 체크포인트를 저장한다.
"""

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import f1_score
from tokenizers import BertWordPieceTokenizer
from transformers import ElectraConfig, ElectraModel

sys.path.insert(0, str(Path(__file__).parent))
from data import ATT, BIO, CLAUSE, DOC, ROOT, doc_sets, line_sets  # noqa: E402

PRE = ROOT / "models/cache/koelectra"
OUT = ROOT / "models/trained/multitask"
TOK = BertWordPieceTokenizer(str(PRE / "vocab.txt"), lowercase=False)
LM, DM = 80, 256


class Multi(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.enc = ElectraModel(cfg)
        h = cfg.hidden_size
        self.drop = nn.Dropout(0.1)
        self.doc = nn.Sequential(nn.Linear(h, h), nn.Tanh(), nn.Linear(h, len(DOC)))
        self.clause = nn.Linear(h * 2, len(CLAUSE))
        self.att = nn.Sequential(nn.Linear(h * 2, h), nn.Tanh(), nn.Linear(h, len(ATT)))
        self.bio = nn.Linear(h, len(BIO))

    def forward(self, ids, mask):
        x = self.drop(self.enc(input_ids=ids, attention_mask=mask).last_hidden_state)
        m = mask.unsqueeze(-1).float()
        mean = (x * m).sum(1) / m.sum(1).clamp(min=1)
        c = torch.cat([x[:, 0], mean], 1)
        return self.doc(mean), self.clause(c), self.att(c), self.bio(x)


def encode(texts, maxlen):
    es = [TOK.encode(t) for t in texts]
    n = min(maxlen, max(len(e.ids) for e in es))
    ids = np.zeros((len(es), n), np.int64)
    mask = np.zeros_like(ids)
    for i, e in enumerate(es):
        k = e.ids[:n]
        if len(e.ids) > n:
            k[-1] = 3
        ids[i, : len(k)] = k
        mask[i, : len(k)] = 1
    return torch.from_numpy(ids), torch.from_numpy(mask), es


def despace(text, spans, r, p=None):
    """OCR이 띄어쓰기를 빠뜨리거나 잘못 넣는 현상 모사. 필드 위치를 함께 옮긴다."""
    p = p if p is not None else r.choice([1.0, 1.0, 0.7, 0.3])
    out, mp = "", []
    for i, ch in enumerate(text):
        mp.append(len(out))
        if ch == " " and r.random() < p:
            continue
        out += ch
        if p < 1 and r.random() < 0.02:
            out += " "
    mp.append(len(out))
    return out, [[mp[a], mp[b], k] for a, b, k in spans]


def noise(text, spans, r):
    """OCR 오류 모사(치환·공백 삭제)와 줄바꿈으로 잘린 줄 모사. 길이를 보존해 필드 위치를 유지한다."""
    if len(text) > 24 and r.random() < 0.15:
        c = r.randint(10, len(text) - 6)
        if not any(a < c < b for a, b, _ in spans):
            text, spans = (
                (text[:c], [s for s in spans if s[1] <= c])
                if r.random() < 0.5
                else (text[c:], [[a - c, b - c, k] for a, b, k in spans if a >= c])
            )
    if r.random() < 0.2:
        conf = {
            "0": "O",
            "1": "l",
            ",": ".",
            ".": ",",
            "을": "올",
            "임": "일",
            "금": "급",
            "원": "윈",
            "계": "게",
            ":": " ",
            "일": "임",
        }
        t = list(text)
        for i, ch in enumerate(t):
            if r.random() < 0.05:
                t[i] = conf.get(ch, ch)
        text = "".join(t)
    return despace(text, spans, r) if r.random() < 0.45 else (text, spans)


def tags(e, spans, n):
    y = [-100] * n
    for i, (a, b) in enumerate(e.offsets[:n]):
        if a == b:
            continue
        y[i] = 0
        for s, t, k in spans:
            if a < t and b > s:
                y[i] = BIO.index(("B-" if a <= s else "I-") + k)
    return y


def line_batch(b, r=None):
    if r:
        q = [noise(x[0], x[1], r) for x in b]
        # 문장 끝이 잘리면 "할 수 있다"와 "할 수 없다"를 구분할 수 없으므로 확인 필요 여부는 가르치지 않는다
        cut = [len(t.replace(" ", "")) < len(x[0].replace(" ", "")) - 3 for (t, _), x in zip(q, b)]
        b = [(t, sp, x[2], None if c else x[3], *x[4:]) for (t, sp), x, c in zip(q, b, cut)]
    ids, mask, es = encode([x[0] for x in b], LM)
    n = ids.shape[1]
    y = torch.tensor([tags(e, x[1], n) if x[4] == "syn" else [-100] * n for e, x in zip(es, b)])
    g = lambda i, V: torch.tensor([V.index(x[i]) if x[i] is not None else -100 for x in b])
    return ids, mask, g(2, CLAUSE), g(3, ATT), y


def to_spans(e, lab, text):
    out, cur = [], None
    for (a, b), l in zip(e.offsets, lab):
        if a == b:
            continue
        k = BIO[l]
        if k == "O":
            cur = None
        elif k[0] == "B" or cur is None or cur[2] != k[2:]:
            cur = [a, b, k[2:]]
            out.append(cur)
        else:
            cur[1] = b
    return {(k, re.sub(r"[\s.]", "", text[a:b])) for a, b, k in out}


@torch.no_grad()
def direction(m, split="dev"):
    """새로 쓴 위험·보호 문장 48개씩으로 방향을 구분하는지 잰다. 균형 점수 = (위험을 찾은 비율 + 보호를 그냥 둔 비율) / 2"""
    sys.path.insert(0, str(ROOT / "ml/eval"))
    import mirror as M

    m.eval()
    f = lambda X: [ATT[int(k)] for k in m(*encode(X, LM)[:2])[2].argmax(-1)]
    d, _ = M.score(*((M.RISK_DEV, M.DEV) if split == "dev" else (M.RISK_HOLD, M.HOLD)), f)
    m.train()
    return d | {"balanced": (d["hit"] / d["risk_n"] + 1 - d["wrong_flags"] / d["safe_n"]) / 2}


@torch.no_grad()
def evaluate(m, D, L):
    m.eval()
    R = {}
    if D:
        p = []
        for i in range(0, len(D), 16):
            p += m(*encode([x[0][:1500] for x in D[i : i + 16]], DM)[:2])[0].argmax(1).tolist()
        y = [DOC.index(x[1]) for x in D]
        R["doc_acc"] = float(np.mean(np.array(p) == y))
        R["doc_f1"] = f1_score(y, p, average="macro", labels=sorted(set(y)), zero_division=0)
        R["doc_errors"] = [(x[2], x[1], DOC[q]) for x, q in zip(D, p) if DOC[q] != x[1]][:12]
    if L:
        L = sorted(L, key=lambda x: len(x[0]))
        C, A, tp, fp, fn = [], [], 0, 0, 0
        for i in range(0, len(L), 64):
            b = L[i : i + 64]
            ids, mask, es = encode([x[0] for x in b], LM)
            _, c, a, t = m(ids, mask)
            C += [CLAUSE[k] for k in c.argmax(1)]
            A += [ATT[k] for k in a.argmax(1)]
            t = t.argmax(-1)
            for x, e, l in zip(b, es, t.tolist()):
                if x[4] == "syn":
                    g = {(k, re.sub(r"[\s.]", "", x[0][s:u])) for s, u, k in x[1]}
                    q = to_spans(e, l, x[0])
                    tp += len(g & q)
                    fp += len(q - g)
                    fn += len(g - q)
        yc = [x[2] for x in L]
        R["clause_acc"] = float(np.mean([a == b for a, b in zip(C, yc)]))
        R["clause_f1"] = f1_score(yc, C, average="macro", labels=sorted(set(yc)), zero_division=0)
        if L[0][3] is not None:
            y = [x[3] for x in L]
            pos = [i for i, v in enumerate(y) if v != "none"]
            al = [i for i, v in enumerate(A) if v != "none"]
            hit = sum(A[i] == y[i] for i in pos)
            R |= {
                "att_recall": hit / len(pos),
                "att_precision": hit / max(1, len(al)),
                "att_miss_any": sum(A[i] == "none" for i in pos) / len(pos),
                "att_macro_f1": f1_score(y, A, average="macro", labels=sorted(set(y)), zero_division=0),
                "span_p": tp / max(1, tp + fp),
                "span_r": tp / max(1, tp + fn),
                "span_f1": 2 * tp / max(1, 2 * tp + fp + fn),
                "att_misses": sorted({(L[i][0][:60], y[i], A[i]) for i in pos if A[i] != y[i]})[:20],
            }
        else:
            R["flag_rate"] = sum(a != "none" for a in A) / len(A)
            R["n"] = len(A)
    m.train()
    return R


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--layers", type=int, default=6)
    ap.add_argument("--syn", type=int, default=10000)
    ap.add_argument("--bench", type=int, default=0)
    ap.add_argument("--real", type=int, default=1, help="공식 양식 조항 반복 횟수")
    ap.add_argument("--real-docs", type=int, default=0, help="문서 배치 8개 중 공식 양식 수")
    ap.add_argument("--out", default="multitask")
    ap.add_argument("--init", default="", help="이어서 학습할 모델 이름. 비우면 KoELECTRA에서 시작")
    ap.add_argument("--no-mirror", action="store_true", help="방향이 반대인 문장을 빼고 학습(2차 실험 재현)")
    a = ap.parse_args()
    OUT = ROOT / "models/trained" / a.out
    torch.set_num_threads(a.threads)
    torch.manual_seed(11)
    r = random.Random(11)
    OUT.mkdir(parents=True, exist_ok=True)
    D, L = doc_sets(), line_sets(mirror=not a.no_mirror)
    cfg = ElectraConfig.from_pretrained(PRE)
    cfg.num_hidden_layers = a.layers
    m = Multi(cfg)
    syn = [x for x in L["train"] if x[4] == "syn"]
    L["train"] = (
        r.sample(syn, min(len(syn), a.syn))
        + [x for x in L["train"] if x[4] in ("aug", "mirror")]
        + [x for x in L["train"] if x[4] == "real"] * a.real
    )
    RD = [x for x in D["train"] if not x[2].startswith(("syn-", "layout-", "law-"))]
    sd = {
        k.removeprefix("electra."): v
        for k, v in torch.load(PRE / "pytorch_model.bin", weights_only=True).items()
        if k.startswith("electra.")
    }
    miss = m.enc.load_state_dict(sd, strict=False)
    print("pretrained missing", miss.missing_keys[:3], "unexpected", len(miss.unexpected_keys))
    if a.init:
        m.load_state_dict(torch.load(ROOT / "models/trained" / a.init / "best.pt", weights_only=True)["model"])
        print("init", a.init)
    head = [p for n, p in m.named_parameters() if not n.startswith("enc.")]
    opt = torch.optim.AdamW([{"params": m.enc.parameters(), "lr": a.lr}, {"params": head, "lr": a.lr * 8}], weight_decay=0.01)
    steps = a.epochs * (len(L["train"]) // a.bs + 1)
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / 150) * max(0.03, 1 - s / steps))
    ce = nn.CrossEntropyLoss(ignore_index=-100)
    s, t0, best, run = 0, time.time(), -1, []
    print("lines", len(L["train"]), "docs", len(D["train"]), "steps", steps, flush=True)
    for ep in range(a.epochs):
        o = list(range(len(L["train"])))
        r.shuffle(o)
        bl = []
        for i in range(0, len(o), a.bs * 30):
            c = sorted(o[i : i + a.bs * 30], key=lambda j: len(L["train"][j][0]))
            bl += [c[j : j + a.bs] for j in range(0, len(c), a.bs)]
        r.shuffle(bl)
        for b in bl:
            ids, mask, c, at, y = line_batch([L["train"][j] for j in b], r)
            _, pc, pa, pb = m(ids, mask)
            loss = (
                (ce(pc, c) if (c >= 0).any() else 0)
                + (1.5 * ce(pa, at) if (at >= 0).any() else 0)
                + (3 * ce(pb.flatten(0, 1), y.flatten()) if (y >= 0).any() else 0)
            )
            if s % 3 == 0:
                q = r.sample(D["train"], 8 - a.real_docs) + r.sample(RD, a.real_docs)
                tx = []
                for x in q:
                    ls = x[0].split("\n")
                    if r.random() < 0.5:
                        ls = ls[1:]  # 제목에만 의존하지 않도록 절반은 제목을 뺀다
                    if r.random() < 0.3 and len(ls) > 8:
                        k = r.randint(0, len(ls) // 3)
                        ls = ls[k:]
                    z = "\n".join(ls)[:1500]
                    tx.append(z.replace(" ", "") if r.random() < 0.4 else z)
                loss = loss + ce(m(*encode(tx, DM)[:2])[0], torch.tensor([DOC.index(x[1]) for x in q]))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(m.parameters(), 1.0)
            opt.step()
            sch.step()
            s += 1
            run.append(loss.item())
            if a.bench and s >= a.bench:
                print(f"{(time.time() - t0) / s:.3f}s/step")
                sys.exit()
            if s % 200 == 0:
                print(s, round(float(np.mean(run[-200:])), 3), f"{(time.time() - t0) / 60:.1f}m", flush=True)
        v = evaluate(m, D["val"], L["val"])
        dr = direction(m)
        sc = np.mean([v["doc_f1"], v["clause_f1"], v["att_macro_f1"], v["span_f1"], dr["balanced"]])
        rec = {"epoch": ep + 1, "loss": float(np.mean(run)), "min": (time.time() - t0) / 60, "score": float(sc)} | {
            k: x for k, x in v.items() if isinstance(x, float)
        }
        rec["direction_dev"] = dr
        run = []
        print(json.dumps(rec), flush=True)
        open(OUT / "train_log.jsonl", "a").write(json.dumps(rec) + "\n")
        if sc > best:
            best = sc
            torch.save(
                {"model": m.state_dict(), "doc": DOC, "clause": CLAUSE, "att": ATT, "bio": BIO, "layers": a.layers},
                OUT / "best.pt",
            )
    m.load_state_dict(torch.load(OUT / "best.pt", weights_only=True)["model"])
    ns = lambda k: ([(x[0].replace(" ", ""), *x[1:]) for x in D[k]], [(*despace(x[0], x[1], r, 1.0), *x[2:]) for x in L[k]])
    R = {k: evaluate(m, D[k], L[k]) for k in ("val", "test", "real_test")} | {
        k + "_nospace": evaluate(m, *ns(k)) for k in ("test", "real_test")
    }
    R["direction"] = {k: direction(m, k) for k in ("dev", "holdout")}
    (OUT / "metrics.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf8")
    print(json.dumps(R, ensure_ascii=False))
