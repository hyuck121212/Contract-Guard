"""파일 검증과 페이지화. 확장자가 아니라 실제 내용으로 판별하고, PDF의 스크립트·링크는 실행하지 않는다."""

import io
import re

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageOps

from . import ocr
from .config import MAX_FILE_MB, MAX_PAGES, MAX_PIXELS

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class BadFile(ValueError):
    pass


def sniff(b):
    if b[:5] == b"%PDF-":
        return "pdf"
    if b[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    return None


def cap(im, side=2200):
    im = im.convert("RGB")
    s = side / max(im.size)
    return cv2.cvtColor(
        np.array(im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS) if s < 1 else im), cv2.COLOR_RGB2BGR
    )


def load(data):
    """→ [(bgr, 텍스트 레이어 줄 | None)]"""
    if len(data) > MAX_FILE_MB * 2**20:
        raise BadFile(f"파일이 {MAX_FILE_MB}MB를 넘습니다.")
    k = sniff(data)
    if not k:
        raise BadFile("JPG, PNG, WebP, PDF 파일만 읽을 수 있습니다.")
    if k != "pdf":
        try:
            with Image.open(io.BytesIO(data)) as im:
                if im.width * im.height > MAX_PIXELS:
                    raise BadFile("이미지 해상도가 너무 큽니다.")
                if min(im.size) < 200:
                    raise BadFile("이미지가 너무 작아 글자를 읽을 수 없습니다.")
                return [(cap(ImageOps.exif_transpose(im)), None)]
        except BadFile:
            raise
        except Exception:
            raise BadFile("이미지가 손상되어 열 수 없습니다.") from None
    with ocr.LOCK:  # pdfium은 스레드 안전하지 않다
        try:
            doc = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as e:
            raise BadFile(
                "암호가 설정된 PDF입니다. 암호를 해제한 사본을 올려 주세요."
                if "password" in str(e).lower()
                else "PDF가 손상되어 열 수 없습니다."
            ) from None
        try:
            if len(doc) == 0:
                raise BadFile("페이지가 없는 PDF입니다.")
            if len(doc) > MAX_PAGES:
                raise BadFile(f"한 번에 {MAX_PAGES}쪽까지 읽을 수 있습니다.")
            out = []
            for pg in doc:
                w, h = pg.get_size()
                s = min(2.2, 2200 / max(w, h))
                out.append((cap(pg.render(scale=s, may_draw_forms=False).to_pil()), text_layer(pg, w, h)))
            return out
        finally:
            doc.close()


def text_layer(pg, w, h):
    tp = pg.get_textpage()
    n = tp.count_chars()
    if n < 20:
        return None
    ch, gap = [], False
    for i in range(min(n, 20000)):
        c = tp.get_text_range(i, 1)
        gap = gap or not c.strip()
        if c.strip():
            l, b, r, t = tp.get_charbox(
                i, loose=True
            )  # 글자 폭 전체를 쓴다. 획만 쓰면 쉼표가 다른 줄로, '1' 옆이 띄어쓰기로 잡힌다
            if r <= l or t <= b:
                l, b, r, t = tp.get_charbox(i)
            if r > l and t > b:
                ch.append((c, l, h - t, r, h - b, gap))
                gap = False
    if len(ch) < 20 or sum(bool(re.match(r"[가-힣A-Za-z0-9.,()\-:%·\"'\[\]/~]", c[0])) for c in ch) / len(ch) < 0.7:
        return None
    lines = []
    for c in ch:
        cy, ht = (c[2] + c[4]) / 2, c[4] - c[2]
        for L in lines[-6:]:
            if abs(L["cy"] - cy) < 0.5 * max(L["h"], ht):
                L["c"].append(c)
                L["h"] = max(L["h"], ht)
                break
        else:
            lines.append({"cy": cy, "h": ht, "c": [c]})
    out = []
    for L in sorted(lines, key=lambda L: L["cy"]):
        cs = sorted(L["c"], key=lambda c: c[1])
        wd = float(np.median([c[3] - c[1] for c in cs]))
        text, prev, lo, hi = "", None, [], []
        for c in cs:
            if prev and (c[5] and c[1] - prev[3] > 0.12 * L["h"] or c[1] - prev[3] > 0.4 * max(wd, L["h"] * 0.5)):
                text += " "
                lo.append(prev[3])
                hi.append(c[1])
            text += c[0]
            lo += [c[1]] * len(c[0])
            hi += [c[3]] * len(c[0])
            prev = c
        x0, y0, x1, y1 = min(c[1] for c in cs), min(c[2] for c in cs), max(c[3] for c in cs), max(c[4] for c in cs)
        out.append(
            {
                "text": text,
                "conf": 1.0,
                "min_conf": 1.0,
                "digit_conflict": False,
                "boxes": [
                    {
                        "x": x0 / w,
                        "y": y0 / h,
                        "w": (x1 - x0) / w,
                        "h": (y1 - y0) / h,
                        "start": 0,
                        "end": len(text),
                        "lo": [(v - x0) / (x1 - x0) for v in lo],
                        "hi": [(v - x0) / (x1 - x0) for v in hi],
                    }
                ],
            }
        )
    return out


