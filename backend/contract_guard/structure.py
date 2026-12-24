"""줄 → 문단(조항) 복원. 줄바꿈으로 잘린 문장을 잇되 새 항목·표 줄은 나눈다."""

import re

NEW = re.compile(
    r"^\s*(?:제\s*\d+\s*조|\d{1,2}\s*[.)]|[①-⑳]|[가-하]\s*[.)]|\(\d+\)|[-–•·※■□●○▪◆*☐☑]|\[|【|<|특\s*약|기타\s*사항|(?:임대인|임차인|매도인|매수인|근로자|사업주|사용자|채권자|채무자)\s*[:：(])"
)
LABEL = re.compile(r"^.{1,14}\s*[:：]")
END = re.compile(r"(?:다|요|음|함|것|니다|오)\s*[.。]\s*$|[.。;]\s*$|(?:습니|합니|됩니|한|된|있|없|아니한|않는)\s?다$")


def full(L, i):
    """좁은 문단에서 글이 그 문단의 오른쪽 끝까지 찼는지 본다. 가까운 줄 가운데 양끝이 같은 줄이 있어야 문단으로 본다."""

    def side(l):
        return (min(b["x"] for b in l["boxes"]), max(b["x"] + b["w"] for b in l["boxes"])) if l["boxes"] else (0, 0)

    (x, r), (nx, nr) = side(L[i]), side(L[i + 1]) if i + 1 < len(L) else (1, 0)
    near = [side(l) for j, l in enumerate(L[max(0, i - 3) : i + 4], max(0, i - 3)) if j != i]
    same = any(abs(a - x) < 0.06 and abs(b - r) < 0.04 for a, b in near)
    return same and len(L[i]["text"].strip()) >= 20 and r - x > 0.4 and abs(nx - x) < 0.06 and nr < r + 0.04


def segments(pages):
    """pages: [{page, lines:[{id,text,boxes}]}] → [{id,page,text,line_ids,map:[(글자 시작, 글자 끝, line_id)]}]"""
    out = []
    for p in pages:
        L = [l for l in p["lines"] if l["text"].strip()]
        if not L:
            continue
        right = sorted(max(b["x"] + b["w"] for b in l["boxes"]) if l["boxes"] else 0 for l in L)[int(len(L) * 0.85)]
        cur = None
        for i, l in enumerate(L):
            t = l["text"].strip()
            r = max((b["x"] + b["w"] for b in l["boxes"]), default=0)
            join = (
                cur is not None
                and not NEW.match(t)
                and not LABEL.match(t)
                and t[:4] != L[i - 1]["text"].strip()[:4]  # 같은 말로 시작하는 줄은 목록이다
                and not END.search(cur["text"])
                and (cur["right"] > right - 0.06 or full(L, i - 1))
                and len(l["boxes"]) <= 2
                and len(cur["text"]) < 400
            )
            if join:
                a = len(cur["text"]) + 1
                cur["text"] += " " + t
            else:
                a = 0
                cur = {"id": len(out), "page": p["page"], "text": t, "line_ids": [], "map": []}
                out.append(cur)
            cur["line_ids"].append(l["id"])
            cur["map"].append((a, a + len(t), l["id"]))
            cur["right"] = r
    for s in out:
        s.pop("right")
    return out


def boxes(seg, lines, a=0, b=None, pad=0.0):
    """문단의 글자 구간 → 원본 페이지 위 사각형. 인식기가 읽은 글자 위치를 쓰고, 없으면 글자 수에 비례해 나눈다.

    pad: 좌우 여유(줄 높이의 배수). 개인정보를 가릴 때 이웃 글자를 조금 덮더라도 빠뜨리지 않게 한다."""
    b = len(seg["text"]) if b is None else b
    out = []
    for s, e, lid in seg["map"]:
        l = lines[lid]
        off = len(l["text"]) - len(l["text"].lstrip())
        x, y = max(a, s) - s + off, min(b, e) - s + off
        if x >= y:
            continue
        for q in l["boxes"]:
            u, v = max(x, q["start"]), min(y, q["end"])
            if u < v:
                u, v, n = u - q["start"], v - q["start"], max(1, q["end"] - q["start"])
                if len(q.get("lo", [])) == n:
                    p0, p1 = q["lo"][u], q["hi"][v - 1]
                else:  # 직접 고친 줄처럼 글자 위치를 모를 때는 한 글자만큼 여유를 더한다
                    p0, p1 = (u - (pad > 0)) / n, (v + (pad > 0)) / n
                x0, x1 = q["x"] + q["w"] * p0 - pad * q["h"], q["x"] + q["w"] * p1 + pad * q["h"]
                x0, x1 = max(0.0, x0), min(1.0, max(x1, x0))
                out.append({"x": round(x0, 5), "y": round(q["y"], 5), "w": round(x1 - x0, 5), "h": round(q["h"], 5)})
    return out
