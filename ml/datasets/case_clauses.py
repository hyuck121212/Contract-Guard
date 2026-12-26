"""법원 판결문에 인용된 임대차·근로 계약 조항을 꺼낸다(저작권법 제7조, 보호받지 못하는 저작물).

따옴표로 인용한 특약과 '제○조'로 옮겨 적은 계약서·취업규칙만 쓴다. 판사의 설명, 당사자 주장, 법령 인용은 뺀다.
정답 라벨은 여기서 붙이지 않는다. 결과: data/processed/case_clauses.jsonl. 한 줄에 {f, k, t}

python scripts/collect_cases.py && python ml/datasets/case_clauses.py
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(Path(__file__).parent)]
from press_pairs import key, sents  # noqa: E402

RAW, OUT = ROOT / "data/raw/cases/cases.jsonl", ROOT / "data/processed/case_clauses.jsonl"
END = re.compile(r"(?:다|음|함|것|임|요|금지|불가|부담|책임|조건)\s*[.。]?\W*$")
PAPER = r"계약|특약|약정|각서|서약|합의|규칙|규정|조항|제\s*\d+\s*조|약관|확인서|동의서|사직"
QUOTE = re.compile(
    r"“([^“”]{14,1500})”|‘([^‘’]{14,600})’|「([^「」\n]{25,600})」|『([^『』\n]{25,600})』|\"([^\"\n]{14,500})\"|'([^'\n]{14,400})'"
)
SAID = re.compile(
    r"\s*(?:(?:라고|고|는|라는|이라는)\s*)?(?:취지[^가-힣]*(?:로|의)\s*)?(?:판시|주장|진술|말하|말을|발언|보도|질문|답변|대답|이야기|통보|문자)"
)
STATUTE = re.compile(
    r"(?:법|시행령|시행규칙|법률|고시|조례)\s*(?:\([^)]{0,40}\)\s*)?(?:제\s*\d+\s*조[^가-힣]{0,12})?(?:제\s*\d+\s*항[^가-힣]{0,12})?(?:에서|에는|에|은|는|이|상|의)?\W*$"
)
ARTICLE = re.compile(r"^\s*(?:[-·•○□■◯※▶*<〈【\[]\s*)?(?:제\s*\d+\s*조(?:의\s*\d+)?|특약|[①-⑳]|\(?\d{1,2}[.)]\s|[가-하][.)]\s)")
COURT = re.compile(
    r"원고|피고|이 사건|대법원|판결|선고|법원|참조|호증|공소외|소외|망인|상고|항소|원심|참가인|청구인|신청인은|증인|검사|●|◁|♡|▷|판시"
)
TALK = re.compile(  # 판결 이유, 의견, 법령 설명의 말투
    r"^(?:따라서|그러나|그런데|그리고|이러한|이는|이때|또한|나아가|한편|결국|비록|즉|설령|만약 이|위와 같|요컨대|뿐만|구 |같은 |여기서|민법|상법|근로기준법|라고|고 규정|제\s*\d+\s*(?:호|항)[에은는])"
    r"|보아야|볼 수 (?:있|없)|할 것이다|것이다$|해석|취지|입법|판단|타당|상당하다|아니라고|라고 할|개정되기|이라 함은|말한다$|의미한다|성격|원심|다수의견|규정하고 있|대통령령|국토교통부|고용노동부|노동부장관|장관|산재|산업재해보상|보험급여|요양급여|보험료|조합원|노동조합|단체협약|주주|이사회|구단|선수|교원|공무원|정리채권|회생|파산|신탁|수익자|수탁자|보험금|피보험자|보험계약|시효|헌법|평등|위헌|하였다$|했다$|이었다$|었다$|된다고|한다고|있었|하였고|하였는|하였으므로|때문이"
)
TOPIC = {
    "lease": re.compile(
        r"전입|확정일자|주민등록|보증금|수리|수선|보수|하자|원상|갱신|재계약|연장|인상|증액|차임|월세|임대료|출입|열쇠|명도|단전|단수|위약|해지|해제|책임|권리금|시설비|필요비|유익비|청구|배상|이의|포기|관리비|연체"
    ),
    "labor": re.compile(
        r"위약|배상|반환|변상|공제|상계|수당|포괄|퇴직금|퇴직급여|해고|해지|해약|사직|면직|종료|의무\s*(?:근무|근로|재직|복무)|교육비|연수비|신원보증|보증인|이의|포기|갱신|연장|벌금|감봉|책임|청구|소송|시용|수습|임금|급여|연봉|휴게|휴일|근로시간"
    ),
}  # fmt: skip
WHO = {
    "lease": re.compile(
        r"임차인|임대인|세입자|집주인|건물주|임차보증금|임대보증금|임대차|차임|월세|임대료|갑|을|전세|입주자|전입"
    ),
    "labor": re.compile(r"근로자|직원|사원|회사|사용자|사업주|종업원|퇴직|임금|급여|연봉|수당|갑|을|본인|근무|해고|근로계약"),
}


def laws():
    """법령을 옮긴 문장을 빼려고 우리가 가진 법령의 문장을 모은다."""
    out = set()
    for f in (ROOT / "data/raw/laws").glob("*.md"):
        out |= {key(x) for x in sents(re.sub(r"[*#`]", "", f.read_text(encoding="utf8")))}
    return [x for x in out if len(x) >= 12]


def clauses(text, kind):
    t = text.split("## 판례내용", 1)[-1]
    m = re.search(r"\n[^\n]{0,12}관[계련]\s*법[령률][^\n]{0,20}\n", t)
    t = t[: m.start()] if m else t
    got = []
    for m in QUOTE.finditer(t):
        a, b = t[max(0, m.start() - 160) : m.start()], t[m.end() : m.end() + 60]
        if STATUTE.search(a[-60:]) or SAID.match(b) or not re.search(PAPER, a + b):
            continue
        got += sents(next(x for x in m.groups() if x))
    L, i = t.split("\n"), 0
    while i < len(L) - 1:
        i += 1
        if not (re.search(PAPER, L[i - 1]) and ARTICLE.match(L[i])) or re.search(
            r"법률|시행령|법\s*[>〉\]」]?\s*$", L[i - 1][-40:]
        ):
            continue
        while i < len(L) and (not L[i].strip() or ARTICLE.match(L[i])) and not COURT.search(L[i]):
            got += sents(L[i])
            i += 1
    for s in got:
        s = re.sub(r"^(?:부터|및|또는|단|다만|한편)[ ,]+|^[\"'“”‘’\s]+|[\"'“”‘’\s]+$", "", s)
        ok = END.search(s) and WHO[kind].search(s) and TOPIC[kind].search(s) and not COURT.search(s) and not TALK.search(s)
        if ok and 12 <= len(key(s)) and len(s) <= 260:
            yield s


def main():
    from rapidfuzz import fuzz, process

    R, seen = [], set()
    for line in open(RAW, encoding="utf8"):
        r = json.loads(line)
        for s in clauses(r["t"], r["k"]):
            if key(s) not in seen:
                seen.add(key(s))
                R.append({"f": r["f"], "k": r["k"], "t": s})
    law = laws()
    far = []
    for i in range(0, len(R), 1000):
        b = R[i : i + 1000]
        m = process.cdist([key(r["t"]) for r in b], law, scorer=fuzz.ratio, score_cutoff=70, workers=6).max(1)
        far += [r for r, v in zip(b, m) if v < 70]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in far)
    print("문장", len(R), "법령과 비슷한 문장을 뺀 뒤", Counter(r["k"] for r in far), "판결", len({r["f"] for r in far}))


if __name__ == "__main__":
    main()
