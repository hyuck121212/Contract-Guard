"""로컬 OCR: DB 검출기 + CTC 인식기(ONNX). 직접 학습한 LineNet은 숫자 교차 확인(또는 단독 인식)에 쓴다."""

import re
import threading
import unicodedata
from functools import lru_cache

import cv2
import numpy as np
import onnxruntime as ort
import pyclipper

from .config import MODELS
from .normalize import fix_separators

LOCK = threading.Lock()


def _sess(name, threads=4):
    o = ort.SessionOptions()
    o.intra_op_num_threads = threads
    o.inter_op_num_threads = 1
    return ort.InferenceSession(str(MODELS / name), o, providers=["CPUExecutionProvider"])


def infer(sess, feed):
    """추론 뒤 남은 메모리를 돌려준다. 쪽마다 크기가 달라 그대로 두면 1.7GB까지 쌓인다."""
    r = ort.RunOptions()
    r.add_run_config_entry("memory.enable_memory_arena_shrinkage", "cpu:0")
    return sess.run(None, feed, r)


@lru_cache(maxsize=1)
def det_sess():
    return _sess("ch_PP-OCRv5_det_mobile.onnx")


@lru_cache(maxsize=1)
def rec_sess():
    s = _sess("korean_PP-OCRv5_rec_mobile.onnx")
    ch = s.get_modelmeta().custom_metadata_map["character"].split("\n")
    n = s.get_outputs()[0].shape[-1]
    chars = [""] + ch
    return s, [""] + [c or " " for c in (chars + [" "] * n)[1:n]]  # 글자표의 빈 항목은 띄어쓰기다


@lru_cache(maxsize=1)
def own_sess():
    f = MODELS / "linenet.onnx"
    if not f.exists():
        return None
    return _sess("linenet.onnx", 2), [""] + list((MODELS / "linenet_charset.txt").read_text(encoding="utf8"))


