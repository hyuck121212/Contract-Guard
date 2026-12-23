"""학습 줄 이미지를 샤드로 미리 만든다. 프로세스 3개로 나눠 실행한다."""

import argparse
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from render import make, to_height
from textgen import TextGen, build_charset

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/cache/ocr_lines"


def shard(a):
    split, k, n, H = a
    cs = build_charset()
    g, r = TextGen(split, cs, k), random.Random(1000 * k + len(split))
    imgs, txt = [], []
    while len(txt) < n:
        s = g.sample()
        im, _ = make(s, split, "mix", r)
        if im is not None and im.shape[0] > 6:
            im = to_height(im, H, 640 * H // 32)
            imgs.append(im)
            txt.append(s)
    off = np.cumsum([0] + [i.shape[1] for i in imgs])
    np.savez(OUT / f"{split}{H}_{k:03d}.npz", data=np.concatenate(imgs, 1), off=off, text=np.array(txt))
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="train")
    ap.add_argument("--n", type=int, default=5000)
    ap.add_argument("--shards", type=int, default=12)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--H", type=int, default=32)
    ap.add_argument("--procs", type=int, default=3)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    t = time.time()
    with ProcessPoolExecutor(a.procs) as ex:
        n = sum(ex.map(shard, [(a.split, k, a.n, a.H) for k in range(a.start, a.start + a.shards)]))
    print(a.split, n, "lines", f"{time.time() - t:.0f}s")
