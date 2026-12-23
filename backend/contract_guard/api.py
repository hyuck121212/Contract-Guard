"""로컬 API. 127.0.0.1에만 바인딩하고, 문서는 메모리 세션(TTL)에만 둔다. 문서 내용은 로그에 남기지 않는다."""

import json
import secrets
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import knowledge as K
from . import nlp, ocr, qa, report
from .compare import compare
from .crosscheck import crosscheck
from .config import HOST, MAX_FILE_MB, MAX_FILES, MODELS, PORT, PRIVATE, ROOT, SESSION_TTL_S
from .fields import FIELDS
from .ingest import BadFile
from .pipeline import Doc
from .review import TYPES

app = FastAPI(title="Contract Guard", docs_url="/api/docs", openapi_url="/api/openapi.json")
S: dict[str, dict] = {}
L = threading.RLock()
POOL = ThreadPoolExecutor(1)
MAX_SESSIONS = 12
OKHOST = {f"{h}:{p}" for h in ("127.0.0.1", "localhost") for p in (PORT, 5173)} | {"testserver"}


@app.middleware("http")
async def guard(req: Request, nxt):
    if req.headers.get("host") not in OKHOST:
        return JSONResponse({"detail": "허용되지 않은 접근입니다."}, 403)  # DNS rebinding 방지
    o = req.headers.get("origin")
    if o and req.method != "GET" and o.split("://")[-1] not in OKHOST:
        return JSONResponse({"detail": "허용되지 않은 출처입니다."}, 403)
    if int(req.headers.get("content-length") or 0) > (MAX_FILE_MB * MAX_FILES + 1) * 2**20:
        return JSONResponse({"detail": "전송 용량이 너무 큽니다."}, 413)
    sweep()
    r = await nxt(req)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["X-Frame-Options"] = "DENY"
    if req.url.path.startswith("/api"):
        r.headers["Cache-Control"] = "no-store"
    else:
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
    return r


def sweep():
    now = time.time()
    with L:
        for k in [k for k, v in S.items() if now - v["at"] > SESSION_TTL_S]:
            S.pop(k)


def get(i):
    with L:
        s = S.get(i)
        if not s:
            raise HTTPException(404, "문서가 없거나 보관 시간이 지나 삭제되었습니다.")
        s["at"] = time.time()
    return s


def ready(i):
    s = get(i)
    if s["state"] != "done":
        raise HTTPException(409, "아직 분석 중입니다.")
    return s


def view(i):
    s = get(i)
    o = {
        "id": i,
        "state": s["state"],
        "progress": s["progress"],
        "error": s["error"],
        "expires_in": SESSION_TTL_S,
        "synthetic": s["synthetic"],
        "title": s["title"],
    }
    return o | s["doc"].view() if s["state"] == "done" else o


def start(files, dtype, synthetic=False, title=None):
    if dtype and dtype not in TYPES:
        raise HTTPException(422, "알 수 없는 계약 유형입니다.")
    try:
        d = Doc(files, dtype or None)
    except BadFile as e:
        raise HTTPException(422, str(e)) from None
    i = secrets.token_urlsafe(16)
    s = {
        "doc": d,
        "state": "running",
        "progress": [0, len(d.raw)],
        "error": None,
        "at": time.time(),
        "synthetic": synthetic,
        "title": title,
    }
    with L:
        while len(S) >= MAX_SESSIONS:
            S.pop(min(S, key=lambda k: S[k]["at"]))
        S[i] = s

    def job():
        try:
            d.read(lambda a, n: s.update(progress=[a, n]))
            s["state"] = "done"
        except BadFile as e:
            s["state"], s["error"] = "failed", str(e)
        except Exception as e:
            low = isinstance(e, MemoryError) or "alloc" in str(e).lower() or "memory" in str(e).lower()
            s["error"] = (
                "컴퓨터의 남은 메모리가 부족해 멈췄습니다. 다른 프로그램을 닫고 다시 시도해 주세요."
                if low
                else f"분석 중 오류가 발생했습니다 ({type(e).__name__})."
            )
            s["state"] = "failed"

    POOL.submit(job)
    return {"id": i, "state": "running"}


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "knowledge": K.meta(),
        "models": {
            "ocr_det": (MODELS / "ch_PP-OCRv5_det_mobile.onnx").exists(),
            "ocr_rec": (MODELS / "korean_PP-OCRv5_rec_mobile.onnx").exists(),
            "ocr_own": ocr.own_sess() is not None,
            "nlp": nlp.model() is not None,
        },
        "local_only": True,
    }


@app.get("/api/types")
def types():
    return [{"key": k, "label": v} for k, v in TYPES.items()]


@app.get("/api/samples")
def samples():
    f = ROOT / "data/samples/index.json"
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else []


@app.post("/api/samples/{sid}")
def sample(sid: str):
    x = next((x for x in samples() if x["id"] == sid), None)
    if not x:
        raise HTTPException(404, "샘플이 없습니다.")
    return start([(p, (ROOT / "data/samples" / p).read_bytes()) for p in x["files"]], None, True, x["title"])


@app.post("/api/documents")
async def upload(files: list[UploadFile] = File(...), type: str = Form("")):
    if len(files) > MAX_FILES:
        raise HTTPException(422, f"파일은 {MAX_FILES}개까지 올릴 수 있습니다.")
    data = []
    for f in files:
        b = await f.read(MAX_FILE_MB * 2**20 + 1)
        if len(b) > MAX_FILE_MB * 2**20:
            raise HTTPException(413, f"파일 하나는 {MAX_FILE_MB}MB까지 올릴 수 있습니다.")
        data.append((Path(f.filename or "문서").name[:80], b))
    return start(data, type)


