"""OCR 학습·평가용 줄 텍스트. 공식 양식(재이용 허용분)·법령 문장과 가상 금액/날짜/주소를 섞는다.

split은 문서 계열(source family) 해시로 나누므로 같은 양식의 문장이 학습과 평가에 동시에 들어가지 않는다.
"""

import hashlib
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def family(doc):
    t = re.sub(r"\[.*?\]|\(.*?\)|표준|개정|제정|\s", "", doc["title"])
    # 하도급계약서는 업종만 다르고 본문이 거의 같아 하나의 계열로 묶는다
    if doc["source_id"].startswith("ftc-202"):
        return "subcontract"
    return re.sub(r"(약관|계약서).*", "", t) or t


def split_of(key):
    h = int(hashlib.md5(key.encode()).hexdigest(), 16) % 10
    return "test" if h == 0 else "val" if h == 1 else "train"


def corpus_lines(split):
    out = []
    for l in open(ROOT / "data/processed/forms.jsonl", encoding="utf8"):
        d = json.loads(l)
        if not d["train_allowed"]:
            continue
        fam = family(d)
        if ("train" if fam == "subcontract" else split_of(fam)) != split:
            continue
        out += [s for s in (re.sub(r"\s+", " ", x).strip() for x in d["text"].split("\n")) if len(s) >= 4]
    for f in sorted((ROOT / "data/raw/laws").glob("*.md")):
        if split_of("law:" + f.stem) == split:
            body = f.read_text(encoding="utf8").split("---", 2)[2].split("## 부칙")[0]
            out += [s for s in (re.sub(r"[#*\\]|\s+", " ", x).strip() for x in body.split("\n")) if len(s) >= 4]
    return sorted(set(out))


NUM = "영일이삼사오육칠팔구"


def han_amount(n):
    def four(v):
        s = ""
        for u, name in ((1000, "천"), (100, "백"), (10, "십"), (1, "")):
            d = v // u % 10
            if d:
                s += NUM[d] + name
        return s

    s = ""
    for u, name in ((10**8, "억"), (10**4, "만"), (1, "")):
        v = n // u % 10**4
        if v:
            s += four(v) + name
    return s or "영"


def amount(r):
    n = r.choice([r.randint(1, 999) * 10 ** r.randint(3, 6), r.randint(10**4, 10**8), r.randint(1, 99) * 10**6])
    return r.choice(
        [
            f"{n:,}원",
            f"금 {n:,}원",
            f"금 {han_amount(n)}원정 (₩{n:,})",
            f"{max(1, n // 10**4):,}만원",
            f"₩{n:,}",
            f"{n:,}",
            f"월 {n:,}원",
        ]
    )


def date(r):
    y, m, d = r.randint(2015, 2032), r.randint(1, 12), r.randint(1, 28)
    return r.choice(
        [f"{y}년 {m}월 {d}일", f"{y}년 {m:02d}월 {d:02d}일", f"{y}. {m}. {d}.", f"{y}-{m:02d}-{d:02d}", f"{y}.{m:02d}.{d:02d}"]
    )


def misc(r):
    return r.choice(
        [
            f"{r.randint(0, 23):02d}시 {r.choice([0, 10, 20, 30, 40, 50]):02d}분",
            f"{r.randint(0, 23):02d}:{r.randint(0, 59):02d}~{r.randint(0, 23):02d}:{r.randint(0, 59):02d}",
            f"010-{r.randint(0, 9999):04d}-{r.randint(0, 9999):04d}",
            f"연 {r.randint(1, 30)}.{r.randint(0, 9)}%",
            f"{r.randint(1, 30)}%",
            f"{r.randint(10, 300)}.{r.randint(0, 99):02d}㎡",
            f"제{r.randint(1, 60)}조 제{r.randint(1, 9)}항",
            f"{r.randint(1, 60)}개월",
            f"{r.randint(1, 5000)}-{r.randint(1, 99)}번지",
            f"{r.randint(101, 130)}동 {r.randint(1, 30)}{r.randint(1, 9):02d}호",
            f"가상로 {r.randint(1, 300)}길 {r.randint(1, 99)}",
            f"매월 {r.randint(1, 31)}일",
        ]
    )


LABELS = "보증금 차임 관리비 계약금 중도금 잔금 매매대금 임금 시급 월급 상여금 지급일 계약기간 근무장소 업무내용 휴게시간 용역대금 납품기한 지체상금 위약금 환불 원금 이자율 변제기 주소 성명 연락처 소재지 면적 특약사항 임대인 임차인 매도인 매수인 근로자 사업주 도급인 수급인".split()


class TextGen:
    def __init__(self, split, charset, seed=0):
        self.r = random.Random(f"{split}-{seed}")
        self.lines = corpus_lines(split)
        self.hangul = [c for c in charset if "가" <= c <= "힣"]
        self.ok = set(charset)

    def sample(self, max_len=26):
        r = self.r
        p = r.random()
        if p < 0.58:
            s = r.choice(self.lines)
            n = r.randint(4, max_len)
            i = r.randint(0, max(0, len(s) - n))
            s = s[i : i + n]
        elif p < 0.70:
            s = amount(r)
        elif p < 0.78:
            s = date(r)
        elif p < 0.84:
            s = misc(r)
        elif p < 0.93:
            s = r.choice(LABELS) + r.choice([" : ", ": ", " ", "  "]) + r.choice([amount, date, misc])(r)
        else:  # 드문 음절 보강
            s = "".join(r.choice(self.hangul) for _ in range(r.randint(2, 7)))
        s = "".join(c for c in s if c in self.ok)
        s = re.sub(r"\s+", " ", s).strip()
        return s or self.sample(max_len)


def build_charset():
    ks = []
    for a in range(0xB0, 0xC9):
        for b in range(0xA1, 0xFF):
            try:
                ks.append(bytes([a, b]).decode("euc-kr"))
            except UnicodeDecodeError:
                pass
    basic = "".join(chr(i) for i in range(32, 127))
    sym = "·※○□■●▪◇◆☐☑√ㆍ․“”‘’「」『』【】〔〕〈〉《》…～―–×÷±°℃㎡㎥㎏￦₩①②③④⑤⑥⑦⑧⑨⑩甲乙丙→"
    return "".join(dict.fromkeys(basic + sym + "".join(ks)))
