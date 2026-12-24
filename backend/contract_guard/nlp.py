"""학습한 다중 과제 모델(ONNX)로 문서 유형·조항·확인 개념·필드를 추론하고 규칙과 결합한다."""

import json
import re
from functools import lru_cache

import numpy as np
from tokenizers import BertWordPieceTokenizer

from . import doctype, structure
from .attention import fair, rule_attention
from .config import MODELS
from .fields import WHO_A, WHO_B, FIELDS, allowed, rule_extract
from .normalize import AMOUNT_KEYS, DATE_KEYS, normalize, parse_amount, whole
from .ocr import _sess, infer


@lru_cache(maxsize=1)
def model():
    if not (MODELS / "multitask.onnx").exists():
        return None

    return (
        _sess("multitask.onnx", 4),
        BertWordPieceTokenizer(str(MODELS / "vocab.txt"), lowercase=False),
        json.loads((MODELS / "labels.json").read_text(encoding="utf8")),
    )


@lru_cache(maxsize=1)
def attention_model():
    """확인 필요 문구만 맡는 큰 모델. 파일이 없으면 다중 과제 모델의 답을 쓴다."""
    if not (MODELS / "attention.onnx").exists():
        return None
    return _sess("attention.onnx", 4), BertWordPieceTokenizer(str(MODELS / "attention_vocab.txt"), lowercase=False)


def softmax(x):
    e = np.exp(x - x.max(-1, keepdims=True))
    return e / e.sum(-1, keepdims=True)


def _feed(tok, texts, maxlen):
    es = [tok.encode(t) for t in texts]
    n = min(maxlen, max(len(e.ids) for e in es))
    ids = np.zeros((len(es), n), np.int64)
    mask = np.zeros_like(ids)
    for i, e in enumerate(es):
        k = e.ids[:n]
        ids[i, : len(k)] = k
        mask[i, : len(k)] = 1
        ids[i, len(k) - 1] = 3
    return {"ids": ids, "mask": mask}, es


def _run(texts, maxlen):
    s, tok, lab = model()
    feed, es = _feed(tok, texts, maxlen)
    return [softmax(o) for o in infer(s, feed)], es, lab


NUMBER = re.compile(r"^\s*(?:(?:[-·•*]|\(?\d{1,2}[.)](?!\d)|[①-⑳])\s*)+")
SENTENCE = re.compile(r"(?<=[가-힣]{2}[다요]\.)\s*(?=\S)")


def attention(texts):
    """글마다 (개념 또는 none, 확률). 번호는 뜻과 상관없으므로 떼고, 여러 문장이면 하나씩 읽어 가장 확실한 문구를 고른다."""
    if not attention_model():
        return None
    s, tok = attention_model()
    lab = model()[2]["att"]
    T = [(i, x) for i, t in enumerate(texts) for x in SENTENCE.split(NUMBER.sub("", t)) if len(x.replace(" ", "")) >= 8]
    T.sort(key=lambda x: len(x[1]))
    out = [("none", 0.0)] * len(texts)
    for i in range(0, len(T), 16):
        b = T[i : i + 16]
        for (j, _), q in zip(b, softmax(infer(s, _feed(tok, [x for _, x in b], 160)[0])[0])):
            k, p = lab[int(q.argmax())], round(float(q.max()), 3)
            old, op = out[j]
            if (k != "none", p if k != "none" else -p) > (old != "none", op if old != "none" else (-op or -9)):
                out[j] = k, p  # 표시할 문장이 있으면 그중 가장 확실한 것, 없으면 가장 덜 확실한 none
    return out