@app.get("/api/documents/{i}")
def read(i: str):
    return view(i)


@app.delete("/api/documents/{i}")
def delete(i: str):
    with L:
        S.pop(i, None)
    return {"deleted": True}


@app.get("/api/documents/{i}/pages/{n}.jpg")
def page(i: str, n: int):
    p = ready(i)["doc"].pages
    if not 1 <= n <= len(p):
        raise HTTPException(404, "페이지가 없습니다.")
    return Response(p[n - 1]["jpg"], media_type="image/jpeg")


class Patch(BaseModel):
    type: str | None = None
    fields: dict[str, str | None] | None = None
    lines: dict[int, str] | None = None
    checklist: dict[str, bool] | None = None
    order: list[int] | None = None
    rotate: dict[int, int] | None = None


@app.patch("/api/documents/{i}")
def patch(i: str, p: Patch):
    d = ready(i)["doc"]
    with L:
        if p.type is not None:
            if p.type and p.type not in TYPES:
                raise HTTPException(422, "알 수 없는 계약 유형입니다.")
            d.chosen = p.type or None
        if p.fields:
            if set(p.fields) - set(FIELDS):
                raise HTTPException(422, "알 수 없는 항목입니다.")
            d.edits.update({k: (v[:200] if v else v) or None for k, v in p.fields.items()})
        if p.lines:
            if any(not 0 <= k < len(d.lines) for k in p.lines):
                raise HTTPException(422, "없는 줄입니다.")
            for k, v in p.lines.items():
                d.edit_line(k, v[:500])
        if p.order is not None:
            if not p.order or len(set(p.order)) != len(p.order) or any(not 0 <= k < len(d.pages) for k in p.order):
                raise HTTPException(422, "페이지 순서가 올바르지 않습니다.")
            d.arrange(p.order)
        for k, v in (p.rotate or {}).items():
            if not 0 <= k < len(d.pages) or v not in (90, 180, 270):
                raise HTTPException(422, "회전 값이 올바르지 않습니다.")
            d.rotate(k, v)
        if p.checklist:
            [d.done.add(k) if v else d.done.discard(k) for k, v in p.checklist.items()]
        if p.type is not None or p.fields or p.lines:
            d.analyze()
    return view(i)


class Ask(BaseModel):
    question: str = Field(max_length=300)


@app.post("/api/documents/{i}/ask")
def ask(i: str, q: Ask):
    return qa.ask(ready(i)["doc"].view(), q.question)


@app.get("/api/compare")
def cmp(a: str, b: str):
    return compare(ready(a)["doc"].view(), ready(b)["doc"].view())


@app.get("/api/crosscheck")
def cross(a: str, b: str):
    return crosscheck(ready(a)["doc"].view(), ready(b)["doc"].view())


@app.get("/api/documents/{i}/report.{fmt}")
def rep(i: str, fmt: str, mask: bool = True, include: str = "fields,findings,checklist"):
    v = ready(i)["doc"].view()
    inc = tuple(x for x in include.split(",") if x in ("fields", "findings", "checklist"))
    if fmt == "pdf":
        return Response(
            report.pdf(v, mask, inc),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="contract-review.pdf"'},
        )
    if fmt == "json":
        return Response(
            json.dumps(report.export_doc(v, mask, inc), ensure_ascii=False, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="contract-review.json"'},
        )
    raise HTTPException(404, "지원하지 않는 형식입니다.")


def db():
    PRIVATE.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(PRIVATE / "saved.sqlite3")
    c.execute("PRAGMA secure_delete=ON")
    c.execute("CREATE TABLE IF NOT EXISTS saved(id TEXT PRIMARY KEY,name TEXT,created REAL,data TEXT)")
    return c


class Save(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    mask: bool = True


@app.post("/api/documents/{i}/save")
def save(i: str, s: Save):
    """사용자가 누른 경우에만 검토 결과를 이 컴퓨터에 저장한다. 원본 이미지는 저장하지 않는다."""
    k = secrets.token_urlsafe(8)
    c = db()
    with c:
        c.execute(
            "INSERT INTO saved VALUES(?,?,?,?)",
            (k, s.name, time.time(), json.dumps(report.export_doc(ready(i)["doc"].view(), s.mask), ensure_ascii=False)),
        )
    c.close()
    return {"id": k}


@app.get("/api/saved")
def saved():
    if not (PRIVATE / "saved.sqlite3").exists():
        return []
    c = db()
    r = [
        {"id": a, "name": b, "created": t, "report": json.loads(d)}
        for a, b, t, d in c.execute("SELECT * FROM saved ORDER BY created DESC LIMIT 50")
    ]
    c.close()
    return r


@app.delete("/api/saved/{k}")
def unsave(k: str):
    c = db()
    with c:
        n = c.execute("DELETE FROM saved WHERE id=?", (k,)).rowcount
    c.close()
    return {"deleted": n}


@app.get("/api/sources")
def sources():
    return {"meta": K.meta(), "items": K.sources()}


@app.get("/api/models")
def models():
    f = ROOT / "docs/results/summary.json"
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else {}


DIST = ROOT / "frontend/dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = (DIST / path).resolve()
        return FileResponse(f if path and f.is_file() and f.is_relative_to(DIST.resolve()) else DIST / "index.html")


def main():
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT, access_log=False)


if __name__ == "__main__":
    main()
