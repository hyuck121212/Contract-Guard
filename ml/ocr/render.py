"""줄 이미지 렌더링과 촬영 조건 열화(clean/scan/photo/lowres)."""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_DIR = Path(__file__).resolve().parents[2] / "data/raw/fonts"
FONTS = {
    "train": [
        "NanumGothic-Regular",
        "NanumGothic-Bold",
        "NanumMyeongjo-Regular",
        "NanumMyeongjo-Bold",
        "GowunDodum-Regular",
        "IBMPlexSansKR-Regular",
        "IBMPlexSansKR-Medium",
        "GothicA1-Regular",
        "GothicA1-Bold",
        "NotoSansKR",
        "NotoSerifKR",
        "NanumGothicCoding-Regular",
    ],
    "val": ["Hahmlet"],
    "test": ["GowunBatang-Regular", "SongMyung-Regular"],
}


@lru_cache(maxsize=160)
def font(name, size):
    f = ImageFont.truetype(str(FONT_DIR / (name + ".ttf")), size)
    if name in ("NotoSansKR", "NotoSerifKR", "Hahmlet"):
        f.set_variation_by_axes([400])
    return f


@lru_cache(maxsize=None)
def supported(name):
    from fontTools.ttLib import TTFont

    with TTFont(str(FONT_DIR / (name + ".ttf")), lazy=True) as t:
        return frozenset(t.getBestCmap())


def render_line(text, name, r, h=48):
    size = r.randint(26, 40)
    f = font(name, size)
    w = int(f.getlength(text)) + 40
    im = Image.new("L", (w, size * 2 + 20), 255)
    d = ImageDraw.Draw(im)
    x, y = r.randint(3, 14), r.randint(8, 16)
    d.text((x, y), text, font=f, fill=r.randint(0, 70))
    b = d.textbbox((x, y), text, font=f)
    p = [r.randint(1, 7) for _ in range(4)]
    if r.random() < 0.12:
        d.line((0, b[3] + 3, w, b[3] + 3), fill=r.randint(0, 120), width=1)
    if r.random() < 0.08:
        lx = max(0, b[0] - p[0])
        d.line((lx, 0, lx, im.height), fill=60, width=1)
    return np.array(im.crop((max(0, b[0] - p[0]), max(0, b[1] - p[1]), min(w, b[2] + p[2]), b[3] + p[3])))


def degrade(a, cond, r):
    if cond == "mix":
        cond = r.choices(["clean", "scan", "photo", "lowres"], [2, 3, 4, 2])[0]
    h, w = a.shape
    a = a.astype(np.float32)
    n = np.random.default_rng(r.randint(0, 2**31))
    if cond == "clean":
        return a.astype(np.uint8)
    if cond in ("photo",) or (cond == "scan" and r.random() < 0.5):
        m = r.uniform(0.02, 0.09) * h if cond == "photo" else 0.02 * h
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        dst = src + n.uniform(-m, m, (4, 2)).astype(np.float32)
        a = cv2.warpPerspective(a, cv2.getPerspectiveTransform(src, dst), (w, h), borderValue=255)
    if cond == "photo":
        bg = r.uniform(150, 235)
        a = a / 255 * bg + r.uniform(0, 25)
        g = np.linspace(r.uniform(0.6, 1), r.uniform(0.75, 1.05), w, dtype=np.float32)
        a = a * g
        if r.random() < 0.35:
            k = r.choice([3, 5])
            ker = np.zeros((k, k), np.float32)
            if r.random() < 0.7:
                ker[k // 2] = 1 / k
            else:
                ker[:, k // 2] = 1 / k
            a = cv2.filter2D(a, -1, ker)
        a = cv2.GaussianBlur(a, (0, 0), r.uniform(0.4, 1.5))
        a += n.normal(0, r.uniform(2, 11), a.shape)
        q = r.randint(35, 85)
    elif cond == "scan":
        a = cv2.GaussianBlur(a, (0, 0), r.uniform(0.3, 0.9)) + n.normal(0, r.uniform(1, 7), a.shape)
        if r.random() < 0.3:
            a = np.where(a > r.randint(120, 185), 255, 0).astype(np.float32)
        q = r.randint(50, 90)
    else:
        s = r.uniform(12, 19) / h
        a = cv2.resize(a, (max(8, int(w * s)), max(8, int(h * s))), interpolation=cv2.INTER_AREA)
        a = cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC) + n.normal(0, r.uniform(0, 5), (h, w))
        q = r.randint(40, 80)
    a = np.clip(a, 0, 255).astype(np.uint8)
    return cv2.imdecode(cv2.imencode(".jpg", a, [cv2.IMWRITE_JPEG_QUALITY, q])[1], 0)


def make(text, split, cond, r):
    for _ in range(20):
        name = r.choice(FONTS[split])
        if all(ord(c) in supported(name) for c in text if c != " "):
            return degrade(render_line(text, name, r), cond, r), name
    return None, None


def to_height(a, H=32, maxw=2000):
    w = max(8, min(maxw, round(a.shape[1] * H / a.shape[0])))
    return cv2.resize(a, (w, H), interpolation=cv2.INTER_AREA if a.shape[0] > H else cv2.INTER_LINEAR)
