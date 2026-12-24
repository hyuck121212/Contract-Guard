"""띄어쓰기 복원 임계값을 검증 폰트·검증 문장으로 고른다."""

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ml/ocr"), str(ROOT / "backend")]
import cv2
from render import make
from textgen import TextGen, build_charset
from contract_guard import ocr

g = TextGen("val", build_charset(), 99)
r = random.Random(5)
T, C = [], []
while len(T) < 160:
    s = g.sample(30)
    if s.count(" ") < 1:
        continue
    im, _ = make(s, "val", ["clean", "scan", "photo"][len(T) % 3], r)
    if im is not None:
        T.append(s)
        C.append(cv2.cvtColor(im, cv2.COLOR_GRAY2BGR))


def sp(s):
    o, k = set(), 0
    for c in s:
        if c == " ":
            o.add(k)
        else:
            k += 1
    return o


for gap in ("없음", None, 0.26, 0.3, 0.34, 0.38, 0.42):  # None은 줄마다 기준을 찾는 방식(서비스)
    if gap != "없음":
        ocr.respace.__defaults__ = (gap,)
    P = [x[:2] for x in ocr.recognize(C, space=gap != "없음")]
    tp = fp = fn = 0
    for t, (p, _) in zip(T, P):
        if t.replace(" ", "") != p.replace(" ", ""):
            continue
        a, b = sp(t), sp(p)
        tp += len(a & b)
        fp += len(b - a)
        fn += len(a - b)
    print(gap, "spacing P %.3f R %.3f F1 %.3f" % (tp / max(1, tp + fp), tp / max(1, tp + fn), 2 * tp / max(1, 2 * tp + fp + fn)))
