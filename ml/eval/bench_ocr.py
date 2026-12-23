"""같은 줄 이미지로 OCR 인식기를 비교한다. 검출 단계는 모두 같은 잘린 줄을 쓰므로 순수 인식 성능이다.

python ml/eval/bench_ocr.py make                 # 시험 이미지 고정(시험용 글꼴·시험용 문서 계열)
python ml/eval/bench_ocr.py run <engine>          # 엔진마다 별도 프로세스로 실행(메모리 측정)
python ml/eval/bench_ocr.py table                # 결과 합치기
"""

import json
import random
import re
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ml/ocr"), str(ROOT / "backend")]
SET = ROOT / "data/cache/ocr_bench.npz"
OUT = ROOT / "docs/results/ocr"
N = 240
CONDS = ["clean", "scan", "photo", "lowres"]
ENGINES = ["tesseract_fast", "tesseract_best", "easyocr", "ppocrv5", "linenet"]


def handwriting(n, r):
    """실제 사람이 쓴 필기 획(CC BY-SA 4.0)을 이미지로 그린다. 학습에는 쓰지 않는다."""
    import cv2
    import pyarrow.parquet as pq

    t = pq.read_table(ROOT / "data/raw/handwriting.parquet", columns=["text", "strokes", "writer_id"]).to_pylist()
    r.shuffle(t)
    out = []
    for x in t:
        if len(out) >= n:
            break
        P = [np.array([s["x"], s["y"]], float).T for s in x["strokes"] if len(s["x"])]
        if not P or not re.search("[가-힣]", x["text"]):
            continue
        a = np.concatenate(P)
        lo, hi = a.min(0), a.max(0)
        s = 52 / max(1e-6, hi[1] - lo[1])
        w = int((hi[0] - lo[0]) * s) + 16
        if not 20 < w < 2400:
            continue
        im = np.full((68, w), 255, np.uint8)
        for p in P:
            cv2.polylines(im, [np.round((p - lo) * s + 8).astype(int)], False, 30, 2, cv2.LINE_AA)
        out.append((im, x["text"].strip()))
    return out


def make_set():
    from render import make
    from textgen import TextGen, build_charset

    g, r = TextGen("test", build_charset(), 777), random.Random(777)
    I, T, C = [], [], []
    texts = [t for t in (g.sample() for _ in range(N * 3)) if len(t) >= 3]
    for c in CONDS:  # 네 조건 모두 같은 문장을 쓴다
        k = 0
        for t in texts:
            if k == N:
                break
            im, _ = make(t, "test", c, r)
            if im is not None:
                I.append(im)
                T.append(t)
                C.append(c)
                k += 1
    for im, t in handwriting(N, r):
        I.append(im)
        T.append(t)
        C.append("handwriting")
    off = np.cumsum([0] + [i.size for i in I])
    np.savez_compressed(
        SET,
        data=np.concatenate([i.ravel() for i in I]),
        off=off,
        shape=np.array([i.shape for i in I]),
        text=np.array(T),
        cond=np.array(C),
    )
    print(len(I))


def load():
    z = np.load(SET)
    d, o, s = z["data"], z["off"], z["shape"]
    return [d[o[i] : o[i + 1]].reshape(s[i]) for i in range(len(s))], z["text"].tolist(), z["cond"].tolist()


def engine(name):
    import cv2

    if name.startswith("tesseract"):
        import tesserocr
        from PIL import Image

        api = tesserocr.PyTessBaseAPI(
            path=str(ROOT / "models/cache/tessdata"),
            lang="kor" if name.endswith("fast") else "kor_best",
            psm=tesserocr.PSM.SINGLE_LINE,
        )

        def f(im):
            api.SetImage(Image.fromarray(cv2.copyMakeBorder(im, 10, 10, 10, 10, cv2.BORDER_REPLICATE)))
            return api.GetUTF8Text().strip()

        return f
    if name == "easyocr":
        import easyocr

        d = ROOT / "models/cache/easyocr"
        d.mkdir(exist_ok=True)
        R = easyocr.Reader(
            ["ko", "en"],
            gpu=False,
            detector=False,
            model_storage_directory=str(d),
            user_network_directory=str(d),
            verbose=False,
            quantize=False,
        )

        def f(im):
            h, w = im.shape
            return " ".join(x[1] for x in R.recognize(im, horizontal_list=[[0, w, 0, h]], free_list=[], batch_size=1))

        return f
    from contract_guard import ocr

    fn = ocr.recognize if name == "ppocrv5" else ocr.recognize_own
    return lambda im: fn([cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)])[0][0]


EQ = str.maketrans(
    {
        "ㆍ": "·",
        "・": "·",
        "∙": "·",
        "•": "·",
        "￦": "₩",
        "「": "[",
        "」": "]",
        "『": "[",
        "』": "]",
        "【": "[",
        "】": "]",
        "○": "O",
        "〇": "O",
        "−": "-",
        "–": "-",
        "—": "-",
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "`": "'",
    }
)


def eq(s):
    """모든 엔진과 정답에 똑같이 적용하는 표기 통일. 모양이 같은 기호의 코드 차이만 없앤다."""
    s = s.translate(EQ).replace("㎡", "m2").replace("m²", "m2")
    return re.sub(r"(?<![A-Za-z])[wW\\](?=\s?\d)", "₩", re.sub(r"\s*·\s*", "·", s))


