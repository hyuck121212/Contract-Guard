"""실제 약관이 실린 그림으로 글자 인식부터 확인 문구까지 이어서 잰다.

그림은 공정거래위원회 약관 결정문에 실린 것이다(국가법령정보센터). 저장소에는 넣지 않고 data/raw/ftc_decisions에 둔다.
한 결정문의 그림을 모두 읽은 뒤, 옮겨 적은 조항(real_clauses.py)마다 가장 비슷한 구간을 찾아 비교한다.
옮겨 적을 때 회사 이름을 바꿨으므로 이름 자리는 틀린 글자로 셀 수 있다.

python ml/eval/real_images.py dev|final [기록이름]   # 결과: docs/results/real_images.json
"""

import io
import json
import re
import sys

from PIL import Image
from real_clauses import OUT, ROOT, rows, service

SRC = ROOT / "data/raw/ftc_decisions"


def sheets(files):
    """결정문 한 건의 조항 그림을 흰 종이에 위에서부터 붙인다. 조각 하나로는 너무 작아 서비스가 받지 않는다."""
    P = [Image.open(f).convert("RGBA") for f in files]
    pages, y = [[]], 40
    for p in P:
        if pages[-1] and y + p.height > 1700:
            pages.append([])
            y = 40
        pages[-1].append((y, p))
        y += p.height + 24
    for page in pages:
        size = max(700, max(p.width for _, p in page) + 80), max(500, max(y + p.height for y, p in page) + 40)
        im = Image.new("RGB", size, "white")
        for y, p in page:
            im.paste(p, (40, y), p)
        b = io.BytesIO()
        im.save(b, "PNG")
        yield b.getvalue()


def read(seqs):
    """결정문 번호 → 그림에서 읽은 문장 단위(서비스의 줄 묶기 그대로)."""
    from contract_guard import ingest, structure

    F = {}
    for im in json.loads((SRC / "uniq.json").read_text(encoding="utf8")):
        if im["seq"] in seqs:
            F.setdefault(im["seq"], []).append(SRC / "img" / im["img"])
    out = {}
    for s, files in F.items():
        pages, n = [ingest.process(b, layer) for x in sheets(files) for b, layer in ingest.load(x)], 0
        for i, p in enumerate(pages):
            p["page"] = i + 1
            for l in p["lines"]:
                l["id"], n = n, n + 1
        out[s] = [x["text"] for x in structure.segments(pages)]
    return out


def squeeze(s):
    return re.sub(r"[\s\"'“”‘’「」『』]", "", s)


if __name__ == "__main__":
    from rapidfuzz import fuzz
    from rapidfuzz.distance import Levenshtein

    sp = sys.argv[1] if len(sys.argv) > 1 else "dev"
    R = rows(sp)
    memo = ROOT / f"data/cache/real_images_{sp}.json"  # 글자 인식은 바뀌지 않으므로 한 번만 한다. 다시 읽으려면 지운다
    if not memo.exists():
        memo.write_text(json.dumps(read({s for s, _, _ in R}), ensure_ascii=False), encoding="utf8")
    S = {int(k): v for k, v in json.loads(memo.read_text(encoding="utf8")).items()}
    err = n = skip = 0
    pos, neg = [], []
    for s, k, t in R:
        text = S.get(s, [])
        g, whole = squeeze(t), squeeze("".join(text))
        a = fuzz.partial_ratio_alignment(g, whole) if len(whole) >= len(g) else None
        if not a or a.score < 60:  # 그림이 아니라 본문 글자로 실렸던 조항
            skip += 1
            continue
        err += Levenshtein.distance(g, whole[a.dest_start : a.dest_end])
        n += len(g)
        near = [x for x in text if len(squeeze(x)) >= 6 and fuzz.partial_ratio(squeeze(x), g) >= 75]
        hit = any(p[0] != "none" for p in service(near)) if near else False
        if k != OUT:
            (pos if k else neg).append(hit)
    out = {"clauses": len(R) - skip, "not_in_image": skip, "chars": n, "cer": round(err / max(1, n), 4)}
    out |= {"risk": len(pos), "flagged": sum(pos), "plain": len(neg), "plain_flagged": sum(neg)}
    print(sp, out)
    if len(sys.argv) > 2:
        f = ROOT / "docs/results/real_images.json"
        A = json.loads(f.read_text(encoding="utf8")) if f.exists() else {}
        A.setdefault(sys.argv[2], {})[sp] = out
        f.write_text(json.dumps(A, ensure_ascii=False, indent=1), encoding="utf8")
