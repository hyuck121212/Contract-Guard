"""LineNet best.pt → ONNX와 글자표. PyTorch와 같은 글자를 내는지 검증 줄 이미지로 확인한다.

python ml/ocr/export_linenet.py [저장 폴더]      # 기본값 models/runtime
"""

import json
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).parent))
from linenet import LineNet, decode
from train_linenet import OUT, ROOT, Shards, cer


def main(to):
    import onnxruntime as ort

    c = torch.load(OUT / "best.pt", weights_only=True)
    cs = c["charset"]
    m = LineNet(len(cs))
    m.load_state_dict(c["model"])
    m.eval()
    f = to / "linenet.onnx"
    torch.onnx.export(
        m,
        (torch.zeros(2, 1, 32, 320),),
        str(f),
        input_names=["x"],
        output_names=["y"],
        dynamic_axes={"x": {0: "b", 3: "w"}, "y": {0: "b", 1: "t"}},
        opset_version=17,
        dynamo=False,
    )
    (to / "linenet_charset.txt").write_text("".join(cs), encoding="utf8", newline="")
    s = ort.InferenceSession(str(f), providers=["CPUExecutionProvider"])
    same, gap, P = [], 0.0, []
    for x, w, _, t in Shards("val", cs).batches(24, 0):
        with torch.no_grad():
            a = m(x)
        b = torch.from_numpy(s.run(None, {"x": x.numpy()})[0])
        gap = max(gap, float((a - b).abs().max()))
        A, B = decode(a, cs, w), decode(b, cs, w)
        same += [i[0] == j[0] for i, j in zip(A, B)]
        P += [(j[0], k) for j, k in zip(B, t)]
        if len(P) >= 240:
            break
    R = {
        "it": c["it"],
        "val_cer": round(c["val_cer"], 4),
        "charset": len(cs),
        "mb": round(f.stat().st_size / 2**20, 2),
        "check_lines": len(P),
        "same_text": float(np.mean(same)),
        "max_logit_gap": gap,
        "check_cer": round(cer(P), 4),
    }
    (to / "export.json" if to != ROOT / "models/runtime" else OUT / "export.json").write_text(
        json.dumps(R, indent=1), encoding="utf8"
    )
    print(R)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "models/runtime")