def flatten(bgr):
    """배경과 뚜렷이 구분되는 종이 사각형이 있으면 원근을 편다. (보정 이미지, 3x3 변환 | None)"""
    h, w = bgr.shape[:2]
    s = 700 / max(h, w)
    g = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(bgr, None, fx=s, fy=s), cv2.COLOR_BGR2GRAY), (5, 5), 0)
    _, m = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return bgr, None
    c = max(cs, key=cv2.contourArea)
    a = cv2.contourArea(c) / m.size
    q = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
    if not 0.3 < a < 0.93 or len(q) != 4 or not cv2.isContourConvex(q):
        return bgr, None
    q = q[:, 0].astype(np.float32) / s
    u, d = q.sum(1), np.diff(q, axis=1)[:, 0]
    q = np.float32([q[u.argmin()], q[d.argmin()], q[u.argmax()], q[d.argmax()]])
    W = int(max(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[3] - q[2])))
    H = int(max(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2])))
    if min(W, H) < 300:
        return bgr, None
    T = cv2.getPerspectiveTransform(q, np.float32([[0, 0], [W, 0], [W, H], [0, H]]))
    return cv2.warpPerspective(bgr, T, (W, H)), T.tolist()


def quality(bgr, lines, quads):
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    h, w = g.shape
    warn, blur, skew = [], None, 0.0
    if quads is not None and len(quads):
        q = np.array(quads)
        wide = [(x[1] - x[0]) for x in q if np.linalg.norm(x[1] - x[0]) > 3 * np.linalg.norm(x[3] - x[0])]
        if wide:
            skew = float(np.median([np.degrees(np.arctan2(v[1], v[0])) for v in wide]))
        hs = np.median([np.linalg.norm(x[3] - x[0]) for x in q])
        if hs < 13:
            warn.append("글자가 작게 찍혔습니다. 문서를 더 가까이에서 촬영하세요.")
        edge = sum(x[:, 0].min() < 2 or x[:, 0].max() > w - 3 for x in q)
        if edge >= 3:
            warn.append("글자가 사진 가장자리에서 잘린 것으로 보입니다.")
        x0, y0 = np.maximum(q.reshape(-1, 2).min(0).astype(int), 0)
        x1, y1 = q.reshape(-1, 2).max(0).astype(int)
        z = g[y0:y1, x0:x1]
        if z.size:
            s = 24 / max(8, hs)
            blur = float(cv2.Laplacian(cv2.resize(z, None, fx=s, fy=s) if s < 1 else z, cv2.CV_64F).var())
        if blur is not None and blur < 60:
            warn.append("사진이 흐립니다. 초점을 맞춰 다시 촬영하세요.")
    if g.mean() < 70:
        warn.append("사진이 어둡습니다. 밝은 곳에서 다시 촬영하세요.")
    if abs(skew) > 4:
        warn.append(f"문서가 약 {abs(skew):.0f}도 기울어져 있습니다.")
    mc = float(np.mean([l["conf"] for l in lines])) if lines else 0.0
    if not lines:
        warn.append("글자를 찾지 못했습니다.")
    elif mc < 0.8:
        warn.append("글자 판독 신뢰도가 낮습니다. 값을 직접 확인하세요.")
    return {
        "warnings": warn,
        "blur": None if blur is None else round(blur, 1),
        "skew": round(skew, 2),
        "mean_conf": round(mc, 4),
        "readable": bool(lines) and mc >= 0.6,
    }


def printed_page(lines):
    for l in lines[-3:] + lines[:2]:
        m = re.fullmatch(r"[\-–\s(]*(\d{1,2})\s*(?:/|쪽?\s*중|of)\s*(\d{1,2})[\-–\s쪽)]*", l["text"].strip())
        if m and 1 <= int(m[1]) <= int(m[2]) <= 60:
            return [int(m[1]), int(m[2])]
    return None


def process(bgr, layer, rotate=0, auto=True):
    """한 페이지 처리 → dict(image, lines, quality, source, transform, printed)"""
    if rotate:
        bgr = np.rot90(bgr, -(rotate // 90) % 4).copy()
        layer = None
    T, note = None, None
    if layer:
        chk, quads = ocr.read_page(bgr, False)
        from rapidfuzz.fuzz import ratio

        sim = (
            ratio(
                re.sub(r"\s", "", "".join(l["text"] for l in chk))[:1500],
                re.sub(r"\s", "", "".join(l["text"] for l in layer))[:1500],
            )
            / 100
        )
        if sim >= 0.6:
            lines, src = layer, "text_layer"
        else:
            lines, src, note = chk, "ocr", "PDF의 글자 정보와 보이는 내용이 달라 화면에 보이는 글자를 읽었습니다."
    else:
        if auto and not rotate:
            bgr, T = flatten(bgr)
        lines, quads = ocr.read_page(bgr)
        src = "ocr"
        if (
            auto
            and not rotate
            and (
                not lines
                or np.mean([l["conf"] for l in lines]) < 0.75
                or np.mean([np.linalg.norm(q[3] - q[0]) > 1.5 * np.linalg.norm(q[1] - q[0]) for q in quads]) > 0.5
            )
        ):
            sc = lambda L: sum(l["conf"] * len(l["text"]) for l in L if l["conf"] > 0.6)
            best = (sc(lines), 0, bgr, lines, quads)
            for k in (1, 2, 3):
                b = np.rot90(bgr, k).copy()
                L, q = ocr.read_page(b, False)
                if sc(L) > best[0] * 1.15:
                    best = (sc(L), k, b, L, q)
            if best[1]:
                bgr = best[2]
                lines, quads = ocr.read_page(bgr)
                note = "거꾸로 또는 옆으로 찍힌 사진을 자동으로 돌렸습니다."
    qa = quality(bgr, lines, quads)
    if note:
        qa["note"] = note
    return {"image": bgr, "lines": lines, "quality": qa, "source": src, "transform": T, "printed": printed_page(lines)}
