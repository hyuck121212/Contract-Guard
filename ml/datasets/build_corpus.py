"""수집한 공식 양식에서 조항 단위 코퍼스를 만든다 (원문은 data/raw, 결과는 data/processed)."""

import hashlib
import io
import json
import re
import sys
import tempfile
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from hwp_text import extract  # noqa: E402

ART = re.compile(r"^\s*제\s*(\d+)\s*조(?:\s*의\s*\d+)?\s*[\(\[【（<]\s*([^\)\]】）>]{1,40})[\)\]】）>]\s*(.*)$")


def texts(path):
    """(내부 파일명, 본문) 목록. ZIP 묶음은 한 단계만 메모리에서 푼다."""
    b = path.read_bytes()
    if path.suffix == ".pdf":
        import pypdfium2 as pdfium

        doc = pdfium.PdfDocument(b)
        return [(path.name, "\n".join(p.get_textpage().get_text_range().replace("\r", "") for p in doc))]
    if b[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            names = z.namelist()
            if not any(re.search(r"Contents/section\d+\.xml$", n) for n in names):
                out = []
                for i in z.infolist()[:60]:
                    if i.is_dir() or i.file_size > 30_000_000:
                        continue
                    data = z.read(i)
                    if data[:2] != b"PK" and data[:4] != b"\xd0\xcf\x11\xe0":
                        continue
                    name = i.filename
                    if not i.flag_bits & 0x800:
                        name = name.encode("cp437", "ignore").decode("cp949", "ignore")
                    with tempfile.TemporaryDirectory() as d:  # 내부 경로는 쓰지 않는다(zip slip 방지)
                        f = Path(d) / "inner.bin"
                        f.write_bytes(data)
                        try:
                            out.append((name, extract(f)))
                        except Exception as e:
                            out.append((name, f"__ERROR__ {e!r}"))
                return out
    return [(path.name, extract(path))]


def clean(s):
    s = re.sub(r"[\u3000\xa0\t]+", " ", s)
    return re.sub(r" {2,}", " ", s).strip()


def articles(text):
    out, cur = [], None
    for ln in map(clean, text.split("\n")):
        if not ln:
            continue
        m = ART.match(ln)
        if m:
            cur = {"no": int(m[1]), "title": m[2].strip(), "body": m[3]}
            out.append(cur)
        elif cur is not None and len(cur["body"]) < 1500:
            cur["body"] += ("\n" if cur["body"] else "") + ln
    return [a for a in out if len(a["body"]) >= 15]


def work(job):
    path, meta = job
    docs = []
    try:
        for i, (name, t) in enumerate(texts(path)):
            if t.startswith("__ERROR__") or len(t) < 200:
                docs.append({"error": t[:80] or "본문 없음", "source_id": meta["source_id"], "inner": name})
                continue
            docs.append(
                {
                    "doc_id": f"{meta['source_id']}#{i}",
                    "source_id": meta["source_id"],
                    "title": meta["title"],
                    "inner": name,
                    "provider": meta["provider"],
                    "train_allowed": meta["train_allowed"] is True,
                    "text": t,
                    "articles": articles(t),
                }
            )
    except Exception as e:
        docs.append({"error": repr(e)[:80], "source_id": meta["source_id"]})
    return docs


if __name__ == "__main__":
    jobs = []
    for f in sorted((ROOT / "data/registry/forms").glob("*.json")):
        for r in json.loads(f.read_text(encoding="utf8")):
            if r["access_status"] == "fetched":
                jobs.append((ROOT / "data/raw/forms" / r["file"], r))
    with ProcessPoolExecutor(4) as ex:
        docs = [d for ds in ex.map(work, jobs, chunksize=4) for d in ds]
    errs = [d for d in docs if "error" in d]
    seen, uniq = set(), []
    for d in (d for d in docs if "error" not in d):
        h = hashlib.sha256(re.sub(r"\s", "", d["text"]).encode()).hexdigest()
        if h not in seen:
            seen.add(h)
            uniq.append(d)
    with open(ROOT / "data/processed/forms.jsonl", "w", encoding="utf8") as f:
        for d in uniq:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print("원본", len(jobs), "→ 문서", len(uniq), "조항", sum(len(d["articles"]) for d in uniq), "오류/본문없음", len(errs))
    for e in errs[:20]:
        print("  ", e)
    c = Counter(a["title"] for d in uniq for a in d["articles"])
    print("고유 조항 제목", len(c), c.most_common(40))
