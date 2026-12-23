"""PyTorch 1.6 이전 형식의 가중치를 코드 실행 없이 읽는다.

torch.load(weights_only=False)는 파일에 든 임의 코드를 실행할 수 있다. 여기서는 텐서를 만드는 데 필요한 이름만 허용한다.
"""

import pickle
import struct
from collections import OrderedDict

import numpy as np
import torch

MAGIC = 0x1950A86A20F9469CFC6C
TYPE = {"FloatStorage": np.float32, "LongStorage": np.int64}


class Reader(pickle.Unpickler):
    def __init__(self, f):
        super().__init__(f)
        self.store = {}

    def find_class(self, module, name):
        if (module, name) == ("collections", "OrderedDict"):
            return OrderedDict
        if (module, name) == ("torch._utils", "_rebuild_tensor_v2"):
            return lambda key, off, size, stride, *_: (key, off, tuple(size), tuple(stride))
        if module == "torch" and name in TYPE:
            return name
        raise pickle.UnpicklingError(f"허용하지 않는 항목: {module}.{name}")

    def persistent_load(self, pid):
        kind, typ, key, _, n, view = pid
        if kind != "storage" or view is not None:
            raise pickle.UnpicklingError("지원하지 않는 저장 형식")
        self.store[key] = (typ, n)
        return key


def load(path):
    with open(path, "rb") as f:
        if Reader(f).load() != MAGIC or Reader(f).load() != 1001 or not Reader(f).load()["little_endian"]:
            raise ValueError("구형 PyTorch 가중치 파일이 아닙니다")
        u = Reader(f)
        sd = u.load()
        data = {}
        for k in Reader(f).load():
            typ, n = u.store[k]
            if struct.unpack("<q", f.read(8))[0] != n:
                raise ValueError("가중치 크기가 맞지 않습니다")
            data[k] = np.fromfile(f, TYPE[typ], n)
    out = {}
    for name, (k, off, size, stride) in sd.items():
        a = data[k][off:]
        st = [s * a.itemsize for s in stride]
        out[name] = torch.from_numpy(np.lib.stride_tricks.as_strided(a, size, st).copy())
    return out
