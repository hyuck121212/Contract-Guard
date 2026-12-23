"""직접 설계한 경량 한국어 인식기: depthwise-separable CNN + 1D 시간축 합성곱 + CTC (입력 높이 32px, 회색조)."""

import torch.nn as nn


class DS(nn.Module):
    def __init__(self, i, o, s=(1, 1)):
        super().__init__()
        self.f = nn.Sequential(
            nn.Conv2d(i, i, 3, s, 1, groups=i, bias=False),
            nn.BatchNorm2d(i),
            nn.Hardswish(),
            nn.Conv2d(i, o, 1, bias=False),
            nn.BatchNorm2d(o),
        )
        self.res = i == o and s == (1, 1)

    def forward(self, x):
        y = self.f(x)
        return nn.functional.hardswish(x + y if self.res else y)


class Time(nn.Module):
    """시간축 문맥 블록: 커널 9 depthwise 1D 합성곱 + 채널 혼합(잔차). BiLSTM보다 CPU 학습이 훨씬 빠르다."""

    def __init__(self, d, k=9):
        super().__init__()
        self.f = nn.Sequential(
            nn.Conv1d(d, d, k, padding=k // 2, groups=d, bias=False),
            nn.BatchNorm1d(d),
            nn.Conv1d(d, d * 2, 1),
            nn.Hardswish(),
            nn.Dropout(0.05),
            nn.Conv1d(d * 2, d, 1),
        )

    def forward(self, x):
        return x + self.f(x)


class LineNet(nn.Module):
    def __init__(self, n_class, d=256):
        super().__init__()
        self.cnn = nn.Sequential(
            nn.Conv2d(1, 32, 3, (2, 2), 1, bias=False),
            nn.BatchNorm2d(32),
            nn.Hardswish(),  # 16, W/2
            DS(32, 64, (2, 2)),
            DS(64, 64),
            DS(64, 128, (2, 1)),
            DS(128, 128),
            DS(128, 128),  # 4, W/4
            DS(128, 256, (2, 1)),
            DS(256, 256),
        )  # 2
        self.proj = nn.Sequential(nn.Conv1d(512, d, 1, bias=False), nn.BatchNorm1d(d), nn.Hardswish(), nn.Dropout(0.1))
        self.time = nn.Sequential(*[Time(d) for _ in range(5)])
        self.norm = nn.BatchNorm1d(d)
        self.fc = nn.Linear(d, n_class + 1)  # 0 = blank

    def forward(self, x):
        y = self.cnn(x)  # B,C,2,T
        b, c, h, t = y.shape
        y = self.norm(self.time(self.proj(y.reshape(b, c * h, t))))
        return self.fc(y.transpose(1, 2))


def decode(logits, charset, widths=None):
    p, k = logits.softmax(-1).max(-1)
    out = []
    for i in range(k.shape[0]):
        n = k.shape[1] if widths is None else min(k.shape[1], (widths[i] + 3) // 4)
        s, cf, prev = [], [], 0
        for t in range(n):
            c = int(k[i, t])
            if c and c != prev:
                s.append(charset[c - 1])
                cf.append(float(p[i, t]))
            prev = c
        out.append(("".join(s), cf))
    return out
