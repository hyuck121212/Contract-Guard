"""가상 계약서를 A4 페이지 이미지로 렌더링하고 촬영 조건을 모사한다. 모든 문서에 같은 '연습용' 표시를 넣는다."""

import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ml/ocr"))
from render import FONTS, font  # noqa: E402

W, H = 1240, 1754  # A4 150dpi


def wrap(text, f, w):
    out, cur = [], ""
    for word in text.split(" "):
        t = (cur + " " + word).strip()
        if f.getlength(t) <= w:
            cur = t
        elif cur:
            out.append(cur)
            cur = word
        else:
            cur = word
        while f.getlength(cur) > w:
            k = len(cur)
            while f.getlength(cur[:k]) > w:
                k -= 1
            out.append(cur[:k])
            cur = cur[k:]
    return out + ([cur] if cur else [])


def pages(lines, fname, size=25, lh=1.62, numbered=True, table=()):
    """lines: 문자열 목록(첫 줄=제목). → [(PIL, [(글, (x0,y0,x1,y1))])]"""
    f, ft = font(fname, size), font(fname, int(size * 1.7))
    m = 110
    P = []

    def new():
        im = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(im)
        wm = font("NanumGothic-Regular", 20)
        d.text((m, 46), "연습용 가상 문서 · 실제 계약에 사용할 수 없음", font=wm, fill=(150, 60, 60))
        P.append(
            (
                im,
                [
                    (
                        "연습용 가상 문서 · 실제 계약에 사용할 수 없음",
                        d.textbbox((m, 46), "연습용 가상 문서 · 실제 계약에 사용할 수 없음", font=wm),
                    )
                ],
            )
        )
        return im, d, 105

    im, d, y = new()
    for i, t in enumerate(lines):
        if i == 0:
            x = (W - ft.getlength(t)) / 2
            d.text((x, y), t, font=ft, fill=(15, 15, 15))
            P[-1][1].append((t, d.textbbox((x, y), t, font=ft)))
            y += int(size * 3.3)
            continue
        ls = wrap(t, f, W - 2 * m - (30 if i in table else 0))
        if y + len(ls) * size * lh > H - 120:
            im, d, y = new()
        top = y
        for s in ls:
            x = m + (15 if i in table else 0)
            d.text((x, y), s, font=f, fill=(20, 20, 20))
            P[-1][1].append((s, d.textbbox((x, y), s, font=f)))
            y += int(size * lh)
        if i in table:
            d.rectangle((m, top - 9, W - m, y - 5), outline=(90, 90, 90))
            y += 4
        else:
            y += int(size * 0.25)
    if numbered:
        for i, (im, g) in enumerate(P):
            t = f"{i + 1} / {len(P)}"
            d = ImageDraw.Draw(im)
            g2 = font(fname, 21)
            x = W / 2 - 25
            d.text((x, H - 75), t, font=g2, fill=(40, 40, 40))
            g.append((t, d.textbbox((x, H - 75), t, font=g2)))
    return P


def shoot(im, cond, r):
    """clean/scan/photo/hard → BGR"""
    a = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
    n = np.random.default_rng(r.randint(0, 2**31))
    h, w = a.shape[:2]
    if cond == "clean":
        return a
    if cond == "scan":
        M = cv2.getRotationMatrix2D((w / 2, h / 2), r.uniform(-1.2, 1.2), 1)
        a = cv2.warpAffine(a, M, (w, h), borderValue=(250, 250, 250))
        a = cv2.GaussianBlur(a, (0, 0), r.uniform(0.4, 0.8)).astype(np.float32) + n.normal(0, 5, a.shape)
        q = 72
    else:
        hard = cond == "hard"
        k = 0.07 if hard else 0.035
        W2, H2 = int(w * 1.16), int(h * 1.12)
        bg = np.full((H2, W2, 3), [r.randint(45, 95) for _ in range(3)], np.float32) + n.normal(0, 7, (H2, W2, 1))
        ox, oy = (W2 - w) / 2, (H2 - h) / 2
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        dst = src + [ox, oy] + n.uniform(-k * w, k * w, (4, 2))
        dst = np.clip(dst, 4, [W2 - 5, H2 - 5]).astype(np.float32)
        T = cv2.getPerspectiveTransform(src, dst)
        pg = cv2.warpPerspective(a, T, (W2, H2)).astype(np.float32)
        mk = cv2.warpPerspective(np.ones((h, w), np.float32), T, (W2, H2))[..., None]
        a = bg * (1 - mk) + pg * mk
        yy, xx = np.mgrid[0:H2, 0:W2].astype(np.float32)
        th = r.uniform(0, 6.28)
        g = xx / W2 * np.cos(th) + yy / H2 * np.sin(th)
        g = (g - g.min()) / (g.max() - g.min())
        a *= (r.uniform(0.52, 0.66) if hard else r.uniform(0.72, 0.85)) + g[..., None] * 0.3
        a = cv2.GaussianBlur(a, (0, 0), r.uniform(1.3, 1.9) if hard else r.uniform(0.6, 1.0)) + n.normal(
            0, 9 if hard else 5, (H2, W2, 1)
        )
        q = 45 if hard else 72
        if hard:
            a = cv2.resize(a, None, fx=0.72, fy=0.72, interpolation=cv2.INTER_AREA)
    return cv2.imdecode(cv2.imencode(".jpg", np.clip(a, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, q])[1], 1)


def render_synth(doc, cond, r):
    f = r.choice(FONTS[doc["split"]])
    L = [l["text"] for l in doc["lines"]]
    tb = (
        {i for i, l in enumerate(doc["lines"]) if i and l["clause"] in ("payment", "deposit", "wage")} if r.random() < 0.5 else ()
    )
    return [(shoot(im, cond, r), g) for im, g in pages(L, f, r.choice([23, 25, 27]), table=tb)], f
