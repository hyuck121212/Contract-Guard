"""실험 결과 파일을 모아 앱의 성능 화면(docs/results/summary.json), 분할 해시, CSV, 그래프를 만든다.

숫자는 모두 결과 파일에서 읽는다. 파일이 없는 실험은 빈칸이 아니라 NOT_RUN으로 남긴다.
"""

import csv
import hashlib
import json
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RES, TR = ROOT / "docs/results", ROOT / "models/trained"
INK, SUB, GRID, HI, LO = "#14304a", "#52616e", "#dfe5ea", "#0f766e", "#a9b5bf"
OCR = {
    "tesseract_fast": "Tesseract 5 (fast)",
    "tesseract_best": "Tesseract 5 (best)",
    "easyocr": "EasyOCR (한국어)",
    "ppocrv5": "PP-OCRv5 mobile",
    "linenet": "자체 학습 LineNet",
}
COND = {"clean": "깨끗한 인쇄", "scan": "스캔", "photo": "촬영", "lowres": "저해상도"}


def read(p):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf8")) if p.exists() else None


def pc(v, d=1):
    return "NOT_RUN" if v is None else f"{v * 100 + 1e-6:.{d}f}%"  # 87.55가 87.5로 내려가지 않게


def get(o, *ks):
    for k in ks:
        if o is None:
            return None
        o = o.get(k)
    return o


def splits():
    """분할 파일의 해시와 계열 겹침 여부를 남긴다."""
    out = {}
    fam = {}
    for sp in ("train", "val", "test"):
        f = ROOT / f"data/processed/synth_{sp}.jsonl"
        D = [json.loads(x) for x in open(f, encoding="utf8")]
        fam[sp] = {d["family"] for d in D}
        lines = {x["text"] for d in D for x in d["lines"]}
        att = {x["text"].lstrip("0123456789.)- ") for d in D for x in d["lines"] if x["attention"] != "none"}
        out[sp] = {
            "file": f.name,
            "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
            "docs": len(D),
            "families": sorted(fam[sp]),
            "unique_lines": len(lines),
            "_l": lines,
            "_a": att,
        }
    out["check"] = (
        {f"family_overlap_{a}_{b}": len(fam[a] & fam[b]) for a, b in (("train", "val"), ("train", "test"), ("val", "test"))}
        | {
            f"attention_sentence_overlap_{a}_{b}": len(out[a]["_a"] & out[b]["_a"])
            for a, b in (("train", "val"), ("train", "test"), ("val", "test"))
        }
        | {
            f"any_line_overlap_{a}_{b}": len(out[a]["_l"] & out[b]["_l"])
            for a, b in (("train", "val"), ("train", "test"), ("val", "test"))
        }
    )
    for sp in ("train", "val", "test"):
        del out[sp]["_l"], out[sp]["_a"]
    (RES / "splits.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf8")
    return out


def axis(ax, title, xmax=1.0):
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold", pad=8)
    ax.set_xlim(0, xmax)
    ax.tick_params(length=0, colors=SUB, labelsize=9)
    ax.set_xticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.spines["left"].set_visible(True)
    ax.spines["left"].set_color(GRID)


def bars(ax, names, vals, title, hi, xmax=1.0, fmt="{:.1f}%"):
    y = range(len(names))
    ax.barh(y, [v or 0 for v in vals], height=0.52, color=[HI if n == hi else LO for n in names])
    for i, v in enumerate(vals):
        ax.text((v or 0) + xmax * 0.015, i, "NOT_RUN" if v is None else fmt.format(v * 100), va="center", fontsize=9, color=INK)
    ax.set_yticks(list(y), names)
    ax.invert_yaxis()
    axis(ax, title, xmax * 1.18)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(RES / name, dpi=150, facecolor="white")
    plt.close(fig)


