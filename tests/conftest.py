import io
import time

import pytest
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from contract_guard.config import ROOT

FONT = str(ROOT / "assets/fonts/NanumGothic-Regular.ttf")
LEASE = [
    "주택임대차계약서",
    "임대인 홍가상과 임차인 김연습은 아래와 같이 임대차계약을 체결한다.",
    "소재지 : 가상시 연습구 예시로 7, 101동 502호",
    "보증금 : 금 30,000,000원",
    "계약금 : 금 3,000,000원 은 계약 시에 지불하고 영수함",
    "잔금 : 금 27,000,000원 은 2026년 10월 1일에 지불한다",
    "임대차기간은 2026년 10월 1일부터 2028년 9월 30일까지로 한다.",
    "특약사항",
    "1. 임차인은 전입신고를 하지 않기로 한다.",
    "2026년 9월 10일",
    "연락처 010-1234-5678 주민등록번호 900101-1234567",
]


def image(lines, size=(1240, 1000), fmt="PNG", px=30):
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, px)
    for i, t in enumerate(lines):
        d.text((70, 50 + i * px * 2), t, fill="black", font=f)
    b = io.BytesIO()
    im.save(b, fmt)
    return b.getvalue()


def pdf(pages, encrypt=None):
    pdfmetrics.registerFont(TTFont("T", FONT))
    b = io.BytesIO()
    c = canvas.Canvas(b, A4, encrypt=encrypt)
    for lines in pages:
        c.setFont("T", 12)
        for i, t in enumerate(lines):
            c.drawString(50, 790 - i * 24, t)
        c.showPage()
    c.save()
    return b.getvalue()


@pytest.fixture(scope="session")
def client(tmp_path_factory):
    from fastapi.testclient import TestClient

    from contract_guard import api

    api.PRIVATE = tmp_path_factory.mktemp("private")
    return TestClient(api.app)


@pytest.fixture(scope="session")
def analyze(client):
    def run(*files, type=""):
        r = client.post("/api/documents", files=[("files", f) for f in files], data={"type": type})
        assert r.status_code == 200, r.text
        i = r.json()["id"]
        for _ in range(600):
            v = client.get(f"/api/documents/{i}").json()
            if v["state"] != "running":
                break
            time.sleep(0.1)
        assert v["state"] == "done", v
        return v

    return run


@pytest.fixture(scope="session")
def lease(analyze):
    return analyze(("계약서.pdf", pdf([LEASE]), "application/pdf"), type="lease")
