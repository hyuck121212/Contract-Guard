"""로컬 PDF 보고서. 기본값은 개인정보 가림."""

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import knowledge as K
from .config import ROOT
from .privacy import deep
from .review import TYPES

ST = {
    "needs_confirmation": "확인 필요",
    "missing": "정보 부족",
    "external_required": "외부 확인 필요",
    "consistent": "문서 내 일치",
    "not_applicable": "해당 없음",
}
NAVY, TEAL, ORANGE, GRAY = (colors.HexColor(c) for c in ("#14304a", "#0f766e", "#b45309", "#5b6b79"))


def fonts():
    if "KR" not in pdfmetrics.getRegisteredFontNames():
        d = ROOT / "assets/fonts"
        pdfmetrics.registerFont(TTFont("KR", str(d / "NanumGothic-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("KRB", str(d / "NanumGothic-Bold.ttf")))
        pdfmetrics.registerFontFamily("KR", normal="KR", bold="KRB", italic="KR", boldItalic="KRB")


def export_doc(doc, mask=True, include=("fields", "findings", "checklist")):
    names = [f["raw"] for f in doc["fields"] if f["key"] in ("PARTY_A", "PARTY_B")] if mask else []
    o = {
        "type": doc["type"],
        "type_label": TYPES[doc["type"]],
        "type_confirmed_by_user": doc["type_confirmed"],
        "summary": doc["summary"],
        "pages": [{k: p[k] for k in ("page", "source", "quality")} for p in doc["pages"]],
        "fields": [{k: f[k] for k in ("key", "label", "raw", "value", "page", "status", "edited")} for f in doc["fields"]]
        if "fields" in include
        else [],
        "findings": [
            {
                k: f.get(k)
                for k in (
                    "id",
                    "status",
                    "severity",
                    "title",
                    "explanation",
                    "next_step",
                    "question",
                    "applies_when",
                    "evidence",
                    "sources",
                    "legal_conclusion",
                )
            }
            for f in doc["findings"]
        ]
        if "findings" in include
        else [],
        "checklist": [{k: c[k] for k in ("text", "done", "link")} for c in doc["checklist"]] if "checklist" in include else [],
        "external_verification": "not_performed",
        "knowledge_as_of": K.meta()["as_of"],
        "masked": mask,
        "limitations": [
            "이 보고서는 계약서 검토를 돕는 자료이며 법률 자문이 아닙니다.",
            "사기 여부, 안전성, 법적 효력을 판정하지 않습니다.",
            "확인 필요 항목이 없다는 사실이 계약의 안전을 뜻하지 않습니다.",
        ],
    }
    return deep(o, names) if mask else o


def pdf(doc, mask=True, include=("fields", "findings", "checklist")):
    fonts()
    d = export_doc(doc, mask, include)
    b = io.BytesIO()
    s = lambda n, sz, c=colors.black, f="KR", **k: ParagraphStyle(
        n, fontName=f, fontSize=sz, leading=sz * 1.55, textColor=c, wordWrap="CJK", **k
    )
    H1, H2, B, BB, SM, W = (
        s("a", 19, NAVY, "KRB"),
        s("b", 12.5, NAVY, "KRB", spaceBefore=12, spaceAfter=5),
        s("c", 9.5),
        s("d", 10, NAVY, "KRB"),
        s("e", 8, GRAY),
        s("w", 9, colors.white, "KRB"),
    )
    P = lambda t, st=B: Paragraph(escape(str(t)).replace("\n", "<br/>"), st)
    el = [
        P("계약서 검토 보고서", H1),
        P(
            f"{d['type_label']} · {len(d['pages'])}쪽 · 법령 기준일 {d['knowledge_as_of']}"
            + (" · 개인정보 가림" if mask else ""),
            SM,
        ),
        Spacer(1, 6),
    ]
    c = d["summary"]
    t = Table(
        [
            [P("확인 필요", W), P("정보 부족", W), P("문서 내 일치", W), P("검사한 항목", W)],
            [
                P(f"{c['needs_confirmation']}건", BB),
                P(f"{c['missing']}건", BB),
                P(f"{c['consistent']}건", BB),
                P(f"{c['checks_run']}개", BB),
            ],
        ],
        colWidths=[43 * mm] * 4,
    )
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("BOX", (0, 0), (-1, -1), 0.6, NAVY),
                ("INNERGRID", (0, 1), (-1, -1), 0.4, colors.lightgrey),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    el.append(t)
    u = c.get("unread_pages", [])
    if u:
        el.append(
            P(
                (
                    "글자를 읽지 못해 이 문서는 검토하지 못했습니다."
                    if len(u) == len(d["pages"])
                    else f"{', '.join(map(str, u))}쪽은 글자를 거의 읽지 못해 검토에서 빠졌습니다."
                )
                + " 다시 촬영하거나 원본 PDF로 확인하세요.",
                s("u", 10, ORANGE, "KRB", spaceBefore=6),
            )
        )
    if d["fields"]:
        el.append(P("추출한 내용", H2))
        rows = [[P("항목", W), P("문서에 적힌 내용", W), P("쪽", W), P("상태", W)]] + [
            [
                P(f["label"]),
                P(f["raw"]),
                P(f["page"]),
                P("직접 수정" if f["edited"] else "확인 필요" if f["status"] == "needs_confirmation" else "추출됨"),
            ]
            for f in d["fields"]
        ]
        t = Table(rows, colWidths=[36 * mm, 98 * mm, 12 * mm, 26 * mm], repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), TEAL),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.lightgrey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        el.append(t)
    if d["findings"]:
        el.append(P("검토 결과", H2))
        for f in d["findings"]:
            if f["status"] == "consistent":
                continue
            x = [
                P(
                    f"[{ST[f['status']]}] {f['title']}",
                    s("h", 10.5, ORANGE if f["status"] == "needs_confirmation" else GRAY, "KRB", spaceBefore=7),
                ),
                P(f["explanation"]),
            ]
            x += [P(f"원문 {e['page']}쪽: “{e['quote'][:260]}”", s("q", 9, NAVY, leftIndent=8)) for e in f["evidence"][:4]] + [
                P("다음 확인: " + f["next_step"])
            ]
            if f["applies_when"]:
                x.append(P("적용 조건: " + f["applies_when"], SM))
            x += [
                P(
                    f"근거: {r['law']} {r['article']} {r['title']} (시행 {r['effective_from']}) {r['url'] if len(r['url']) < 70 else 'law.go.kr'}",
                    SM,
                )
                for r in f["sources"]
            ]
            el.append(KeepTogether(x))
    if d["checklist"]:
        el.append(P("직접 확인할 항목", H2))
        el += [
            P(("[완료] " if c["done"] else "[  ] ") + c["text"] + (f" ({c['link']['name']})" if c["link"] else ""))
            for c in d["checklist"]
        ]
    el += [Spacer(1, 10)] + [P("• " + x, SM) for x in d["limitations"]]
    foot = lambda cv, dc: (
        cv.setFont("KR", 7.5),
        cv.setFillColor(GRAY),
        cv.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Contract Guard · {cv.getPageNumber()}쪽"),
    )
    SimpleDocTemplate(
        b,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="계약서 검토 보고서",
        author="Contract Guard",
    ).build(el, onFirstPage=foot, onLaterPages=foot)
    return b.getvalue()