def main():
    for f in ("Regular", "Bold"):
        font_manager.fontManager.addfont(str(ROOT / f"assets/fonts/NanumGothic-{f}.ttf"))
    plt.rcParams["font.family"] = "NanumGothic"
    plt.rcParams["axes.unicode_minus"] = False
    (RES / "nlp").mkdir(parents=True, exist_ok=True)
    for d in TR.iterdir():
        for f in d.glob("*.json*") if d.is_dir() else ():
            shutil.copy(f, RES / "nlp" / f"{d.name}_{f.name}")
    split = splits()
    o = {e: read(RES / f"ocr/{e}.json") for e in OCR}
    lat = read(RES / "ocr/latency.json")
    # 문구 기준 모델은 KoELECTRA와 같은 방향 짝 문장까지 넣고 다시 학습한 v3
    tf = {k: read(TR / f"tfidf_{v}/metrics_{k}.json") for k, v in (("doc", "v2"), ("clause", "v2"), ("att", "v3"))}
    v1, v2, v3, v4 = (read(TR / f"multitask{k}/metrics.json") for k in ("", "_v2", "_v3", "_v4"))
    am = read(RES / "attention.json")
    rt, pg, rv = read(RES / "runtime_text.json"), read(RES / "runtime_page.json"), read(RES / "retrieval.json")
    fd, rc, ri, pr, co = (
        read(RES / f"{k}.json") for k in ("fresh_docs", "real_clauses", "real_images", "press_clauses", "court_clauses")
    )
    S = []

    def add(i, title, note, cols, rows, best=None):
        S.append(
            {"id": i, "title": title, "note": note, "columns": cols, "rows": rows} | ({"best": best} if best is not None else {})
        )

    of = lambda o, a, b: f"{o[a]}/{o[b]}" if o else "NOT_RUN"  # noqa: E731
    V = {"v1": "처음 모델", "v2": "격식체 추가", "v3": "실제 약관 추가", "v4": "임대차·근로 추가"}
    add(
        "general",
        "처음 보는 자료",
        "학습 자료와 만드는 방법이 다른 자료다. 실제 약관 조항은 공정거래위원회 약관 결정문에서 옮겼고, 계약서는 양식 없이 새로 쓴 가상 문서 12건이다. 틀린 이유는 따로 둔 개발용에서만 살폈고, 이 표는 합계만 본 최종용의 결과다. 항목 추출은 정규화한 값, 글자 항목은 80% 넘게 같으면 맞은 것으로 셌다.",
        [
            "버전",
            "실제 위험 문구 표시",
            "실제 정상 조항 오표시",
            "그림으로 넣었을 때 표시",
            "새 계약서 항목 F1",
            "새 계약서 위험 문구 표시",
        ],
        [
            [
                n,
                of(get(rc, k, "final"), "flagged", "risk"),
                of(get(rc, k, "final"), "plain_flagged", "plain"),
                of(get(ri, k, "final"), "flagged", "risk"),
                pc(get(fd, k, "final", "fields", "all", "f1")),
                of(get(fd, k, "final", "attention"), "risk_flagged", "risk"),
            ]
            for k, n in V.items()
        ],
        3,
    )
    add(
        "court",
        "실제 임대차·근로 계약 조항",
        "법원 판결문에 인용된 실제 계약 조항이다. 학습에 쓴 판결과 겹치지 않는 최종용의 합계다. 임대차 위험 조항은 수가 적어 모두 시험에만 쓰고 학습에는 넣지 않았다. 위험은 다시 확인할 문구라는 뜻이며 법원이 무효로 봤다는 뜻이 아니다.",
        ["버전", "임대차 위험 조항 표시", "임대차 정상 조항 오표시", "근로 위험 조항 표시", "근로 정상 조항 오표시"],
        [
            [
                n,
                *(
                    of(get(co, k, "final", w), *q)
                    for w in ("lease", "labor")
                    for q in (("flagged", "risk"), ("plain_flagged", "plain"))
                ),
            ]
            for k, n in V.items()
            if k in ("v3", "v4")
        ],
        1,
    )
    add(
        "press",
        "고치기 전과 후의 실제 약관",
        "공정거래위원회가 고치게 한 약관의 전·후 비교표다. 고친 문장은 낱말이 거의 같고 뜻만 달라 가장 헷갈린다. 학습에 쓴 보도자료와 겹치지 않는 최종용의 합계다.",
        ["버전", "고치기 전 위험 조항 표시", "어떤 위험인지까지 맞음", "24개 개념 밖의 조항 표시", "고친 뒤 문장 오표시"],
        [
            [
                n,
                of(get(pr, k, "final"), "flagged", "risk"),
                of(get(pr, k, "final"), "right_concept", "risk"),
                of(get(pr, k, "final"), "out_flagged", "out"),
                of(get(pr, k, "final"), "fixed_flagged", "fixed"),
            ]
            for k, n in V.items()
            if k != "v1"
        ],
        2,
    )
    ms = lambda e: get(lat, "ms", e, "p50")  # noqa: E731
    add(
        "ocr",
        "줄 글자 인식",
        f"같은 가상 줄 이미지 960장(인쇄 4조건 각 240장)으로 쟀다. CER은 글자 오류율이라 낮을수록 좋다. 시간은 같은 줄 {get(lat, 'n') or 0}개를 번갈아 잰 중앙값이다. LineNet은 시험 글꼴과 문장을 보지 않았지만 학습 줄과 시험 줄을 같은 프로그램으로 그렸으므로 외부 모델보다 유리한 조건이다.",
        ["인식 모델", "전체 CER", "촬영 CER", "금액 일치", "숫자 일치", "줄당 시간"],
        [
            [
                n,
                pc(get(o[e], "printed", "cer")),
                pc(get(o[e], "cond", "photo", "cer")),
                pc(get(o[e], "printed", "amount_exact")),
                pc(get(o[e], "printed", "digits_exact")),
                f"{ms(e):.0f}ms" if ms(e) else "NOT_RUN",
            ]
            for e, n in OCR.items()
        ],
        3,
    )
    add(
        "ocr_hand",
        "손글씨 줄 인식",
        "공개 필기 획 자료 240줄. 모든 모델이 약하므로 서비스에서도 손글씨 값은 직접 확인하도록 안내한다.",
        ["인식 모델", "CER"],
        [[n, pc(get(o[e], "cond", "handwriting", "cer"))] for e, n in OCR.items()],
        3,
    )
    cc = read(RES / "ocr/crosscheck.json")
    cx = lambda sp, *k: get(cc, sp, *k)  # noqa: E731
    at = str(get(cc, "chosen", "ppocr_conf_below"))
    add(
        "crosscheck",
        "숫자 교차 확인",
        "PP-OCRv5가 자신 없어 한 줄을 LineNet으로 한 번 더 읽고, 숫자가 다르면 ‘숫자를 다시 확인하세요’라고 표시한다. ‘₩27,000,000’을 ‘427,000,000’으로 읽는 실수를 이렇게 잡는다. 기준은 검증 줄에서 정했다.",
        ["자료", "숫자가 있는 줄", "PP-OCRv5 숫자 오독", "알아챈 오독", "헛경고"],
        [
            [
                n,
                f"{cx(sp, 'lines'):,}",
                cx(sp, "ppocr_digit_errors"),
                cx(sp, "by_ppocr_conf_below", at, "caught"),
                f"{cx(sp, 'by_ppocr_conf_below', at, 'false_alarm')}건 ({pc(cx(sp, 'by_ppocr_conf_below', at, 'false_alarm_rate'))})",
            ]
            for sp, n in {"val": "검증 줄", "test": "시험 줄", "page_test": "시험 문서 이미지"}.items()
        ]
        if cc
        else [["NOT_RUN"] * 5],
    )
    M = [("TF-IDF + 로지스틱 회귀", "tfidf"), ("KoELECTRA 다중 과제 1차", v1), ("KoELECTRA 다중 과제 2차 (배치 증강)", v2)]
    M += [("KoELECTRA 다중 과제 3차 (보호 문장)", v3), ("KoELECTRA 다중 과제 4차 (방향 짝, 12층)", v4)]
    # 결과 파일이 없는 모델은 None → NOT_RUN. 다른 모델의 값으로 채우지 않는다
    nlp = lambda m, task, sp, k, base: get(tf[task], sp, base) if m == "tfidf" else get(m, sp, k)  # noqa: E731
    best = 4
    dt = read(RES / "doc_type.json")
    drow = lambda n, k: [
        n,
        *(pc(get(dt, *q)) for q in (("val", k, "macro_f1"), ("test", k, "macro_f1"), ("real_test", k, "acc"))),
    ]  # noqa: E731
    D = {"tfidf": "TF-IDF + 로지스틱 회귀", "koelectra": "KoELECTRA 다중 과제 4차", "mean": "두 모델 확률 평균"}
    add(
        "doc",
        "문서 유형 분류",
        f"시험은 학습에 없던 양식 계열의 가상 문서 {get(dt, 'test', 'n') or 0}건, 공식 양식은 학습에 쓰지 않은 {get(dt, 'real_test', 'n') or 0}건이다. 모델은 검증 점수로만 골랐고, 그 결과 단순한 TF-IDF를 쓴다. 공식 양식에서는 KoELECTRA가 더 잘 맞혔지만 문서가 적어 선택 근거로 삼지 않았다.",
        ["모델", "검증 F1", "시험 F1", "공식 양식 정확도"],
        [drow(n, k) for k, n in D.items()],
        list(D).index(dt["chosen_on_val"]) if dt else None,
    )
    add(
        "clause",
        "조항 분류",
        "공식 양식 178개 조항의 정답은 조항 제목으로 붙인 약한 라벨이다.",
        ["모델", "검증 F1", "시험 F1", "공식 양식 F1"],
        [
            [
                n,
                pc(nlp(m, "clause", "val", "clause_f1", "macro_f1")),
                pc(nlp(m, "clause", "test", "clause_f1", "macro_f1")),
                pc(nlp(m, "clause", "real_test", "clause_f1", "macro_f1")),
            ]
            for n, m in M
        ],
        best,
    )
    A, F = get(rt, "test", "attention") or {}, get(rt, "real_clause_flag_rate") or {}
    row = lambda n, a, k: [n, pc(get(a, "recall")), pc(get(a, "precision")), pc(get(a, "miss")), pc(F.get(k))]  # noqa: E731
    ta = tf["att"]
    add(
        "attention",
        "확인 필요 문구 찾기",
        "시험 문장은 학습에 없던 표현이다. 놓침은 어떤 표시도 하지 못한 비율, 마지막 열은 공식 표준 양식 조항에 잘못 표시한 비율이다.",
        ["방법", "재현율", "정밀도", "놓침", "공식 양식 표시율"],
        [
            row("정규식 규칙", A.get("rule"), "rule"),
            [
                "TF-IDF + 로지스틱 회귀",
                pc(get(ta, "test", "recall_attention")),
                pc(get(ta, "test", "precision_attention")),
                pc(get(ta, "test", "miss_any")),
                pc(get(ta, "real_clause_flag_rate", "tfidf")),
            ],
            row("학습 모델", A.get("model"), "model"),
            row("모델 + 규칙 (확신이 낮을 때만)", A.get("service"), "service"),
        ],
        3,
    )
    fr = lambda a, x, n: f"{a[x]}/{a[n]}" if a else "NOT_RUN"  # noqa: E731
    AM = {
        "multitask_v2": "다중 과제 2차",
        "multitask_v3": "다중 과제 3차 (보호 문장)",
        "multitask_v4": "다중 과제 4차 (방향 짝)",
        "attention_base": "확인 문구 전용 KoELECTRA-base",
        "attention_v2": "전용 모델 2차 (격식체 문구)",
        "attention_v3": "전용 모델 3차 (시정된 실제 약관)",
        "attention_mix": "2차 30% + 3차 70%",
        "attention_v4": "전용 모델 4차 (임대차·근로)",
        "attention_mix2": "2차 20% + 4차 80%",
    }
    add(
        "direction",
        "문구의 방향 구분",
        "낱말은 비슷하지만 뜻이 반대인 문장을 새로 써서 쟀다. 앞 두 열은 모델을 고르는 데 쓰지 않은 점검 문장, 뒤 두 열은 번호만 다른 같은 문장을 하나로 센 시험 자료다. 맞힘은 어떤 위험인지까지 맞은 수다.",
        ["모델", "위험 문장 맞힘", "보호 문장 잘못 표시", "시험 위험 문구 맞힘", "시험 일반 문장 잘못 표시"],
        [
            [
                n,
                fr(get(am, k, "holdout"), "hit", "risk_n"),
                fr(get(am, k, "holdout"), "false", "none_n"),
                fr(get(am, k, "test"), "hit", "risk_n"),
                fr(get(am, k, "test"), "false", "none_n"),
            ]
            for k, n in AM.items()
        ],
        len(AM) - 1,
    )
    ff = lambda n, k: [n, *(pc(get(rt, "test", k, *p)) for p in (("f1",), ("p",), ("r",), ("amount", "f1"), ("date", "f1")))]  # noqa: E731
    add(
        "fields",
        "계약 정보 추출",
        "글자가 정확할 때 정규화한 값이 정답과 같은지로 센다. 시험은 학습에 없던 양식 280건이다."
        + (
            f" 틀리게 뽑은 금액 {fg['wrong']}건 가운데 {fg['wrong_flagged']}건에는 확인 필요 표시가 붙었다. ‘중간금’처럼 학습에 없던 중도금 표현은 찾지 못한다."
            if (fg := get(rt, "test", "review_flags", "amount"))
            else ""
        ),
        ["방법", "F1", "정밀도", "재현율", "금액 F1", "날짜 F1"],
        [ff("규칙", "fields_rule"), ff("학습 모델", "fields_model"), ff("모델 + 규칙", "fields_combined")],
        2,
    )
    P = {"scan": "스캔", "photo": "촬영"}
    add(
        "page",
        "문서 이미지부터 끝까지",
        "가상 시험 문서를 이미지로 만들어 OCR부터 추출까지 모두 거친 결과다.",
        ["조건", "문서", "쪽 CER", "정보 추출 F1", "금액 F1", "확인 문구 재현율", "문서당 시간"],
        [
            [
                n,
                get(pg, c, "docs") or "NOT_RUN",
                pc(get(pg, c, "page_cer")),
                pc(get(pg, c, "fields", "f1")),
                pc(get(pg, c, "fields", "amount", "f1")),
                pc(get(pg, c, "attention_recall")),
                f"{get(pg, c, 'sec_p50')}초" if get(pg, c, "sec_p50") else "NOT_RUN",
            ]
            for c, n in P.items()
        ],
    )
    R = {
        "bm25": "BM25 (글자 2-gram)",
        "bm25_syn": "BM25 + 일상어 사전",
        "e5": "multilingual-e5-small",
        "rrf": "BM25 + e5 순위 결합",
    }
    add(
        "retrieval",
        "질문에 맞는 조문 찾기",
        "사전을 고정한 뒤 만든 새 질문 48개의 결과다. 개발용 질문에서는 일상어 사전이 크게 나아 보였지만 새 질문에서는 차이가 없었다. 그래서 검색으로 찾은 조문은 ‘관련 여부를 직접 확인’할 후보로만 표시한다.",
        ["방법", "1순위 적중", "상위 3개 적중", "개발용 상위 3개"],
        [
            [n, pc(get(rv, "holdout", k, "hit1")), pc(get(rv, "holdout", k, "hit3")), pc(get(rv, "dev", k, "hit3"))]
            for k, n in R.items()
        ],
        1,
    )
    limits = [
        "실제로 인쇄해 촬영한 계약서로는 평가하지 못했다. 촬영 조건은 합성이고, 실제 자료는 결정문에 실린 약관 조항 그림뿐이다.",
        "학습 문구와 시험 문구를 같은 과정에서 만들었다. 표현은 나눴지만 실제 계약서의 다양함을 대신하지 못한다.",
        "1차와 4차 모델의 시험 결과를 보고 학습 자료를 보강하거나 전용 모델을 따로 만들었고, 이미지 시험에서 당사자 이름이 틀린 이유를 보고 고쳤다. 시험 점수는 완전히 처음 보는 자료의 점수보다 후할 수 있다.",
        "변호사나 노무사의 검수를 받지 않았다. 확인 필요 표시는 법률 판단이 아니다.",
        "공식 양식 평가는 문서 20건, 조항 178개로 작아 몇 건만 달라져도 수치가 크게 바뀐다.",
        "처리 시간은 노트북 CPU(Ryzen 7 7735HS)에서 잰 값이고, 같은 문서도 실행할 때마다 달라진다.",
    ]
    (RES / "summary.json").write_text(
        json.dumps(
            {"measured_on": "2026-12-27, Windows 11, Ryzen 7 7735HS, RAM 13GB, GPU 없음", "sections": S, "limits": limits},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf8",
    )
    with open(RES / "summary.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        for s in S:
            w.writerow([s["title"]])
            w.writerow(s["columns"])
            w.writerows(s["rows"])
            w.writerow([])

    n = list(OCR.values())
    fig, ax = plt.subplots(1, 4, figsize=(13, 2.9))
    for i, (c, t) in enumerate(COND.items()):
        bars(
            ax[i],
            n if not i else [f"{x} " for x in n],
            [get(o[e], "cond", c, "cer") for e in OCR],
            t,
            OCR["ppocrv5"] + (" " if i else ""),
            0.3,
        )
        if i:
            ax[i].set_yticks([])
    fig.suptitle("조건별 글자 오류율(CER, 낮을수록 좋음)", x=0.01, ha="left", fontsize=13, color=INK, fontweight="bold")
    save(fig, "ocr_cer.png")
    s = {x["id"]: x for x in S}
    fl = lambda v: None if v == "NOT_RUN" else float(v[:-1]) / 100  # noqa: E731
    fig, ax = plt.subplots(1, 3, figsize=(13, 2.7))
    for a, (i, k, t) in zip(
        ax, (("doc", 2, "문서 유형 F1"), ("clause", 2, "조항 분류 F1"), ("attention", 1, "확인 문구 재현율"))
    ):
        q = s[i]["rows"]
        nm = [
            r[0].replace("KoELECTRA 다중 과제 ", "KoELECTRA ").replace(" + 로지스틱 회귀", "").replace(" (확신이 낮을 때만)", "")
            for r in q
        ]
        bars(a, nm, [fl(r[k]) for r in q], t, nm[s[i]["best"]], 1)
    fig.suptitle("학습에 없던 양식·표현의 시험 결과(높을수록 좋음)", x=0.01, ha="left", fontsize=13, color=INK, fontweight="bold")
    save(fig, "nlp_test.png")
    log = TR / "linenet/train_log.jsonl"
    if log.exists():
        L = [json.loads(x) for x in open(log, encoding="utf8")]
        x, y = [r["it"] for r in L], [r["val_cer"] * 100 for r in L]
        fig, a = plt.subplots(figsize=(7, 3))
        a.plot(x, y, color=HI, lw=2, solid_capstyle="round")
        a.scatter(x[-1:], y[-1:], s=60, color=HI, edgecolor="white", linewidth=2, zorder=3, clip_on=False)
        a.annotate(
            f"{y[-1]:.1f}%", (x[-1], y[-1]), xytext=(0, 9), textcoords="offset points", ha="center", color=INK, fontsize=10
        )
        a.set_ylim(0, None)
        a.set_xlabel("학습 횟수", color=SUB)
        a.grid(axis="y", color=GRID, lw=1)
        a.set_axisbelow(True)
        a.tick_params(length=0, colors=SUB)
        for z in a.spines.values():
            z.set_visible(False)
        a.set_title("자체 학습 LineNet의 검증 글자 오류율(%)", loc="left", color=INK, fontweight="bold", fontsize=12)
        save(fig, "linenet_curve.png")
    for x in S:
        print(x["title"])
        for r in x["rows"]:
            print("  ", *r, sep=" | ")
    print(split["check"])


if __name__ == "__main__":
    main()
