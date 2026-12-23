"""학습한 다중 과제 모델 → ONNX(fp32, int8은 비교용) + 라벨·어휘. 원본과 같은 답을 내는지 검증 자료로 확인한다."""

import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import torch
from transformers import ElectraConfig

sys.path.insert(0, str(Path(__file__).parent))
from train_multi import PRE, Multi, encode  # noqa: E402
from data import ROOT, line_sets  # noqa: E402

RUN = ROOT / "models/runtime"


class Wrap(torch.nn.Module):
    def __init__(s, m):
        super().__init__()
        s.m = m

    def forward(s, ids, mask):
        return s.m(ids, mask)


if __name__ == "__main__":
    import onnxruntime as ort
    from onnxruntime.quantization import QuantType, quantize_dynamic

    d = ROOT / "models/trained" / (sys.argv[1] if len(sys.argv) > 1 else "multitask")
    c = torch.load(d / "best.pt", weights_only=True)
    cfg = ElectraConfig.from_pretrained(PRE, attn_implementation="eager")
    cfg.num_hidden_layers = c["layers"]
    m = Multi(cfg)
    m.load_state_dict(c["model"])
    m.eval()
    ids, mask, _ = encode(["제1조(보증금) 보증금은 1,000,000원으로 한다.", "특약사항"], 80)
    f = RUN / "multitask.onnx"
    g = d / "multitask_int8.onnx"  # 서비스에는 원본과 답이 같은 fp32를 쓰고 int8은 비교만 한다
    torch.onnx.export(
        Wrap(m).eval(),
        (ids, mask),
        str(f),
        input_names=["ids", "mask"],
        output_names=["doc", "clause", "att", "bio"],
        dynamic_axes={
            "ids": {0: "b", 1: "t"},
            "mask": {0: "b", 1: "t"},
            "bio": {0: "b", 1: "t"},
            "doc": {0: "b"},
            "clause": {0: "b"},
            "att": {0: "b"},
        },
        opset_version=17,
        dynamo=False,
    )
    quantize_dynamic(
        str(f),
        str(g),
        weight_type=QuantType.QInt8,
        per_channel=True,
        reduce_range=True,
        op_types_to_quantize=["MatMul", "Gather"],
    )
    shutil.copy(PRE / "vocab.txt", RUN / "vocab.txt")
    (RUN / "labels.json").write_text(
        json.dumps({k: c[k] for k in ("doc", "clause", "att", "bio")}, ensure_ascii=False), encoding="utf8"
    )
    T = [x[0] for x in line_sets()["val"]][:400]
    P = {"fp32": f, "int8": g}
    S = {n: ort.InferenceSession(str(x), providers=["CPUExecutionProvider"]) for n, x in P.items()}
    ms = {n: [] for n in S}
    same = {n: [0] * 4 for n in S}
    tot = [0] * 4
    for i in range(0, len(T), 32):
        ids, mask, _ = encode(T[i : i + 32], 80)
        with torch.no_grad():
            p = [o.numpy() for o in m(ids, mask)]
        mk = mask.numpy() > 0
        for k in range(4):
            tot[k] += mk.sum() if k == 3 else len(p[k])
        for n, s in S.items():
            t0 = time.perf_counter()
            q = s.run(None, {"ids": ids.numpy(), "mask": mask.numpy()})
            ms[n].append((time.perf_counter() - t0) * 1000)
            for k in range(4):
                e = p[k].argmax(-1) == q[k].argmax(-1)
                same[n][k] += (e & mk).sum() if k == 3 else e.sum()
    r = {
        n: {k: round(float(a / b), 4) for k, a, b in zip(("doc", "clause", "att", "bio"), v, tot)}
        | {"mb": round(P[n].stat().st_size / 2**20, 1), "ms_per_32_lines": round(float(np.median(ms[n])), 1)}
        for n, v in same.items()
    }
    print(json.dumps(r))
    (d / "export.json").write_text(json.dumps(r, indent=1), encoding="utf8")
    del S
    g.unlink()