def detect(bgr, limit=1280, thr=0.3, box_thr=0.55, unclip=1.6):
    h, w = bgr.shape[:2]
    r = min(1.0, limit / max(h, w)) if max(h, w) > limit else max(1.0, min(2.0, 736 / min(h, w)) if min(h, w) < 736 else 1.0)
    H, W = max(32, round(h * r / 32) * 32), max(32, round(w * r / 32) * 32)
    x = (cv2.resize(bgr, (W, H)).astype(np.float32) / 255 - np.float32([0.485, 0.456, 0.406])) / np.float32([0.229, 0.224, 0.225])
    p = infer(det_sess(), {"x": x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0]
    cs, _ = cv2.findContours((p > thr).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cs[:1500]:
        (cx, cy), (bw, bh), _ = rect = cv2.minAreaRect(c)
        if min(bw, bh) < 3:
            continue
        q = cv2.boxPoints(rect)
        m = np.zeros(p.shape, np.uint8)
        x0, y0, ww, hh = cv2.boundingRect(c)
        cv2.fillPoly(m, [c], 1)
        if p[y0 : y0 + hh, x0 : x0 + ww][m[y0 : y0 + hh, x0 : x0 + ww] > 0].mean() < box_thr:
            continue
        off = pyclipper.PyclipperOffset()
        off.AddPath(q.astype(int).tolist(), pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
        e = off.Execute(cv2.contourArea(q) * unclip / max(1, cv2.arcLength(q, True)))
        if not e:
            continue
        q = cv2.boxPoints(cv2.minAreaRect(np.array(e[0], np.float32)))
        s = q.sum(1)
        d = np.diff(q, axis=1)[:, 0]
        q = np.float32([q[s.argmin()], q[d.argmin()], q[s.argmax()], q[d.argmax()]]) * np.float32([w / W, h / H])
        out.append(np.clip(q, 0, [w - 1, h - 1]).astype(np.float32))
    return sorted(out, key=lambda q: (q[:, 1].mean(), q[:, 0].min()))


def crop(bgr, q):
    w = int(max(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[3] - q[2])))
    h = int(max(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2])))
    if w < 3 or h < 3:
        return None
    c = cv2.warpPerspective(
        bgr,
        cv2.getPerspectiveTransform(q, np.float32([[0, 0], [w, 0], [w, h], [0, h]])),
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return np.rot90(c).copy() if h > w * 2 else c


GAP, GAP_LO, GAP_HI, LOOSE = 0.38, 0.26, 0.55, 0.42  # 검증 글꼴과 실제 약관 그림(개발용)으로 정한 값(ml/eval/tune_spacing.py)


def word_gap(g):
    """줄 안의 글자 사이 여백(글자 폭 대비)에서 가장 크게 벌어지는 곳을 띄어쓰기 기준으로 삼는다.

    작은 글씨는 '비'의 ㅂ과 ㅣ 사이도 넓게 보여, 기준을 하나로 고정하면 낱말 가운데가 갈라진다."""

    def split(lo, hi, least, other):
        e = np.concatenate([[lo], np.sort(g[(g > lo) & (g < hi)]), [hi]])
        k = int(np.argmax(np.diff(e)))
        return float((e[k] + e[k + 1]) / 2) if e[k + 1] - e[k] >= least else other

    t = split(GAP_LO, GAP_HI, 0.1, GAP)
    if len(g) >= 8 and (g > t).mean() > LOOSE:  # 낱말이 두 글자도 안 되게 갈라지면 자간이 넓은 줄이다
        t = split(t, 1.2, 0.0, t)
    return t


def respace(s, pos, gray, gap=None):
    """인식기가 빠뜨린 띄어쓰기를 이미지의 실제 여백 폭으로 복원한다. pos: 글자 중심(0~1), gray: 줄 이미지."""
    if len(s) < 3:
        return s
    h, w = gray.shape
    bg, fg = np.percentile(gray, 80), np.percentile(gray, 3)
    if bg - fg < 25:
        return s
    bgc = cv2.blur(cv2.dilate(gray, np.ones((h, max(3, h // 3)), np.uint8)), (h, 1)).astype(np.float32)
    ink = ((bgc - gray) > 0.4 * (bg - fg))[int(h * 0.08) : int(h * 0.92)].sum(0) >= max(1, h * 0.03)
    x = np.flatnonzero(ink)
    if len(x) < 5:
        return s
    c = [p * w for p in pos]
    han = [c[i + 1] - c[i] for i in range(len(s) - 1) if "가" <= s[i] <= "힣" and "가" <= s[i + 1] <= "힣"]
    em = float(np.percentile(han, 35)) if len(han) >= 3 else h * 0.72
    d = np.diff(x)
    if gap is None:
        wide = np.zeros(len(s) + 1)
        for i in np.flatnonzero(d > 0.12 * em):
            j = int(np.searchsorted(c, (x[i] + x[i + 1]) / 2))
            wide[j] = max(wide[j], d[i] / em)
        gap = word_gap(wide[1 : len(s)])
    cut = [((x[i] + x[i + 1]) / 2, d[i]) for i in np.flatnonzero(d > gap * em)]
    ins = set()
    for m, g in cut:
        i = int(np.searchsorted(c, m))
        if 0 < i < len(s):
            a, b = s[i - 1], s[i]
            if a.isdigit() and b in ",.:" or a in ",." and b.isdigit() or b in ".,)]" or a in "([":
                continue
            if a.isdigit() and b.isdigit() and g < 1.8 * gap * em:
                continue
            ins.add(i)
    s = s.replace(" ", "\0")
    out = "".join((" " if i in ins and ch != "\0" and s[i - 1] != "\0" else "") + ch for i, ch in enumerate(s))
    return re.sub(r" {2,}", " ", out.replace("\0", " "))


def ctc(prob, chars, pos=False):
    k, p = prob.argmax(-1), prob.max(-1)
    s, c, at, prev = [], [], [], 0
    for t in range(len(k)):
        if k[t] and k[t] != prev:
            s.append(chars[k[t]])
            c.append(float(p[t]))
            at.append([t, t])
        elif k[t]:
            at[-1][1] = t
        prev = k[t]
    s = "".join(s)
    return (s, c, [(a + b + 1) / 2 / len(k) for a, b in at]) if pos else (s, c)


def _batched(crops, H, make, run, bs):
    order = sorted(range(len(crops)), key=lambda i: crops[i].shape[1] / crops[i].shape[0])
    res = [("", [])] * len(crops)
    for s in range(0, len(order), bs):
        ix = order[s : s + bs]
        ims = [cv2.resize(crops[i], (int(np.clip(round(crops[i].shape[1] * H / crops[i].shape[0]), 16, 3200)), H)) for i in ix]
        W = (max(i.shape[1] for i in ims) + 7) // 8 * 8
        for i, r in zip(ix, run(np.stack([make(im, W) for im in ims]), [im.shape[1] for im in ims])):
            res[i] = r
    return res


def recognize(crops, bs=8, space=True):
    s, chars = rec_sess()

    def make(im, W):
        x = np.zeros((3, 48, max(W, 320)), np.float32)
        x[:, :, : im.shape[1]] = (im.astype(np.float32) / 127.5 - 1).transpose(2, 0, 1)
        return x

    res = _batched(
        crops,
        48,
        make,
        lambda x, ws: [(*ctc(p, chars, True), x.shape[-1] / w) for p, w in zip(infer(s, {s.get_inputs()[0].name: x})[0], ws)],
        bs,
    )
    out = []
    for c, (t, cf, pos, k) in zip(crops, res):
        raw, pos = t, [p * k for p in pos]
        if space and len(pos) == len(t):
            t = respace(t, pos, cv2.cvtColor(c, cv2.COLOR_BGR2GRAY))
        out.append((t, cf, [p for ch, p in zip(raw, pos) if ch != " "]))
    return out


def spans(text, centers):
    """글자마다 상자 안의 왼쪽·오른쪽 끝(0~1). 인식기가 읽은 위치를 쓰고, 맞출 수 없으면 None."""
    solid = [i for i, ch in enumerate(text) if ch != " "]
    if len(solid) != len(centers) or len(solid) < 2:
        return None
    x = np.interp(np.arange(len(text)), solid, centers)
    near = [b - a for i, (a, b) in enumerate(zip(x, x[1:])) if text[i] != " " and text[i + 1] != " "]
    half = float(np.percentile(near, 70)) * 0.6 if near else 0.5 / len(text)
    lo = [max(0.0, v - half) if not i or text[i - 1] == " " else (x[i - 1] + v) / 2 for i, v in enumerate(x)]
    hi = [min(1.0, v + half) if i + 1 == len(x) or text[i + 1] == " " else (x[i + 1] + v) / 2 for i, v in enumerate(x)]
    return [round(float(v), 4) for v in lo], [round(float(v), 4) for v in hi]


def recognize_own(crops, bs=8):
    o = own_sess()
    if not o:
        return None
    s, chars = o

    def make(im, W):
        x = np.ones((1, 32, W), np.float32)
        x[0, :, : im.shape[1]] = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32) / 127.5 - 1
        return x

    def run(x, ws):
        y = infer(s, {"x": x})[0]
        e = np.exp(y - y.max(-1, keepdims=True))
        e /= e.sum(-1, keepdims=True)
        return [ctc(p[: (w + 3) // 4], chars) for p, w in zip(e, ws)]

    return _batched(crops, 32, make, run, bs)


def digits(s):
    """비교용 숫자열. ㎡와 m2, ③과 3처럼 쓰는 방식만 다른 것은 같게 본다."""
    s = re.sub(r"(?<=[\d\s])[mM][2²]", "", unicodedata.normalize("NFKC", s))
    return re.sub(r"\D", "", re.sub("[Oo]", "0", s).replace("l", "1"))


# 검증 4,000줄에서 고른 값(ml/eval/bench_crosscheck.py). 숫자 오독 8건은 기본 인식기의 확신이 모두 0.8 아래였고,
# 보조 인식기의 숫자 확신을 0.5까지 요구해도 8건을 모두 알아챘다.
UNSURE_LINE, OWN_SURE = 0.9, 0.5


def digits_differ(first, second):
    """보조 인식기가 숫자를 어느 정도 확신하면서 기본 인식기와 다르게 읽었는지."""
    t, c = second[:2]
    d = [p for ch, p in zip(t, c) if ch.isdigit()]
    return bool(d) and min(d) >= OWN_SURE and digits(t) != digits(first)


def checkable(text):
    """숫자가 두 개 이상이고 쪽 번호(1/3)가 아닌 줄."""
    return len(digits(text)) >= 2 and not re.fullmatch(r"\s*\d+\s*/\s*\d+\s*", text)


def rows(quads, texts):
    """가로로 나란한 상자를 한 줄로 묶는다."""
    it = [(q, t) for q, t in zip(quads, texts) if t[0].strip()]
    out = []
    for q, t in sorted(it, key=lambda x: x[0][:, 1].mean()):
        cy, h = q[:, 1].mean(), q[:, 1].max() - q[:, 1].min()
        best = None
        for r in out[-4:]:
            if abs(r["cy"] - cy) < 0.45 * min(r["h"], h) and all(
                q[:, 0].min() > b[0][:, 0].max() - h * 0.5 or q[:, 0].max() < b[0][:, 0].min() + h * 0.5 for b in r["b"]
            ):
                best = r
        if best:
            best["b"].append((q, t))
            best["cy"] = np.mean([b[0][:, 1].mean() for b in best["b"]])
        else:
            out.append({"cy": cy, "h": h, "b": [(q, t)]})
    for r in out:
        r["b"].sort(key=lambda b: b[0][:, 0].min())
    return sorted(out, key=lambda r: r["cy"])


def read_page(bgr, cross_check=True):
    """[{text, conf, boxes:[{x,y,w,h,start,end}], digit_conflict}] — 좌표는 0~1로 정규화."""
    with LOCK:
        H, W = bgr.shape[:2]
        quads = detect(bgr)
        cr = [(q, c) for q in quads if (c := crop(bgr, q)) is not None]
        if not cr:
            return [], []
        quads, crops = [x[0] for x in cr], [x[1] for x in cr]
        txt = recognize(crops)
        alt = {}
        if cross_check and own_sess():
            ix = [i for i, t in enumerate(txt) if checkable(t[0]) and min(t[1]) < UNSURE_LINE]
            if ix:
                alt = dict(zip(ix, recognize_own([crops[i] for i in ix])))
    idx = {id(q): i for i, q in enumerate(quads)}
    out = []
    for r in rows(quads, txt):
        text, boxes, cf, bad = "", [], [], False
        for q, (t, c, at) in r["b"]:
            t = t.strip()
            if text:
                text += " "
            a = len(text)
            text += t
            x0, y0 = q.min(0)
            x1, y1 = q.max(0)
            boxes.append(
                {
                    "x": float(x0 / W),
                    "y": float(y0 / H),
                    "w": float((x1 - x0) / W),
                    "h": float((y1 - y0) / H),
                    "start": a,
                    "end": len(text),
                }
            )
            if e := spans(t, at):
                boxes[-1]["lo"], boxes[-1]["hi"] = e
            cf += c
            i = idx[id(q)]
            if i in alt and digits_differ(t, alt[i]):
                bad = True
        raw, text = text, fix_separators(text)  # 글자 수가 같을 때만 구분 기호를 바로잡는다
        if len(raw) != len(text):
            text = raw
        out.append(
            {
                "text": text,
                "separator_fixed": raw != text,
                "conf": round(float(np.mean(cf)), 4) if cf else 0.0,
                "min_conf": round(float(min(cf)), 4) if cf else 0.0,
                "boxes": boxes,
                "digit_conflict": bad,
            }
        )
    return out, quads
