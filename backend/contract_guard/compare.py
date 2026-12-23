"""두 계약서 버전 비교: 문단을 유사도로 짝짓고 글자 단위 변경을 표시한다."""

import re
from difflib import SequenceMatcher

from rapidfuzz.fuzz import ratio

from .fields import FIELDS, label
from .normalize import fix_separators


def norm(s):
    """띄어쓰기·마침표·금액 구분 기호의 판독 차이는 내용 변경으로 보지 않는다."""
    return re.sub(r"[.。]$", "", re.sub(r"\s|[₩￦]|(?<=\()[wW](?=\d)", "", fix_separators(s)))


def body(s):
    return re.sub(r"^(제\d+조(의\d+)?|\d{1,2}[.)]|[①-⑳]|[-•※])", "", norm(s))


def diff(a, b):
    out = []
    a, b = (re.sub(r"[.。]\s*$", "", x) for x in (a, b))
    A, B = re.findall(r"\s+|[가-힣]+|[\d,.]+|\w+|.", a), re.findall(r"\s+|[가-힣]+|[\d,.]+|\w+|.", b)
    for op, i, j, k, l in SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(["=", "".join(A[i:j])])
        else:
            if i < j:
                out.append(["-", "".join(A[i:j])])
            if k < l:
                out.append(["+", "".join(B[k:l])])
    return out


def compare(da, db):
    A, B = da["segments"], db["segments"]
    used, pairs = set(), {}
    sc = sorted(
        (
            (ratio(body(a["text"]), body(b["text"])) - abs(i / max(1, len(A)) - j / max(1, len(B))) * 12, i, j)
            for i, a in enumerate(A)
            for j, b in enumerate(B)
        ),
        reverse=True,
    )
    for s, i, j in sc:
        if s < 55:
            break
        if i not in pairs and j not in used:
            pairs[i] = j
            used.add(j)
    ch = []
    ref = lambda s: {"page": s["page"], "text": s["text"], "boxes": s["boxes"], "attention": s.get("attention")}
    for i, a in enumerate(A):
        if i in pairs:
            b = B[pairs[i]]
            if norm(a["text"]) != norm(b["text"]):
                ch.append(
                    {
                        "kind": "changed",
                        "before": ref(a),
                        "after": ref(b),
                        "diff": diff(a["text"], b["text"]),
                        "order": pairs[i],
                        "numbers_changed": re.findall(r"\d+", norm(a["text"])) != re.findall(r"\d+", norm(b["text"])),
                    }
                )
        else:
            ch.append(
                {
                    "kind": "removed",
                    "before": ref(a),
                    "after": None,
                    "diff": [["-", a["text"]]],
                    "order": i,
                    "numbers_changed": False,
                }
            )
    ch += [
        {"kind": "added", "before": None, "after": ref(b), "diff": [["+", b["text"]]], "order": j, "numbers_changed": False}
        for j, b in enumerate(B)
        if j not in used
    ]
    fa, fb = ({f["key"]: f for f in d["fields"]} for d in (da, db))
    fc = []
    for k in FIELDS:
        x, y = fa.get(k), fb.get(k)
        u, v = (str(f["value"] if f["value"] is not None else f["raw"]) if f else None for f in (x, y))
        if (x or y) and (norm(u or "") != norm(v or "")):
            fc.append({"key": k, "label": label(k, da["type"]), "before": x and x["raw"], "after": y and y["raw"]})
    same = len(pairs) / max(1, max(len(A), len(B)))
    warn = []
    if same < 0.35:
        warn.append("두 문서의 내용이 많이 달라 같은 계약의 다른 버전이 아닐 수 있습니다. 올린 파일을 확인하세요.")
    if da["type"] != db["type"]:
        warn.append("두 문서의 계약 유형이 다르게 분류되었습니다.")
    if any(f["key"] in ("PARTY_A", "PARTY_B") for f in fc if f["before"] and f["after"]):
        warn.append("당사자 이름이 서로 다릅니다. 같은 계약인지 확인하세요.")
    order = {"changed": 0, "added": 1, "removed": 2}
    return {
        "changes": sorted(
            ch,
            key=lambda c: (
                not (c["numbers_changed"] or (c["after"] or {}).get("attention") not in (None, "none")),
                order[c["kind"]],
                c["order"],
            ),
        ),
        "fields": fc,
        "matched_ratio": round(same, 3),
        "warnings": warn,
        "counts": {k: sum(c["kind"] == k for c in ch) for k in order},
    }
