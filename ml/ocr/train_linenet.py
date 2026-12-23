"""LineNet(CNN+CTC) 학습. 중단 후 --resume으로 이어서 학습할 수 있다. 검증 CER이 가장 낮은 체크포인트를 best.pt로 저장한다."""

import argparse
import glob
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).parent))
from linenet import LineNet, decode
from textgen import build_charset

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/cache/ocr_lines"
OUT = ROOT / "models/trained/linenet"


class Shards:
    def __init__(self, split, cs):
        self.idx = {c: i + 1 for i, c in enumerate(cs)}
        self.items, self.split, self.seen = [], split, set()
        self.refresh()

    def refresh(self):  # 학습 도중 추가 생성된 샤드를 반영
        for f in sorted(glob.glob(str(DATA / f"{self.split}32_*.npz"))):
            if f in self.seen:
                continue
            try:
                z = np.load(f)
                d, off, tx = z["data"], z["off"], z["text"]
            except Exception:
                continue
            self.seen.add(f)
            self.items += [(d, int(off[i]), int(off[i + 1]), str(tx[i])) for i in range(len(tx))]

    def batches(self, bs, seed, maxw=640):
        r = random.Random(seed)
        o = list(range(len(self.items)))
        r.shuffle(o)
        for s in range(0, len(o) - 1, bs * 40):
            chunk = sorted(o[s : s + bs * 40], key=lambda i: self.items[i][2] - self.items[i][1])
            bb = [chunk[j : j + bs] for j in range(0, len(chunk), bs)]
            r.shuffle(bb)
            for b in bb:
                yield self.collate([self.items[i] for i in b])

    def collate(self, it):
        W = max(8, max(b - a for _, a, b, _ in it))
        W = (W + 7) // 8 * 8
        x = np.full((len(it), 1, 32, W), 255, np.uint8)
        for i, (d, a, b, _) in enumerate(it):
            x[i, 0, :, : b - a] = d[:, a:b]
        y = [[self.idx[c] for c in t] for *_, t in it]
        return torch.from_numpy(x).float().div_(127.5).sub_(1), [b - a for _, a, b, _ in it], y, [t for *_, t in it]


def cer(pairs):
    from rapidfuzz.distance import Levenshtein as L

    return sum(L.distance(a, b) for a, b in pairs) / max(1, sum(len(b) for _, b in pairs))


@torch.no_grad()
def evaluate(m, ds, cs, limit=1200):
    m.eval()
    P = []
    for x, w, _, t in ds.batches(48, 0):
        P += [(a, b) for (a, _), b in zip(decode(m(x), cs, w), t)]
        if len(P) >= limit:
            break
    m.train()
    return cer(P), sum(a == b for a, b in P) / len(P), P[:4]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--iters", type=int, default=20000)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--threads", type=int, default=5)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--bench", type=int, default=0)
    ap.add_argument("--every", type=int, default=1000)
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    torch.manual_seed(7)
    cs = build_charset()
    m = LineNet(len(cs)).to(memory_format=torch.channels_last)
    tr, va = Shards("train", cs), Shards("val", cs)
    opt = torch.optim.AdamW(m.parameters(), a.lr, weight_decay=1e-4)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=a.iters + 1, pct_start=0.08)
    ctc = torch.nn.CTCLoss(zero_infinity=True)
    it, best, ep, el = 0, 9.0, 0, 0.0
    OUT.mkdir(parents=True, exist_ok=True)
    if a.resume and (OUT / "last.pt").exists():
        s = torch.load(OUT / "last.pt", weights_only=True)
        m.load_state_dict(s["model"])
        opt.load_state_dict(s["opt"])
        it, best, ep, el = s["it"], s["best"], s["ep"], s["elapsed"]
        if s["sch"]["total_steps"] == a.iters + 1:
            sch.load_state_dict(s["sch"])
        else:  # 학습 횟수를 바꿔 이어 가면 학습률 일정을 새 횟수에 맞춘다
            sch = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=a.iters + 1, pct_start=0.08, last_epoch=it)
    print("params", sum(p.numel() for p in m.parameters()), "train", len(tr.items), "val", len(va.items), flush=True)
    t0, run = time.time() - el, []
    while it < a.iters:
        ep += 1
        tr.refresh()
        for x, w, y, _ in tr.batches(a.bs, ep):
            lp = m(x.to(memory_format=torch.channels_last)).log_softmax(-1).permute(1, 0, 2)
            il = torch.tensor([min(lp.shape[0], (v + 3) // 4) for v in w])
            tl = torch.tensor([len(v) for v in y])
            loss = ctc(lp, torch.tensor([c for v in y for c in v]), il, tl)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(m.parameters(), 5.0)
            opt.step()
            sch.step()
            it += 1
            run.append(loss.item())
            if a.bench and it >= a.bench:
                print(f"{(time.time() - t0) / it:.3f}s/it loss {np.mean(run[-20:]):.3f}")
                sys.exit()
            if it % a.every == 0 or it == a.iters:
                c, acc, ex = evaluate(m, va, cs)
                rec = {
                    "it": it,
                    "epoch": ep,
                    "loss": round(float(np.mean(run)), 4),
                    "val_cer": round(c, 4),
                    "val_line_acc": round(acc, 4),
                    "train_lines": len(tr.items),
                    "min": round((time.time() - t0) / 60, 1),
                }
                run = []
                with open(OUT / "train_log.jsonl", "a", encoding="utf8") as f:
                    f.write(json.dumps(rec) + "\n")
                print(rec, ex[0], flush=True)
                if c < best:
                    best = c
                    torch.save({"model": m.state_dict(), "charset": cs, "it": it, "val_cer": c}, OUT / "best.pt")
                torch.save(
                    {
                        "model": m.state_dict(),
                        "opt": opt.state_dict(),
                        "sch": sch.state_dict(),
                        "it": it,
                        "best": best,
                        "ep": ep,
                        "elapsed": time.time() - t0,
                    },
                    OUT / "last.pt",
                )
            if it >= a.iters:
                break
