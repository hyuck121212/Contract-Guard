"""법원 판결문에서 임대차·근로 사건을 모은다. 판결은 보호받지 못하는 저작물이다(저작권법 제7조).

국가법령정보센터의 판례를 옮겨 둔 GitHub 저장소 legalize-kr/precedent-kr를 시점을 고정해 받는다(압축 약 320MB).
압축은 풀지 않고 읽으면서 고르고, 받은 파일은 지운다. 원본: data/raw/cases/cases.jsonl
시험과 학습에 쓴 조항이 나온 판결 목록: data/registry/cases.json

python scripts/collect_cases.py            # 받아서 고르기
python scripts/collect_cases.py --registry # 쓴 판결의 목록만 다시 만들기
"""

import json
import re
import sys
import tarfile
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/cases"
REG = ROOT / "data/registry/cases.json"
REPO, SHA = "legalize-kr/precedent-kr", "52eb2930b181d01fe574ba544f18e94092322f20"
LEASE = re.compile(r"임대차|임차인|전세금")
LABOR = re.compile(r"근로계약|취업규칙|연봉|사직|퇴직금|근로자|고용계약|근로기준법")
LABELS = ("ml/eval/court_labels.json", "ml/datasets/court_train.json")


def pick(name, text):
    """임대차 또는 근로 사건이면 종류를, 아니면 None을 준다."""
    field = name.split("/")[1]
    if field in ("세무", "특허", "선거·특별") or field == "형사" and not re.search("근로기준법|퇴직급여", text):
        return None
    a, b = len(LEASE.findall(text)), len(LABOR.findall(text))
    return None if max(a, b) < 2 else "lease" if a >= b else "labor"


def collect():
    RAW.mkdir(parents=True, exist_ok=True)
    tar, n = RAW / "precedent.tar.gz", Counter()
    urllib.request.urlretrieve(f"https://codeload.github.com/{REPO}/tar.gz/{SHA}", tar)
    with tarfile.open(tar, "r|gz") as T, open(RAW / "cases.jsonl", "w", encoding="utf8") as out:
        for m in T:
            if not m.name.endswith(".md") or m.name.count("/") < 2:
                continue
            text = T.extractfile(m).read().decode("utf8", "ignore")
            if kind := pick(m.name, text):
                n[kind] += 1
                out.write(json.dumps({"f": m.name.split("/", 1)[1], "k": kind, "t": text}, ensure_ascii=False) + "\n")
    tar.unlink()
    print(dict(n))


def registry():
    use = {}
    for p in LABELS:
        for split, X in json.loads((ROOT / p).read_text(encoding="utf8")).items():
            for x in X:
                use.setdefault(x[0], Counter())[split] += 1
    out = []
    for line in open(RAW / "cases.jsonl", encoding="utf8"):
        r = json.loads(line)
        if r["f"] not in use:
            continue
        head = dict(re.findall(r"^([^\s:]+):\s*'?(.*?)'?\s*$", r["t"].split("---")[1], re.M))
        out.append({"file": r["f"], "kind": r["k"], "used": dict(use[r["f"]]), "meta": head})
    print("판결", len(out), "/", len(use), out[0])
    D = {"source": f"https://github.com/{REPO}", "commit": SHA, "license": "저작권법 제7조(보호받지 못하는 저작물)"}
    rows = [
        {"case": o["meta"].get("사건번호"), "court": o["meta"].get("법원명"), "date": o["meta"].get("선고일자")}
        | {"origin_url": o["meta"].get("출처"), "file": o["file"], "kind": o["kind"], "clauses": o["used"]}
        for o in sorted(out, key=lambda o: o["file"])
    ]
    REG.write_text(json.dumps(D | {"judgments": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    if "--registry" not in sys.argv:
        collect()
    if all((ROOT / p).exists() for p in LABELS):
        registry()