def encoder_doc_type(text):
    """다중 과제 모델의 유형 확률. 긴 문서는 앞과 가운데를 읽어 평균한다."""
    if not model():
        return {}
    L = text.split("\n")
    parts = ["\n".join(L)[:1500]] + (["\n".join(L[len(L) // 2 :])[:1500]] if len(text) > 1800 else [])
    (d, *_), _, lab = _run(parts, 256)
    return dict(zip(lab["doc"], d.mean(0).tolist()))


SURE = 0.25  # 검증 자료에서 정한 보류 기준(ml/nlp/doc_type.py)


def doc_type(text):
    """→ (유형, 확률, 전체 확률). 확신이 낮으면 other로 두고 사용자가 고르게 한다."""
    p = doctype.predict(text) or encoder_doc_type(text)
    if not p:
        return "other", 0.0, {}
    k = max(p, key=p.get)
    return (k if p[k] >= SURE else "other"), p[k], {a: round(b, 4) for a, b in p.items()}


SURE_NONE = 0.9  # 모델이 "없음"을 이보다 확신하면 규칙을 쓰지 않는다. 검증 문구와 방향 점검 dev로 정했다
SURE_RISK = 0.5  # 이보다 확신이 낮은 표시는 거둔다. 개발용 계약서에서 맞힌 표시가 줄지 않는 기준
# 긴 문단에서 떼어 읽은 문장의 기준. 개발용에서 맞힌 수가 줄지 않고 학습용 공식 양식의 표시가 가장 적은 값
SURE_PART, SURE_ALONE = 0.85, 0.97

JOSA = re.compile(r"(?:으로|에게|까지|부터|은|는|이|가|을|를|과|와|로|에|의)$")


WHO = re.compile(f".*(?:사람|사업자|소비자|성명|이름|{WHO_A}|{WHO_B})")
WORD = re.compile(r"[가-힣A-Za-z0-9]")
FORM = {"REVISION": re.compile(r"\d+\s*(?:회|번|차)|(?:한|두|세|네|다섯)\s*(?:번|차례)"), "REFUND": re.compile(r"\d|한\s?달")}


FIRM_LABEL = re.compile(r"\W*(?:상\s*호|업\s*체\s*명?|(?:회사|교습소|학원|사업체)\s*명)\s*[:：]?\s*$")


def refine(k, s, a, b):
    """낱말 가운데에서 끊긴 이름을 낱말 전체로 넓히고, 날짜 뒤의 '까지·부터'로 시작일과 종료일을 바로잡는다."""
    if k in ("PARTY_A", "PARTY_B"):
        x, y = a, b
        while x > 0 and WORD.match(s[x - 1]) and WORD.match(s[x]):
            x -= 1
        while y < len(s) and WORD.match(s[y]) and WORD.match(s[y - 1]):
            y += 1
        if (
            (m := WHO.match(s[x:y])) and y - x - m.end() >= 2 and not m[0].endswith("주식회사")
        ):  # 띄어쓰기가 빠진 '빌리는사람이마루'에서 이름표를 뗀다
            x += m.end()
        if x < b and y > a and y - x <= 14:
            a, b = x, y
    elif k in ("START", "END"):
        e = whole(k, s, a, b)[1]
        if re.match(r"\s*까지", s[e:]):
            k = "END"
        elif re.match(r"\s*(?:부터|~)", s[e:]):
            k = "START"
    elif k == "HOURS" and re.search(r"휴\s*게\s*(?:시\s*간)?\W{0,4}$", s[:a]):
        k = "BREAK"
    elif k == "OBJECT" and FIRM_LABEL.match(s[:a]):
        k = "PARTY_A"
    return k, a, b


def trim(k, s, a, b):
    """태깅 경계의 공백·조사·문장부호를 정리한다."""
    while a < b and s[a] in " :：-·,(":
        a += 1
    while b > a and s[b - 1] in " ,:：.":
        b -= 1
    if k in ("PARTY_A", "PARTY_B"):
        if a and s[a - 1] == "(" and re.match(r"[주유재사합]\)", s[a:b]):
            a -= 1  # (주)가상상사의 여는 괄호는 이름의 일부다
        m = re.search(r"(?:과|와|은|는|이|가)$", s[a:b])
        if m and b - a >= 4:
            b -= 1
    elif k in AMOUNT_KEYS | DATE_KEYS | {"RATE", "BREAK", "DUE"}:
        m = JOSA.search(s[a:b])
        if m and not s[a:b].endswith("이내"):
            b -= len(m[0])
    return a, b


SENT = re.compile(r"(?<=다)\s?[.。]\s*(?=[가-힣A-Za-z0-9\"“①-⑳(])|(?<=[가-힣)])\s*;\s*")


def sentences(t):
    """긴 문단을 문장으로 나눈다. 확인 문구 모델은 문장 하나를 보고 배웠다."""
    if len(t) <= 90:
        return [t]
    out = [""]
    for x in (x.strip() for x in SENT.split(t)):
        if len(out[-1].replace(" ", "")) < 12:  # 번호나 제목만 남은 조각은 다음 문장에 붙인다
            out[-1] = f"{out[-1]} {x}".strip()
        else:
            out.append(x)
    return out


def clause_attention(texts):
    """문단마다 (확인 문구, 확률, 찾은 방법). 문장별로 모델이 읽고, '없음'의 확신이 낮은 문장에만 규칙을 쓴다."""
    parts = [sentences(t) for t in texts]
    flat = [x for p in parts for x in p]
    long = [t for t, p in zip(texts, parts) if len(p) > 1]
    got = attention(flat + long)
    if got is None:
        return None
    whole, it, out = iter(got[len(flat) :]), iter(zip(flat, got)), []
    for t, p in zip(texts, parts):
        best, need = ("none", 1.0, "model"), SURE_RISK
        if len(p) > 1:  # 문단 전체가 확실히 정상으로 읽히면 문장 하나의 표시에 더 높은 확신을 요구한다
            k, c = next(whole)
            need = SURE_PART if k != "none" or c < 0.95 else SURE_ALONE
        for x, (k, c) in (next(it) for _ in p):
            by = "model"
            if k != "none" and fair(x, k):
                k, c = "none", 1.0
            elif k != "none" and c < need:
                k, c = "none", 1 - c
            if k == "none" and c < SURE_NONE and (r := rule_attention(x)) != "none":
                k, c, by = r, None, "rule"
            if k == "none":
                best = ("none", min(best[1], c), "model") if best[0] == "none" else best
            elif best[0] == "none" or (c or 0) > (best[1] or 0):
                best = (k, c, by)
        out.append(best if len(t.replace(" ", "")) >= 8 else ("none", best[1], "model"))  # 제목·짧은 표 칸
    return out


def analyze(segs, lines):
    """segs에 clause/attention을 채우고 필드 후보 목록을 돌려준다."""
    cand = []
    if model():
        for i in range(0, len(segs), 16):
            ix = sorted(range(len(segs)), key=lambda j: len(segs[j]["text"]))[i : i + 16]
            (_, c, at, bio), es, lab = _run([segs[j]["text"] for j in ix], 160)
            for r, j in enumerate(ix):
                s = segs[j]
                s["clause"], s["clause_conf"] = lab["clause"][int(c[r].argmax())], round(float(c[r].max()), 3)
                k = int(at[r].argmax())
                s["attention"], s["attention_conf"] = lab["att"][k], round(float(at[r, k]), 3)
                cur = None
                for t, (a, b) in enumerate(es[r].offsets[: bio.shape[1]]):
                    if a == b:
                        continue
                    g = int(bio[r, t].argmax())
                    n, p = lab["bio"][g], float(bio[r, t, g])
                    if n == "O":
                        cur = None
                    elif n[0] == "B" or cur is None or cur["key"] != n[2:]:
                        cur = {"key": n[2:], "seg": s["id"], "a": a, "b": b, "p": [p], "by": "model"}
                        cand.append(cur)
                    else:
                        cur["b"] = b
                        cur["p"].append(p)
    big = clause_attention([s["text"] for s in segs]) if model() else None
    for i, s in enumerate(segs):
        if big:
            s["attention"], s["attention_conf"], s["attention_by"] = big[i]
            continue
        s["attention_by"] = "model"
        k = rule_attention(s["text"])
        if s.get("attention", "none") == "none" and k != "none" and s.get("attention_conf", 0) < SURE_NONE:
            s["attention"], s["attention_by"], s["attention_conf"] = k, "rule", None
        if len(s["text"].replace(" ", "")) < 8:
            s["attention"] = "none"  # 제목·짧은 표 칸
    for i, a, b, k in rule_extract([s["text"] for s in segs]):
        cand.append({"key": k, "seg": segs[i]["id"], "a": a, "b": b, "p": [0.6], "by": "rule"})
    return cand


UNSURE_AMOUNT, UNSURE = 0.9, 0.8  # 검증 자료의 금액 오류 12건을 모두 확인 대상으로 돌리는 가장 낮은 기준


RULE_FIRST = {"PARTY_A", "PARTY_B", "OBJECT", "PLACE", "JOB", "HOURS", "BREAK", "START", "END", "HANDOVER"}


def PICK(x):
    """확신하는 모델 값 → 이름표가 붙은 규칙 값 → 확신이 낮은 모델 값 순서로 고른다. 금액이나 조건은 늘 모델이 먼저다."""
    sure = 1 if x["by"] == "rule" else 2 if x["conf"] >= UNSURE or x["key"] not in RULE_FIRST else 0
    return x["ok"], x["alone"], sure, round(x["conf"], 1), -x["seg"]


def vote(by):
    """금액이나 날짜 표현 하나에는 항목 하나만 남긴다. 모델이 글자마다 다르게 찍으면 확률 합이 큰 쪽을 고른다."""
    sums = {}
    for k, xs in by.items():
        for x in xs:
            if x["by"] == "model" and k in AMOUNT_KEYS | DATE_KEYS:
                t = sums.setdefault((x["seg"], x["a"], x["b"]), {})
                t[k] = t.get(k, 0) + x["w"]
    out = {}
    for k, xs in by.items():
        seen = set()
        for x in xs:
            t = sums.get((x["seg"], x["a"], x["b"])) if x["by"] == "model" else None
            if t and k in t:
                if k != max(t, key=t.get) or (x["seg"], x["a"]) in seen:
                    continue
                seen.add((x["seg"], x["a"]))
                x = x | {"conf": round(t[k] / sum(t.values()) * x["conf"], 3)}
            out.setdefault(k, []).append(x)
    return out


def fields(segs, lines, cand, dtype="other"):
    """유형에 맞는 필드별 후보 중 하나를 고른다: 정규화 가능 여부 → 모델 확률 → 먼저 나온 순서."""
    by = {}
    S = {s["id"]: s for s in segs}
    for c in cand:
        s = S[c["seg"]]
        k, a, b = refine(c["key"], s["text"], c["a"], c["b"])
        if not allowed(k, dtype):
            continue
        c = c | {"key": k}
        a, b = trim(k, s["text"], a, b)
        if a >= b:
            continue
        a, b, sound = whole(c["key"], s["text"], a, b)
        raw = s["text"][a:b]
        v = normalize(c["key"], raw) if sound else None
        if k in ("PARTY_A", "PARTY_B") and len(re.sub(r"\W", "", raw)) < 2 or k in FORM and not FORM[k].search(raw):
            continue
        p = float(np.mean(c["p"]))
        typed = c["key"] in AMOUNT_KEYS | DATE_KEYS | {"HOURS", "BREAK", "RATE"}
        if c["by"] == "model" and p < 0.45:
            continue
        if typed and v is None and not re.search(r"\d|[일이삼사오육칠팔구십백천만억]{3}", raw):
            continue
        by.setdefault(c["key"], []).append(
            {
                "key": c["key"],
                "raw": raw,
                "value": v,
                "conf": round(p, 3),
                "by": c["by"],
                "seg": s["id"],
                "a": a,
                "b": b,
                "ok": v is not None,
                "w": float(np.sum(c["p"])),
                "alone": k == "DATE" and not s["text"].replace(raw, "").strip(" ().·일"),  # 날짜만 적힌 줄은 작성일이다
            }
        )
    by = vote(by)
    if by.get("PARTY_A") and by.get("PARTY_B"):  # 한 이름이 양쪽에 잡히면 덜 확실한 쪽에서 뺀다
        A, B = (max(by[k], key=PICK) for k in ("PARTY_A", "PARTY_B"))
        if A["raw"] == B["raw"]:
            k = "PARTY_A" if PICK(A) < PICK(B) else "PARTY_B"
            by[k] = [x for x in by[k] if x["raw"] != A["raw"]]
    out = []
    for k in FIELDS:
        if not by.get(k):
            continue
        c = max(by[k], key=PICK)
        s = S[c["seg"]]
        bx = structure.boxes(s, lines, c["a"], c["b"])
        lids = [l for x, y, l in s["map"] if x < c["b"] and y > c["a"]]
        L = [lines[l] for l in lids]
        mis = k in AMOUNT_KEYS and parse_amount(c["raw"])["mismatch"]
        why = []
        if any(l["digit_conflict"] for l in L) and k in AMOUNT_KEYS | DATE_KEYS | {"HOURS", "RATE", "BREAK"}:
            why.append("두 인식 모델이 숫자를 다르게 읽었습니다.")
        if min((l["conf"] for l in L), default=1) < 0.85:
            why.append("글자 판독 신뢰도가 낮습니다.")
        if c["by"] == "model" and c["conf"] < (UNSURE_AMOUNT if k in AMOUNT_KEYS else UNSURE):
            why.append("모델이 어떤 항목인지 확신하지 못했습니다. 원문과 비교해 주세요.")
        if c["value"] is None:
            why.append("값의 형식을 확정하지 못했습니다.")
        if any(
            o["ok"] and o["value"] != c["value"] and o["by"] == "model" and o["conf"] > 0.7 for o in by[k]
        ) and k in AMOUNT_KEYS | {"START", "END", "RATE"}:
            why.append("문서의 다른 위치에 다른 값이 있습니다.")
        out.append(
            {
                "key": k,
                "label": FIELDS[k],
                "raw": c["raw"],
                "value": c["value"],
                "confidence": c["conf"],
                "source": c["by"],
                "page": s["page"],
                "boxes": bx,
                "line_ids": lids,
                "context": [s["text"]],
                "mismatch": mis,
                "review": why,
                "status": "needs_confirmation" if why or mis else "extracted",
                "edited": False,
            }
        )
    return out
