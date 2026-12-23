"""숫자 교차 확인의 쓸모: PP-OCR이 숫자를 틀렸을 때 LineNet이 다르게 읽어 알려 주는지, 맞았는데 헛경고를 내는지 센다.

기준값(ocr.UNSURE_LINE, ocr.OWN_SURE)은 검증 글꼴·검증 문장에서 고르고, 결과는 시험 글꼴·시험 문장에서 잰다.
"""

import json
import random
import re
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ml/ocr"), str(ROOT / "backend")]
from render import make  # noqa: E402
from textgen import TextGen, build_charset  # noqa: E402

from contract_guard import ocr  # noqa: E402

N = 4000
GRID = (0.5, 0.7, 0.8, 0.9, 0.95, 0.99, 1.01)  # 1.01은 확신과 상관없이 늘 비교
MISREAD = []


def compare(where, crops, right):
    """[(PP-OCR 숫자가 틀림, 두 인식기의 숫자가 다름, PP-OCR 확신)]. right는 (줄 번호, 숫자열) → 맞는지."""
    A = ocr.recognize(crops)
    B = ocr.recognize_own(crops)
    out = []
    for i, (a, b) in enumerate(zip(A, B)):
        if not ocr.checkable(a[0]):
            continue
        wrong, differ = not right(i, ocr.digits(a[0])), ocr.digits_differ(a[0], b)
        out.append((wrong, differ, min(a[1])))
        if wrong:
            MISREAD.append({"where": where, "ppocr": a[0], "linenet": b[0], "conf": round(min(a[1]), 2), "differ": differ})
    return out


def lines(split):
    g, r = TextGen(split, build_charset(), 99), random.Random(99)
    I, T = [], []
    while len(I) < N:
        t = g.sample()
        if len(re.sub(r"\D", "", t)) < 2:
            continue
        im, _ = make(t, split, ("scan", "photo", "lowres")[len(I) % 3], r)
        if im is not None:
            I.append(cv2.cvtColor(im, cv2.COLOR_GRAY2BGR))
            T.append(ocr.digits(t))
    return compare(split, I, lambda i, d: d == T[i])


def pages(split, n=3):
    """가상 문서 이미지에서 검출한 줄로 같은 것을 잰다. 읽은 숫자가 정답 문서의 어느 줄에도 없으면 틀린 것으로 본다."""
    from eval_runtime import docs
    from render_doc import render_synth

    D, out = {}, []
    for d in docs(split):
        D.setdefault(d["type"], []).append(d)
    for i, d in enumerate(d for v in D.values() for d in v[:n]):
        gold = [ocr.digits(x["text"]) for x in d["lines"]]
        for c in ("scan", "photo"):
            for im, _ in render_synth(d, c, random.Random(300 + i))[0]:
                a = np.array(im)
                a = a if a.ndim == 3 else np.stack([a] * 3, -1)
                C = [x for q in ocr.detect(a) if (x := ocr.crop(a, q)) is not None]
                out += compare(f"page_{split}", C, lambda _, d, g=gold: any(d in x for x in g))
    return out


def table(R):
    bad, ok = [x for x in R if x[0]], [x for x in R if not x[0]]
    f = lambda xs, t: sum(x[1] and x[2] < t for x in xs)  # noqa: E731
    return {
        "lines": len(R),
        "ppocr_digit_errors": len(bad),
        "by_ppocr_conf_below": {
            str(t): {"caught": f(bad, t), "false_alarm": f(ok, t), "false_alarm_rate": round(f(ok, t) / max(1, len(ok)), 4)}
            for t in GRID
        },
    }


if __name__ == "__main__":
    R = {"chosen": {"ppocr_conf_below": ocr.UNSURE_LINE, "linenet_digit_conf_from": ocr.OWN_SURE}}
    R |= {sp: table(lines(sp)) for sp in ("val", "test")}
    R |= {f"page_{sp}": table(pages(sp)) for sp in ("val", "test")}
    R["misread"] = MISREAD
    (ROOT / "docs/results/ocr/crosscheck.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf8")
    print(*MISREAD, sep="\n")
    for sp in ("val", "test", "page_val", "page_test"):
        print(sp, R[sp]["lines"], R[sp]["ppocr_digit_errors"])
        for t, v in R[sp]["by_ppocr_conf_below"].items():
            print("  ", t, v)
