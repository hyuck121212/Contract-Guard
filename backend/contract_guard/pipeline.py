"""문서 분석 전체 흐름. 결과는 메모리 세션에만 두고 디스크에 쓰지 않는다."""

import time

import cv2

from . import config, ingest, nlp, structure
from .fields import FIELDS, label
from .normalize import normalize, parse_amount
from .privacy import spans
from .review import REQUIRED, Review, checklist


class Doc:
    def __init__(self, files, chosen=None):
        """files: [(이름, bytes)]"""
        self.names, self.pages, self.lines, self.edits, self.done, self.timing = [n for n, _ in files], [], [], {}, set(), {}
        self.chosen = chosen or None
        self.raw = []
        for n, b in files:
            for im, layer in ingest.load(b):
                self.raw.append((im, layer, n))
            if len(self.raw) > ingest.MAX_PAGES:
                raise ingest.BadFile(f"한 번에 {ingest.MAX_PAGES}쪽까지 읽을 수 있습니다.")

    def read(self, progress=lambda i, n: None):
        t = time.perf_counter()
        n = len(self.raw)
        for i, (im, layer, name) in enumerate(self.raw):
            if time.perf_counter() - t > config.MAX_READ_S:
                raise ingest.BadFile(f"{n}쪽 중 {i}쪽까지 읽고 시간 한도를 넘어 멈췄습니다. 쪽을 나누어 올려 주세요.")
            progress(i, n)
            self.pages.append(self._page(ingest.process(im, layer), name))
        self.raw = []
        self.timing["ocr_s"] = round(time.perf_counter() - t, 2)
        self.relines()
        self.analyze()

    def _page(self, r, name):
        ok, jpg = cv2.imencode(".jpg", r["image"], [cv2.IMWRITE_JPEG_QUALITY, 86])
        h, w = r["image"].shape[:2]
        return {
            "jpg": jpg.tobytes(),
            "w": w,
            "h": h,
            "lines": r["lines"],
            "quality": r["quality"],
            "source": r["source"],
            "printed": r["printed"],
            "transform": r["transform"],
            "file": name,
        }

    def rotate(self, i, deg):
        import numpy as np

        p = self.pages[i]
        im = cv2.imdecode(np.frombuffer(p["jpg"], np.uint8), 1)
        self.pages[i] = self._page(ingest.process(im, None, deg, False), p["file"])
        self.edits.clear()
        self.relines()
        self.analyze()

    def arrange(self, order):
        self.pages = [self.pages[i] for i in order]
        self.edits.clear()
        self.relines()
        self.analyze()

    def relines(self):
        self.lines = []
        for i, p in enumerate(self.pages):
            for l in p["lines"]:
                l["id"] = len(self.lines)
                l["page"] = i + 1
                self.lines.append(l)

    def edit_line(self, lid, text):
        l = self.lines[lid]
        l.setdefault("original", l["text"])
        n = len(text)
        m = max(1, len(l["text"]))
        for b in l["boxes"]:
            b["start"], b["end"] = round(b["start"] * n / m), round(b["end"] * n / m)
            if text != l["text"]:
                b.pop("lo", None)
                b.pop("hi", None)
        l["text"], l["conf"], l["digit_conflict"], l["edited"] = text, 1.0, False, True

    def analyze(self):
        t = time.perf_counter()
        pg = [{"page": i + 1, "lines": p["lines"]} for i, p in enumerate(self.pages)]
        self.segs = structure.segments(pg)
        for s in self.segs:
            s["boxes"] = structure.boxes(s, self.lines)
        text = "\n".join(l["text"] for l in self.lines)
        self.auto_type, self.auto_conf, self.probs = nlp.doc_type(text) if text.strip() else ("other", 0.0, {})
        self.type = self.chosen or self.auto_type
        self.fields = nlp.fields(self.segs, self.lines, nlp.analyze(self.segs, self.lines), self.type)
        for k, raw in self.edits.items():
            old = next((f for f in self.fields if f["key"] == k), None)
            self.fields = [f for f in self.fields if f["key"] != k]
            if raw is None:
                continue
            v = normalize(k, raw)
            self.fields.append(
                {
                    "key": k,
                    "label": label(k, self.type),
                    "raw": raw,
                    "value": v,
                    "confidence": 1.0,
                    "source": "user",
                    "page": old["page"] if old else 1,
                    "boxes": old["boxes"] if old else [],
                    "line_ids": old["line_ids"] if old else [],
                    "context": old["context"] if old else [raw],
                    "mismatch": parse_amount(raw)["mismatch"] if isinstance(v, int) else False,
                    "review": [] if v is not None else ["값의 형식을 확정하지 못했습니다."],
                    "status": "extracted" if v is not None else "needs_confirmation",
                    "edited": True,
                }
            )
        for f in self.fields:
            f["label"] = label(f["key"], self.type)
        o = list(FIELDS)
        self.fields.sort(key=lambda f: o.index(f["key"]))
        self.review()
        self.timing["analyze_s"] = round(time.perf_counter() - t, 2)

    def review(self):
        self.findings = Review(
            self.type,
            self.fields,
            self.segs,
            [{"page": i + 1, "warnings": p["quality"]["warnings"], "printed": p["printed"]} for i, p in enumerate(self.pages)],
        ).run()
        self.check = checklist(self.type)

    def unread_pages(self):
        """글자를 거의 읽지 못한 쪽. '확인할 문구 없음'과 '검토하지 못함'을 구분하려고 따로 알린다."""
        n = [0] * len(self.pages)
        for l in self.lines:
            n[l["page"] - 1] += len(l["text"].replace(" ", ""))
        return [i + 1 for i, k in enumerate(n) if k < 15]

    def view(self):
        c = {
            k: sum(f["status"] == k for f in self.findings)
            for k in ("needs_confirmation", "missing", "external_required", "consistent")
        }
        names = [f["raw"] for f in self.fields if f["key"] in ("PARTY_A", "PARTY_B")]
        pii = [
            {
                "page": l["page"],
                "kind": k,
                "boxes": structure.boxes({"text": l["text"], "map": [(0, len(l["text"]), l["id"])]}, self.lines, a, b, pad=0.45),
            }
            for l in self.lines
            for a, b, k in spans(l["text"], names)
        ]
        return {
            "files": self.names,
            "type": self.type,
            "type_confirmed": bool(self.chosen),
            "auto_type": self.auto_type,
            "auto_confidence": round(self.auto_conf, 3),
            "type_probs": self.probs,
            "expected_fields": [{"key": k, "label": label(k, self.type)} for k in REQUIRED[self.type]],
            "pages": [
                {
                    "page": i + 1,
                    "width": p["w"],
                    "height": p["h"],
                    "quality": p["quality"],
                    "source": p["source"],
                    "printed": p["printed"],
                    "file": p["file"],
                }
                for i, p in enumerate(self.pages)
            ],
            "lines": [
                {
                    k: l.get(k)
                    for k in ("id", "page", "text", "conf", "boxes", "digit_conflict", "separator_fixed", "edited", "original")
                }
                for l in self.lines
            ],
            "segments": [
                {k: s.get(k) for k in ("id", "page", "text", "boxes", "clause", "attention", "attention_conf", "line_ids")}
                for s in self.segs
            ],
            "fields": self.fields,
            "findings": self.findings,
            "checklist": [dict(x, done=x["id"] in self.done) for x in self.check],
            "summary": c
            | {"checks_run": len(REQUIRED[self.type]) + len(self.segs) if self.segs else 0, "unread_pages": self.unread_pages()},
            "pii": pii,
            "timing": self.timing,
            "external_verification": "not_performed",
        }
