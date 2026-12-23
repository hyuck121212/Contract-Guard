"""개인정보 가림. 화면·보고서 공통. 이름은 추출된 당사자 값을 문서 전체에서 찾아 가린다."""

import re

PAT = [
    ("주민등록번호", re.compile(r"\d{6}\s*[-–]\s*[1-8]\d{6}"), lambda s: s[:6] + "-*******"),
    ("전화번호", re.compile(r"(?<!\d)0\d{1,2}\s*[-–.)]\s*\d{3,4}\s*[-–.]\s*\d{4}(?!\d)"), lambda s: s[:3] + "-****-**" + s[-2:]),
    ("이메일", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), lambda s: s[0] + "***@" + s.split("@")[1]),
    (
        "계좌번호",
        re.compile(r"(?<![\d,.])\d{2,6}[-–]\d{2,6}[-–]\d{2,8}(?:[-–]\d{1,3})?(?![\d,])"),
        lambda s: s[:3] + "*" * (len(s) - 3),
    ),
    ("상세주소", re.compile(r"\d{1,4}\s*동\s*\d{1,5}\s*호"), lambda s: "***동 ***호"),
]
DATE = re.compile(r"^(?:19|20)\d{2}[-–]\d{1,2}[-–]\d{1,2}$")


def mask_name(n):
    n = n.strip()
    return n[0] + "*" * (len(n) - 1) if len(n) <= 4 else n[:2] + "*" * (len(n) - 2)


def spans(text, names=()):
    out = []
    for kind, rx, _ in PAT:
        for m in rx.finditer(text):
            if kind == "계좌번호" and DATE.match(m[0]):
                continue
            if not any(a < m.end() and b > m.start() for a, b, _ in out):
                out.append((m.start(), m.end(), kind))
    for n in names:
        if n and len(n.strip()) >= 2:
            for m in re.finditer(re.escape(n.strip()), text):
                if not any(a < m.end() and b > m.start() for a, b, _ in out):
                    out.append((m.start(), m.end(), "이름"))
    return sorted(out)


def mask(text, names=()):
    out, i = "", 0
    for a, b, k in spans(text or "", names):
        f = mask_name if k == "이름" else next(p[2] for p in PAT if p[0] == k)
        out += text[i:a] + f(text[a:b])
        i = b
    return out + (text or "")[i:]


def deep(o, names):
    if isinstance(o, str):
        return mask(o, names)
    if isinstance(o, list):
        return [deep(x, names) for x in o]
    if isinstance(o, dict):
        return {k: v if k in ("url", "id", "page", "sources") else deep(v, names) for k, v in o.items()}
    return o
