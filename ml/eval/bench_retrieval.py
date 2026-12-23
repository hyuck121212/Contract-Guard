"""법령 근거 검색 비교: BM25(문자 2-gram) / 용어 사전을 더한 BM25 / multilingual-e5-small 임베딩 / 순위 결합.

Q(dev)는 틀린 문항을 보고 용어 사전(knowledge.LEGAL)을 고친 개발용이다. 성능으로 인용할 값은
사전을 고정한 뒤 따로 만든 HOLD(holdout) 문항의 결과뿐이다. HOLD 결과를 보고 사전을 고치지 않는다.

질문과 정답 조문은 이 프로젝트에서 직접 정했고 data/eval/retrieval_{dev,holdout}.json에 있다. 법률 전문가의 검수는 받지 않았다. 답이 될 조문이 여럿이면 하나만 찾아도 맞은 것으로 센다.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from contract_guard import knowledge as K  # noqa: E402

JT, MB, LB, YK, EC, IL, SB, CR, BM, HB = (
    "주택임대차보호법",
    "민법",
    "근로기준법",
    "약관의 규제에 관한 법률",
    "전자상거래 등에서의 소비자보호에 관한 법률",
    "이자제한법",
    "하도급거래 공정화에 관한 법률",
    "저작권법",
    "방문판매 등에 관한 법률",
    "할부거래에 관한 법률",
)
Q = [
    ("lease", "전입신고를 하면 어떤 보호를 받나요", [(JT, "3")]),
    ("lease", "확정일자를 받으면 보증금을 먼저 돌려받나요", [(JT, "3의2")]),
    ("lease", "계약 기간을 1년으로 했는데 2년 살 수 있나요", [(JT, "4")]),
    ("lease", "갱신요구권은 몇 번 쓸 수 있나요", [(JT, "6의3")]),
    ("lease", "월세를 얼마나 올릴 수 있나요", [(JT, "7"), (JT + " 시행령", "8")]),
    ("lease", "보증금을 월세로 바꿀 때 비율 제한이 있나요", [(JT, "7의2"), (JT + " 시행령", "9")]),
    ("lease", "이사 간 뒤에도 보증금을 못 받으면 임차권등기를 할 수 있나요", [(JT, "3의3")]),
    ("lease", "소액임차인은 얼마까지 우선 변제받나요", [(JT, "8"), (JT + " 시행령", "10")]),
    ("lease", "집주인이 수리를 해줘야 하나요", [(MB, "623")]),
    ("lease", "제가 먼저 고친 비용을 돌려받을 수 있나요", [(MB, "626")]),
    ("lease", "월세를 두 번 밀리면 계약이 해지되나요", [(MB, "640")]),
    ("lease", "임대차 계약 신고는 며칠 안에 하나요", [("부동산 거래신고 등에 관한 법률", "6의2")]),
    ("lease", "집주인의 세금 체납을 확인할 수 있나요", [(JT, "3의7")]),
    ("lease", "묵시적 갱신이 되면 언제든 나갈 수 있나요", [(JT, "6의2")]),
    ("sale", "계약금을 포기하면 해제할 수 있나요", [(MB, "565")]),
    ("sale", "집을 산 뒤 하자를 발견하면 어떻게 하나요", [(MB, "580"), (MB, "582")]),
    ("sale", "부동산 거래 신고 기한은 언제까지인가요", [("부동산 거래신고 등에 관한 법률", "3")]),
    ("sale", "상대방이 약속을 안 지키면 해제할 수 있나요", [(MB, "544")]),
    ("labor", "근로계약서에 꼭 적어야 하는 내용은 무엇인가요", [(LB, "17")]),
    ("labor", "휴게시간은 얼마나 주어야 하나요", [(LB, "54")]),
    ("labor", "그만두면 위약금을 내라는 계약이 가능한가요", [(LB, "20")]),
    ("labor", "야간근로 수당은 얼마나 더 받나요", [(LB, "56")]),
    ("labor", "해고하려면 며칠 전에 알려야 하나요", [(LB, "26")]),
    ("labor", "월급에서 마음대로 공제해도 되나요", [(LB, "43")]),
    ("labor", "하루에 몇 시간까지 일할 수 있나요", [(LB, "50"), (LB, "53")]),
    ("labor", "주휴일은 유급인가요", [(LB, "55")]),
    ("labor", "연차휴가는 며칠인가요", [(LB, "60")]),
    ("labor", "최저임금보다 적게 주면 어떻게 되나요", [("최저임금법", "6")]),
    ("labor", "수습 기간에는 최저임금을 깎을 수 있나요", [("최저임금법", "5"), ("최저임금법 시행령", "3")]),
    ("labor", "퇴직금은 언제까지 지급해야 하나요", [("근로자퇴직급여 보장법", "9")]),
    ("labor", "해고 사유를 서면으로 받아야 하나요", [(LB, "27")]),
    ("labor", "직원이 다섯 명 미만인 가게에도 적용되나요", [(LB, "11")]),
    ("service", "저작재산권을 전부 넘기면 2차적저작물 권리도 넘어가나요", [(CR, "45")]),
    ("service", "성명표시권은 다른 사람에게 넘길 수 있나요", [(CR, "14"), (CR, "12")]),
    ("service", "하도급대금은 언제까지 줘야 하나요", [(SB, "13")]),
    ("service", "계약서를 서면으로 받아야 하나요 하도급", [(SB, "3")]),
    ("service", "일이 끝나기 전에 도급인이 해제할 수 있나요", [(MB, "673")]),
    ("service", "보수는 언제 지급하나요 도급", [(MB, "665")]),
    ("service", "저작물 이용허락은 어떻게 받나요", [(CR, "46")]),
    ("consumer", "온라인으로 산 물건은 며칠 안에 청약철회할 수 있나요", [(EC, "17")]),
    ("consumer", "환불은 며칠 안에 받나요", [(EC, "18")]),
    ("consumer", "헬스장 계약을 중간에 해지할 수 있나요 계속거래", [(BM, "31")]),
    ("consumer", "계약을 해지할 때 위약금을 과다하게 청구할 수 없나요", [(BM, "32"), (YK, "8")]),
    ("consumer", "약관을 설명하지 않으면 어떻게 되나요", [(YK, "3")]),
    ("consumer", "회사가 책임지지 않는다는 약관은 어떤가요", [(YK, "7")]),
    ("consumer", "할부로 산 물건을 철회할 수 있나요", [(HB, "8")]),
    ("consumer", "물건이 안 오면 할부금 지급을 거절할 수 있나요", [(HB, "16")]),
    ("consumer", "사업자가 일방적으로 내용을 바꾸는 조항", [(YK, "10")]),
    ("consumer", "소송을 특정 법원에만 하도록 한 약관", [(YK, "14")]),
    ("consumer", "소비자분쟁해결기준은 어디에 근거하나요", [("소비자기본법", "16")]),
    ("goods", "중고 물건에 하자가 있으면 배상받을 수 있나요", [(MB, "580"), (MB, "581")]),
    ("goods", "하자 담보 책임은 언제까지 물을 수 있나요", [(MB, "582")]),
    ("loan", "이자는 최고 얼마까지 받을 수 있나요", [(IL, "2"), ("이자제한법 제2조제1항의 최고이자율에 관한 규정", "본문")]),
    ("loan", "선이자를 떼면 원금은 어떻게 계산하나요", [(IL, "3")]),
    ("loan", "사례금이나 수수료도 이자로 보나요", [(IL, "4")]),
    ("loan", "보증 계약은 서면으로 해야 하나요", [(MB, "428의2")]),
    ("loan", "보증 최고액을 정해야 하나요", [("보증인 보호를 위한 특별법", "4"), (MB, "428의3")]),
    ("loan", "갚을 날짜를 정하지 않으면 언제 갚나요", [(MB, "603")]),
]


# 사전을 고정한 뒤 작성한 새 문항. 이 결과를 보고 검색기를 고치지 않는다
HOLD = [
    ("lease", "집이 경매로 넘어가면 제 보증금은 누구보다 먼저 받나요", [(JT, "3의2"), (JT, "8")]),
    ("lease", "주인이 바뀌면 새 주인에게 계약을 주장할 수 있나요", [(JT, "3")]),
    ("lease", "집주인이 실제로 살겠다고 하면 재계약을 거절할 수 있나요", [(JT, "6의3")]),
    ("lease", "만기 전에 아무 말이 없으면 계약이 자동으로 이어지나요", [(JT, "6")]),
    ("lease", "세입자에게 불리하게 쓴 특약은 효력이 있나요", [(JT, "10")]),
    ("lease", "허락 없이 방을 다른 사람에게 다시 세놓아도 되나요", [(MB, "629")]),
    ("lease", "나갈 때 원래 상태로 돌려놓아야 하나요", [(MB, "654"), (MB, "615")]),
    ("lease", "중개수수료는 얼마까지 내나요", [("공인중개사법", "32")]),
    ("lease", "중개사는 어떤 내용을 설명해야 하나요", [("공인중개사법", "25")]),
    ("sale", "소유권을 넘겨주는 일과 돈을 주는 일은 동시에 해야 하나요", [(MB, "568"), (MB, "536")]),
    ("sale", "잔금을 늦게 내면 이자를 물어야 하나요", [(MB, "587"), (MB, "397")]),
    ("sale", "팔린 집에 근저당이 남아 있어 소유권을 잃으면 어떻게 되나요", [(MB, "576")]),
    ("sale", "위약금을 정해 두면 손해배상액으로 보나요", [(MB, "398")]),
    ("sale", "중개대상물 확인 설명서를 꼭 받아야 하나요", [("공인중개사법", "25")]),
    ("labor", "일하다 관둔 뒤 남은 돈은 며칠 안에 받나요", [(LB, "36")]),
    ("labor", "빌린 돈을 월급에서 까는 조건으로 일해도 되나요", [(LB, "21")]),
    ("labor", "법보다 나쁜 조건으로 쓴 계약은 어떻게 되나요", [(LB, "15")]),
    ("labor", "미성년자도 직접 계약을 해야 하나요", [(LB, "67")]),
    ("labor", "정당한 이유 없이 자르면 안 되나요", [(LB, "23")]),
    ("labor", "가게가 쉬게 되면 그동안 돈을 받나요", [(LB, "46")]),
    ("labor", "임금명세서를 받을 수 있나요", [(LB, "48")]),
    ("labor", "단시간 근로자는 어떤 조건이 적용되나요", [(LB, "18")]),
    ("labor", "청소년은 하루 몇 시간 일할 수 있나요", [(LB, "69")]),
    ("labor", "퇴직금은 얼마나 쌓이나요", [("근로자퇴직급여 보장법", "8")]),
    ("service", "만든 결과물에 문제가 있으면 고쳐 달라고 할 수 있나요", [(MB, "667")]),
    ("service", "원사업자가 부당하게 대금을 깎으면 안 되나요", [(SB, "11")]),
    ("service", "정당한 이유 없이 결과물을 받지 않으면 어떻게 되나요", [(SB, "8")]),
    ("service", "회사에서 만든 저작물은 누구 것인가요", [(CR, "9")]),
    ("service", "계약과 다르게 작품 내용을 바꾸면 안 되나요", [(CR, "13")]),
    ("service", "주문한 쪽이 지시를 잘못해서 생긴 하자도 책임지나요", [(MB, "669")]),
    ("consumer", "약관에 서로 다른 해석이 가능하면 누구에게 유리하게 보나요", [(YK, "5")]),
    ("consumer", "약관과 다르게 따로 합의한 내용이 우선인가요", [(YK, "4")]),
    ("consumer", "해지할 권리를 막아 둔 약관은 괜찮나요", [(YK, "9")]),
    ("consumer", "공정하지 않은 약관은 효력이 있나요", [(YK, "6")]),
    ("consumer", "방문판매로 산 물건을 무를 수 있나요", [(BM, "8")]),
    ("consumer", "인터넷 쇼핑몰은 물건을 언제까지 보내야 하나요", [(EC, "15")]),
    ("consumer", "할부 계약서에는 무엇을 적어야 하나요", [(HB, "6")]),
    ("consumer", "할부금을 못 내면 판매자가 바로 해제할 수 있나요", [(HB, "11")]),
    ("consumer", "피해를 입으면 한국소비자원에 구제를 신청할 수 있나요", [("소비자기본법", "55")]),
    ("goods", "물건값은 언제 어디서 줘야 하나요", [(MB, "585"), (MB, "586")]),
    ("goods", "물건을 넘겨받기 전에 망가지면 누가 손해를 보나요", [(MB, "537")]),
    ("goods", "주기로 한 물건을 안 주면 손해배상을 받을 수 있나요", [(MB, "390")]),
    ("loan", "이자를 정하지 않았을 때 법정 이자는 얼마인가요", [(MB, "379")]),
    ("loan", "법보다 많이 낸 이자는 돌려받나요", [(IL, "2")]),
    ("loan", "보증인은 빌린 사람에게 먼저 받으라고 할 수 있나요", [(MB, "437")]),
    ("loan", "대신 갚은 보증인은 돈을 청구할 수 있나요", [(MB, "441")]),
    ("loan", "돈을 안 갚으면 지연 이자는 얼마로 계산하나요", [(MB, "397")]),
    ("loan", "보증 기간을 정하지 않으면 몇 년인가요", [("보증인 보호를 위한 특별법", "7")]),
]


def embed(sess, tok, xs):
    out = []
    for i in range(0, len(xs), 32):
        es = tok.encode_batch(xs[i : i + 32])
        n = min(256, max(len(e.ids) for e in es))
        ids = np.array([(e.ids + [1] * n)[:n] for e in es], np.int64)
        m = np.array([([1] * len(e.ids) + [0] * n)[:n] for e in es], np.int64)
        feed = {
            k.name: {"input_ids": ids, "attention_mask": m, "token_type_ids": np.zeros_like(ids)}[k.name]
            for k in sess.get_inputs()
        }
        h = sess.run(None, feed)[0]
        v = (h * m[..., None]).sum(1) / m.sum(1, keepdims=True)
        out.append(v / np.linalg.norm(v, axis=1, keepdims=True))
    return np.concatenate(out)


def metrics(ranks):
    r = np.array(ranks, float)
    return {
        "hit1": round(float((r <= 1).mean()), 4),
        "hit3": round(float((r <= 3).mean()), 4),
        "mrr10": round(float(np.where(r <= 10, 1 / r, 0).mean()), 4),
        "n": len(r),
    }


def run(name, qs, S, T, V):
    R, ms, bad = {k: [] for k in ("bm25", "bm25_syn", "e5", "rrf")}, {"bm25_syn": [], "e5": []}, []
    for t, q, g in qs:
        rows, ix = K._index(t)
        f = ROOT / f"data/cache/e5_{t}_{len(rows)}.npy"
        if t not in V:
            V[t] = np.load(f) if f.exists() else embed(S, T, [f"passage: {a} {ti} {x[:350]}" for a, _, ti, x in rows])
            np.save(f, V[t])
        b = [i for i, _ in ix.search(q, 60)]
        a = time.perf_counter()
        b2 = [i for i, _ in ix.search(K.expand(q), 60)]
        ms["bm25_syn"].append(time.perf_counter() - a)
        a = time.perf_counter()
        e = np.argsort(-(V[t] @ embed(S, T, ["query: " + q])[0]))[:60].tolist()
        ms["e5"].append(time.perf_counter() - a)
        s = {}
        for L in (b2, e):
            for r, i in enumerate(L):
                s[i] = s.get(i, 0) + 1 / (30 + r)
        G = {tuple(x) for x in g}
        rk = lambda L: next((r + 1 for r, i in enumerate(L) if (rows[i][0], rows[i][1]) in G), 999)
        for k, L in (("bm25", b), ("bm25_syn", b2), ("e5", e), ("rrf", sorted(s, key=s.get, reverse=True))):
            R[k].append(rk(L))
        if R["bm25_syn"][-1] > 3:
            bad.append({"question": q, "rank": {k: v[-1] for k, v in R.items()}})
    out = {k: metrics(v) for k, v in R.items()}
    for k, v in ms.items():
        out[k]["ms_p50"] = round(float(np.median(v)) * 1000, 2)
    return out | {"missed_top3": bad}


if __name__ == "__main__":
    import hashlib
    import onnxruntime as ort
    from tokenizers import Tokenizer

    for _, _, g in Q + HOLD:
        [K.article(*x) for x in g]
    for n, qs in (("retrieval_dev", Q), ("retrieval_holdout", HOLD)):
        (ROOT / f"data/eval/{n}.json").write_text(
            json.dumps([{"type": t, "question": q, "articles": g} for t, q, g in qs], ensure_ascii=False, indent=1),
            encoding="utf8",
        )
    so = ort.SessionOptions()
    so.intra_op_num_threads = 4
    d = ROOT / "models/cache/e5"
    S = ort.InferenceSession(str(d / "model_qint8_avx512_vnni.onnx"), so)
    T = Tokenizer.from_file(str(d / "tokenizer.json"))
    T.no_truncation()
    T.no_padding()
    V = {}
    out = {
        "dictionary_sha256": hashlib.sha256(repr(K.LEGAL).encode()).hexdigest(),
        "dev": run("dev", Q, S, T, V),
        "holdout": run("holdout", HOLD, S, T, V),
    }
    for n in ("dev", "holdout"):
        print(n, {k: v for k, v in out[n].items() if k != "missed_top3"})
    (ROOT / "docs/results").mkdir(exist_ok=True, parents=True)
    (ROOT / "docs/results/retrieval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf8")
