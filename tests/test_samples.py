"""저장소에 든 가상 샘플 전부를 실제 OCR·모델 경로로 분석해 유형별 핵심 결과를 확인한다."""

import json
import time

import pytest

from contract_guard.config import MODELS, ROOT

SAMPLES = [s["id"] for s in json.loads((ROOT / "data/samples/index.json").read_text(encoding="utf8"))]
TYPE = {
    "lease": "lease",
    "lease_v2": "lease",
    "sale": "sale",
    "labor": "labor",
    "service": "service",
    "consumer": "consumer",
    "goods": "goods",
    "loan": "loan",
}


@pytest.fixture(scope="module")
def docs(client):
    out = {}
    for s in SAMPLES:
        i = client.post(f"/api/samples/{s}").json()["id"]
        for _ in range(1200):
            v = client.get(f"/api/documents/{i}").json()
            if v["state"] != "running":
                break
            time.sleep(0.1)
        assert v["state"] == "done", (s, v.get("error"))
        out[s] = v
    return out


@pytest.mark.skipif(not (MODELS / "multitask.onnx").exists(), reason="문서 유형 모델 없음")
@pytest.mark.parametrize("s", SAMPLES)
def test_type_and_fields(docs, s):
    v = docs[s]
    assert v["type"] == TYPE[s], (v["type"], v["type_probs"])
    assert len(v["fields"]) >= 4 and all(f["boxes"] and f["page"] for f in v["fields"])
    for f in v["findings"]:
        if f["status"] == "needs_confirmation":
            assert f["explanation"] and f["next_step"] and f["evidence"], f["id"]
            assert all(
                e["quote"].replace(" ", "") in "".join(x["text"] for x in v["segments"]).replace(" ", "") for e in f["evidence"]
            ), f["id"]


@pytest.mark.parametrize(
    "s,words",
    [
        ("lease", ["합계", "전입신고"]),
        ("labor", ["휴게", "위약"]),
        ("service", ["지식재산권", "대금"]),
        ("consumer", ["환불"]),
        ("loan", ["이자"]),
    ],
)
def test_expected_findings(docs, s, words):
    t = " ".join(f["title"] for f in docs[s]["findings"] if f["status"] == "needs_confirmation")
    assert all(w in t for w in words), t


def test_protective_clauses_are_not_flagged(docs):
    """임차인을 보호하도록 고친 수정본의 특약을 반대 뜻으로 표시하면 안 된다."""
    bad = [f["title"] for f in docs["lease_v2"]["findings"] if f["status"] == "needs_confirmation"]
    assert not [t for t in bad if any(w in t for w in ("수리", "전입신고", "보증금 반환"))], bad
