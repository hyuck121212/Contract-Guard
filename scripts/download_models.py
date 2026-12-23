"""학습과 비교 실험에 쓰는 공개 모델·자료를 받는다. 서비스 실행에는 필요 없다. 해시가 다르면 저장하지 않는다.

python scripts/download_models.py koelectra koelectra-base   # 다시 학습할 때
python scripts/download_models.py tesseract e5 handwriting   # 비교 실험을 다시 할 때
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HF = "https://huggingface.co"
KO = f"{HF}/monologg/koelectra-small-v3-discriminator/resolve/main"
KB = f"{HF}/monologg/koelectra-base-v3-discriminator/resolve/68b30cd259f34a4b5aa8786392612ba2a2617fcc"
E5 = f"{HF}/intfloat/multilingual-e5-small/resolve/main"
TS = "https://github.com/tesseract-ocr"
FILES = {
    "koelectra": [
        (
            f"{KO}/config.json",
            "models/cache/koelectra/config.json",
            "f243c4994815a04b20a084cd2ec24cc78326842d56a4923a8c6751ca0ea40c25",
        ),
        (
            f"{KO}/vocab.txt",
            "models/cache/koelectra/vocab.txt",
            "9f50b0a44b0272dcf78bfd7a52a0815588f69918bb87ec60b21ca235c5aa0eb4",
        ),
        (
            f"{KO}/tokenizer_config.json",
            "models/cache/koelectra/tokenizer_config.json",
            "cd074f01387ed507bc657bebc91c9653874194ba612ceecffe72e6d5c631988c",
        ),
        (
            f"{KO}/pytorch_model.bin",
            "models/cache/koelectra/pytorch_model.bin",
            "cb3a73908dd25ea9f5ccac1aafc164b941339f11f3499ea6f1a08a8435bb7522",
        ),
    ],
    "koelectra-base": [
        (
            f"{KB}/pytorch_model.bin",
            "models/cache/koelectra-base/pytorch_model.bin",
            "f3f249cc07826bc2964a2c0dbbd0d239df4fe55efc03ba33e1bd1584cf56c566",
        ),
    ],
    "tesseract": [
        (
            f"{TS}/tessdata_fast/raw/main/kor.traineddata",
            "models/cache/tessdata/kor.traineddata",
            "6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2",
        ),
        (
            f"{TS}/tessdata_best/raw/main/kor.traineddata",
            "models/cache/tessdata/kor_best.traineddata",
            "f888d4038348a0c3d25151e7f452bda0d74ca275b18cab146798bcbb94084fff",
        ),
        (
            f"{TS}/tessdata_fast/raw/main/osd.traineddata",
            "models/cache/tessdata/osd.traineddata",
            "9cf5d576fcc47564f11265841e5ca839001e7e6f38ff7f7aacf46d15a96b00ff",
        ),
    ],
    "e5": [
        (
            f"{E5}/onnx/model_qint8_avx512_vnni.onnx",
            "models/cache/e5/model_qint8_avx512_vnni.onnx",
            "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
        ),
        (
            f"{E5}/tokenizer.json",
            "models/cache/e5/tokenizer.json",
            "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
        ),
    ],
    "handwriting": [
        (
            f"{HF}/datasets/jbaudanza/korean-handwriting-strokes/resolve/main/data/recordings.parquet",
            "data/raw/handwriting.parquet",
            "922f77a70c993435f1e9a686fb29db6bfaeb09f5860f51aeecf1053366fb8a25",
        ),
    ],
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def fetch(url, to, want, root=ROOT):
    p = root / to
    if p.exists() and sha(p) == want:
        return "이미 있음"
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(p.name + ".part")
    with (
        urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r,
        open(t, "wb") as f,
    ):
        while b := r.read(1 << 20):
            f.write(b)
    if (got := sha(t)) != want:
        t.unlink()
        raise SystemExit(f"{to}: 해시가 다릅니다. 원본이 바뀌었을 수 있습니다. ({got})")
    t.replace(p)
    return "받음"


if __name__ == "__main__":
    pick = sys.argv[1:] or list(FILES)
    if bad := [n for n in pick if n not in FILES]:
        raise SystemExit(f"없는 이름: {bad}. 고를 수 있는 이름: {list(FILES)}")
    for n in pick:
        for u, to, h in FILES[n]:
            print(to, fetch(u, to, h), flush=True)
