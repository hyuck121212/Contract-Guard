"""확인 문구 전용 모델 → models/runtime/attention.onnx(가중치 4비트) + attention_vocab.txt.

계약서에 나오지 않는 외국 문자 토큰을 빼서 임베딩을 줄인다. 한글·숫자·영문·기호와 계약서에 쓰는 한자는 남긴다.
원본(fp32)과 답이 같은지 검증·시험·방향 점검 문장으로 확인하고 models/trained/<이름>/export.json에 적는다.
"""

import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).parent))
from data import ATT, ROOT, line_sets  # noqa: E402
from train_att import LM, Att, direction_rows, unique  # noqa: E402

RUN = ROOT / "models/runtime"
HANJA = "甲乙丙丁金壹貳參拾百千萬億圓整印年月日時分前後新舊住所氏名姓男女大中小上下本人"
SPECIAL = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"]


def keep(t):
    if t in SPECIAL:
        return True
    if t.startswith("[unused"):
        return False
    s = t.removeprefix("##")
    return all(
        re.match(r"[가-힣ㄱ-ㅣ\u0020-\u007e\u00a0-\u00ff\u2000-\u22ff\u2460-\u25ff\u3000-\u303f\uff00-\uffef]", c) or c in HANJA
        for c in s
    )


def quantize(src, dst, bits):
    """가중치만 줄이고 계산은 실수로 한다. 활성값까지 int8로 바꾸면 방향 점검(dev) 정답이 93개에서 74개로 떨어졌다."""
    import logging

    import onnx
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from onnxruntime.quantization.matmul_nbits_quantizer import DefaultWeightOnlyQuantConfig, MatMulNBitsQuantizer

    logging.getLogger("onnxruntime.quantization.matmul_nbits_quantizer").setLevel(logging.WARNING)
    t = src.with_name("attention_gather.onnx")
    quantize_dynamic(str(src), str(t), weight_type=QuantType.QInt8, op_types_to_quantize=["Gather"])
    c = DefaultWeightOnlyQuantConfig(block_size=32, is_symmetric=False, accuracy_level=1, bits=bits)  # 1 = 실수 계산
    q = MatMulNBitsQuantizer(onnx.load(str(t)), algo_config=c)
    q.process()
    onnx.save(q.model.model, str(dst))
    t.unlink()


if __name__ == "__main__":
    import onnxruntime as ort
    from tokenizers import BertWordPieceTokenizer

    name, bits = next((x for x in sys.argv[1:] if x[0] != "-"), "attention_v2"), 4
    torch.set_num_threads(4)
    d = ROOT / "models/trained" / name
    c = torch.load(d / "best.pt", weights_only=True)
    m = Att(c["layers"])
    m.enc.config._attn_implementation = "eager"
    m.load_state_dict({k: v.float() if v.is_floating_point() else v for k, v in c["model"].items()})
    m.eval()
    V = (ROOT / "models/cache/koelectra/vocab.txt").read_text(encoding="utf8").rstrip("\n").split("\n")
    ix = [i for i, t in enumerate(V) if keep(t)]
    new = [V[i] for i in ix]
    assert [new.index(t) for t in SPECIAL] == [V.index(t) for t in SPECIAL] == [0, 1, 2, 3, 4]
    emb = m.enc.embeddings.word_embeddings
    m.enc.embeddings.word_embeddings = torch.nn.Embedding.from_pretrained(emb.weight[ix].clone(), padding_idx=0)
    (RUN / "attention_vocab.txt").write_text("\n".join(new) + "\n", encoding="utf8", newline="\n")
    tok = BertWordPieceTokenizer(str(RUN / "attention_vocab.txt"), lowercase=False)
    old = BertWordPieceTokenizer(str(ROOT / "models/cache/koelectra/vocab.txt"), lowercase=False)

    def enc(t):
        es = [tok.encode(x).ids for x in t]
        n = min(LM, max(map(len, es)))
        ids, mask = np.zeros((len(es), n), np.int64), np.zeros((len(es), n), np.int64)
        for i, e in enumerate(es):
            k = e[:n]
            ids[i, : len(k)], mask[i, : len(k)] = k, 1
            ids[i, len(k) - 1] = 3
        return ids, mask

    x = [torch.from_numpy(a) for a in enc(["제1조(보증금) 보증금은 1,000,000원으로 한다.", "특약사항"])]
    fp, q8 = ROOT / "data/cache/attention_fp32.onnx", RUN / "attention.onnx"
    torch.onnx.export(
        m,
        tuple(x),
        str(fp),
        input_names=["ids", "mask"],
        output_names=["att"],
        dynamic_axes={"ids": {0: "b", 1: "t"}, "mask": {0: "b", 1: "t"}, "att": {0: "b"}},
        opset_version=17,
        dynamo=False,
    )
    del m
    quantize(fp, q8, bits)
    if "--keep" not in sys.argv:
        fp.unlink()
    L = line_sets(mirror=False)
    S = {"val": unique(L["val"]), "test": unique(L["test"]), "dev": direction_rows("dev"), "holdout": direction_rows("holdout")}
    Z = np.load(ROOT / f"data/cache/att_{name}.npz")
    o = ort.SessionOptions()
    o.intra_op_num_threads = 4
    s = ort.InferenceSession(str(q8), o, providers=["CPUExecutionProvider"])
    rep = {"tokens": len(new), "mb": round(q8.stat().st_size / 2**20, 1)}
    ms = []
    for k, X in S.items():
        T = [t for t, _ in X]
        out = np.zeros((len(T), len(ATT)), np.float32)
        od = sorted(range(len(T)), key=lambda i: len(T[i]))
        for i in range(0, len(od), 16):
            j = od[i : i + 16]
            a, b = enc([T[z] for z in j])
            t0 = time.perf_counter()
            out[j] = s.run(None, {"ids": a, "mask": b})[0]
            ms.append((time.perf_counter() - t0) * 1000)
        out = np.exp(out - out.max(1, keepdims=True))
        out /= out.sum(1, keepdims=True)
        y = [ATT.index(b) for _, b in X]
        p, q = Z[k].argmax(1), out.argmax(1)
        rep[k] = {
            "n": len(T),
            "same_tokens": round(float(np.mean([tok.encode(t).tokens == old.encode(t).tokens for t in T])), 4),
            "same_answer": round(float((p == q).mean()), 4),
            "correct_fp32": int((p == y).sum()),
            "correct_runtime": int((q == y).sum()),
            "max_prob_diff": round(float(abs(out - Z[k]).max()), 3),
        }
        np.save(ROOT / f"data/cache/attq_{k}.npy", out)
    rep["ms_per_16_lines"] = round(float(np.median(ms)), 1)
    print(json.dumps(rep, indent=1))
    (d / "export.json").write_text(json.dumps(rep, indent=1), encoding="utf8")