def score(P, T):
    P, T = [eq(x) for x in P], [eq(x) for x in T]
    from rapidfuzz.distance import Levenshtein as L

    ns = lambda s: re.sub(r"\s", "", s)
    dg = lambda s: re.findall(r"\d+", re.sub(r"(?<=\d)[,.\s](?=\d{3})", "", s))
    num = [i for i, t in enumerate(T) if re.search(r"\d", t)]
    am = [i for i, t in enumerate(T) if re.search(r"\d{1,3}(,\d{3})+", t)]

    amt = lambda s: (re.findall(r"\d{1,3}(?:[,.]\d{3})+", re.sub(r"(?<=\d)\s*([,.])\s*(?=\d)", r"\1", s)) or [""])[0].replace(
        ".", ","
    )
    return {
        "cer": sum(L.distance(ns(a), ns(b)) for a, b in zip(P, T)) / sum(len(ns(b)) for b in T),
        "cer_space": sum(L.distance(a, b) for a, b in zip(P, T)) / sum(len(b) for b in T),
        "wer": sum(L.distance(a.split(), b.split()) for a, b in zip(P, T)) / sum(len(b.split()) for b in T),
        "line_exact": float(np.mean([ns(a) == ns(b) for a, b in zip(P, T)])),
        "digits_exact": float(np.mean([dg(P[i]) == dg(T[i]) for i in num])) if num else None,
        "amount_exact": float(np.mean([amt(P[i]) == amt(T[i]) for i in am])) if am else None,
        "n": len(T),
        "n_digits": len(num),
        "n_amount": len(am),
    }


def run(name):
    import psutil

    I, T, C = load()
    base = psutil.Process().memory_info().rss
    f = engine(name)
    f(I[0])
    P, ms = [], []
    for im in I:
        t = time.perf_counter()
        P.append(f(im))
        ms.append((time.perf_counter() - t) * 1000)
    (ROOT / f"data/cache/ocr_pred_{name}.json").write_text(
        json.dumps({"pred": P, "ms": ms, "ram": (psutil.Process().memory_info().rss - base) / 2**20}, ensure_ascii=False),
        encoding="utf8",
    )
    report(name)


def report(name):
    I, T, C = load()
    z = json.loads((ROOT / f"data/cache/ocr_pred_{name}.json").read_text(encoding="utf8"))
    P, ms = z["pred"], z["ms"]
    R = {
        "engine": name,
        "ms_p50": float(np.percentile(ms, 50)),
        "ms_p95": float(np.percentile(ms, 95)),
        "ram_mb": z["ram"],
        "cond": {c: score([p for p, x in zip(P, C) if x == c], [t for t, x in zip(T, C) if x == c]) for c in dict.fromkeys(C)},
    }
    k = [i for i, x in enumerate(C) if x in CONDS]
    R["printed"] = score([P[i] for i in k], [T[i] for i in k])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf8")
    (OUT / f"{name}_errors.json").write_text(
        json.dumps(
            [
                {"cond": c, "true": t, "pred": p}
                for p, t, c in zip(P, T, C)
                if re.sub(r"\s", "", eq(p)) != re.sub(r"\s", "", eq(t))
            ][:120],
            ensure_ascii=False,
            indent=0,
        ),
        encoding="utf8",
    )
    print(
        name,
        {k: round(v, 4) if isinstance(v, float) else v for k, v in R["printed"].items()},
        {c: round(v["cer"], 4) for c, v in R["cond"].items()},
        round(R["ms_p50"], 1),
        round(R["ram_mb"]),
    )


def table():
    for e in ENGINES:
        f = OUT / f"{e}.json"
        if f.exists():
            r = json.loads(f.read_text(encoding="utf8"))
            print(
                e,
                *(f"{c}:{v['cer']:.4f}" for c, v in r["cond"].items()),
                f"printed {r['printed']['cer']:.4f} amt {r['printed']['amount_exact']:.3f} {r['ms_p50']:.1f}ms",
            )


def latency(n=100):
    """정확도 실행은 서로 다른 시각에 돌았으므로 지연은 같은 줄 n개로 엔진을 번갈아 재서 비교한다."""
    import psutil

    I, T, C = load()
    ix = [i for i, c in enumerate(C) if c in CONDS][::9][:n]
    have = [e for e in ENGINES if (ROOT / f"data/cache/ocr_pred_{e}.json").exists()]
    F = {e: engine(e) for e in have}
    ms = {e: [] for e in have}
    for f in F.values():
        f(I[ix[0]])
    for i in ix:
        for e in have:
            t = time.perf_counter()
            F[e](I[i])
            ms[e].append((time.perf_counter() - t) * 1000)
    r = {
        "n": len(ix),
        "cpu_percent_before": psutil.cpu_percent(2),
        "ms": {
            e: {"p50": round(float(np.percentile(v, 50)), 1), "p95": round(float(np.percentile(v, 95)), 1)} for e, v in ms.items()
        },
    }
    (OUT / "latency.json").write_text(json.dumps(r, indent=1), encoding="utf8")
    print(r)


if __name__ == "__main__":
    {"make": make_set, "table": table, "latency": latency}.get(sys.argv[1], lambda: run(sys.argv[2]))()
