"""정적 체험판 자료 만들기: 가상 샘플을 실제 서비스로 분석한 결과를 JSON·JPG로 저장한다.

먼저 `npm run build:demo`로 화면을 만든 뒤 실행하면 frontend/dist-demo/demo에 저장된다. 실제 사용자 문서는 다루지 않는다.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from fastapi.testclient import TestClient  # noqa: E402

from contract_guard.api import app  # noqa: E402

OUT = ROOT / "frontend/dist-demo/demo"
EXTRA = {
    "lease": ["이 계약 안전한가요?", "계약 기간은 언제까지인가요?"],
    "labor": ["월급은 언제 받나요?"],
    "loan": ["보증인은 얼마까지 책임지나요?"],
}


def main():
    c = TestClient(app)
    OUT.mkdir(parents=True, exist_ok=True)

    def put(name, o):
        (OUT / f"{name}.json").write_text(json.dumps(o, ensure_ascii=False), encoding="utf8")

    for n in ("types", "samples", "sources", "models", "health"):
        put(n, c.get(f"/api/{n}").json())
    ids = {}
    for s in c.get("/api/samples").json():
        i = ids[s["id"]] = c.post(f"/api/samples/{s['id']}").json()["id"]
        while (v := c.get(f"/api/documents/{i}").json())["state"] == "running":
            time.sleep(0.3)
        assert v["state"] == "done", v
        for p in v["pages"]:
            (OUT / f"{s['id']}-{p['page']}.jpg").write_bytes(c.get(f"/api/documents/{i}/pages/{p['page']}.jpg").content)
        ask = lambda q: c.post(f"/api/documents/{i}/ask", json={"question": q}).json()  # noqa: B023, E731
        qs = dict.fromkeys(EXTRA.get(s["id"], []) + ask("계약 기간은 언제까지인가요?")["suggestions"])
        A = {q: ask(q) for q in qs}
        for a in A.values():
            a["suggestions"] = list(qs)
        put(f"ask-{s['id']}", A)
        put(f"doc-{s['id']}", v | {"id": s["id"], "demo_questions": list(qs)})
        for f in ("pdf", "json"):
            (OUT / f"report-{s['id']}.{f}").write_bytes(c.get(f"/api/documents/{i}/report.{f}").content)
        print(s["id"], v["type"], v["summary"])
    put("compare", c.get("/api/compare", params={"a": ids["lease"], "b": ids["lease_v2"]}).json())


if __name__ == "__main__":
    main()
