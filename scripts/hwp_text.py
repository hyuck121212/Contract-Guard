"""HWP 5.x / HWPX 본문 텍스트 추출 (공개된 HWP 5.0 파일 형식 문서 기준, olefile만 사용)."""

import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

import olefile

PARA_TEXT = 67
INLINE = {4, 5, 6, 7, 8, 9, 19, 20}
EXTENDED = {1, 2, 3, 11, 12, 14, 15, 16, 17, 18, 21, 22, 23}


def _para(buf):
    out, i = [], 0
    while i + 1 < len(buf):
        c = struct.unpack_from("<H", buf, i)[0]
        if c in INLINE or c in EXTENDED:
            out.append("\t" if c == 9 else "")
            i += 16
            continue
        i += 2
        if c >= 32:
            out.append(chr(c))
        elif c in (10, 13):
            out.append("\n")
        elif c in (30, 31):
            out.append(" ")
    s = "".join(out).encode("utf-16", "surrogatepass").decode("utf-16", "ignore")
    return s.rstrip("\n")


def hwp5(path):
    ole = olefile.OleFileIO(str(path))
    try:
        flags = struct.unpack_from("<I", ole.openstream("FileHeader").read(), 36)[0]
        if flags & 2:
            raise ValueError("암호가 설정된 HWP")
        secs = sorted((e for e in ole.listdir() if e[0] == "BodyText"), key=lambda e: int(re.sub(r"\D", "", e[1])))
        lines = []
        for s in secs:
            d = ole.openstream(s).read()
            if flags & 1:
                d = zlib.decompress(d, -15)
            i = 0
            while i + 4 <= len(d):
                h = struct.unpack_from("<I", d, i)[0]
                tag, size = h & 0x3FF, h >> 20
                i += 4
                if size == 0xFFF:
                    size = struct.unpack_from("<I", d, i)[0]
                    i += 4
                if tag == PARA_TEXT:
                    lines.append(_para(d[i : i + size]))
                i += size
        return "\n".join(lines)
    finally:
        ole.close()


def hwpx(path):
    out = []
    with zipfile.ZipFile(path) as z:
        for n in sorted(x for x in z.namelist() if re.search(r"section\d+\.xml$", x)):
            if z.getinfo(n).file_size > 50_000_000:
                raise ValueError("비정상적으로 큰 섹션")
            for p in ET.fromstring(z.read(n)).iter():
                if p.tag.endswith("}p"):
                    s = "".join(t.text or "" for r in p if r.tag.endswith("}run") for t in r if t.tag.endswith("}t"))
                    if s.strip():
                        out.append(s)
    return "\n".join(out)


def tables5(path):
    """HWP 5.x 표. 표마다 {(행, 열): 글}. 표 안의 표는 따로 하나로 센다."""
    ole = olefile.OleFileIO(str(path))
    out = []
    try:
        flags = struct.unpack_from("<I", ole.openstream("FileHeader").read(), 36)[0]
        if flags & 2:
            raise ValueError("암호가 설정된 HWP")
        for e in sorted((e for e in ole.listdir() if e[0] == "BodyText"), key=lambda e: int(re.sub(r"\D", "", e[1]))):
            d = ole.openstream(e).read()
            if flags & 1:
                d = zlib.decompress(d, -15)
            i, stack = 0, []  # (표 레코드의 깊이, 표, 지금 칸)
            while i + 4 <= len(d):
                h = struct.unpack_from("<I", d, i)[0]
                tag, lv, size = h & 0x3FF, h >> 10 & 0x3FF, h >> 20
                i += 4
                if size == 0xFFF:
                    size = struct.unpack_from("<I", d, i)[0]
                    i += 4
                while stack and lv < stack[-1][0]:
                    stack.pop()
                if tag == 77:  # 표
                    out.append({})
                    stack.append([lv, out[-1], None])
                elif tag == 72 and stack and lv == stack[-1][0] and size >= 16:  # 칸
                    c, r = struct.unpack_from("<HH", d, i + 8)
                    stack[-1][2] = (r, c)
                    stack[-1][1].setdefault((r, c), [])
                elif tag == PARA_TEXT and stack and stack[-1][2]:
                    stack[-1][1][stack[-1][2]].append(_para(d[i : i + size]))
                i += size
    finally:
        ole.close()
    return [{k: "\n".join(v).strip() for k, v in t.items()} for t in out]


def tablesx(path):
    """HWPX 표. 칸 글에서 안쪽 표의 글은 뺀다."""
    out = []

    def words(e):
        w = ""
        for x in e:
            n = x.tag.rsplit("}", 1)[-1]
            if n == "tbl":
                continue
            w += (x.text or "") + "".join((y.text or "") + (y.tail or "") for y in x) if n == "t" else words(x)
            w += "\n" if n == "p" else ""
        return w

    with zipfile.ZipFile(path) as z:
        for n in sorted(x for x in z.namelist() if re.search(r"section\d+\.xml$", x)):
            if z.getinfo(n).file_size > 50_000_000:
                raise ValueError("비정상적으로 큰 섹션")
            for t in ET.fromstring(z.read(n)).iter():
                if t.tag.endswith("}tbl"):
                    g = {}
                    for r in t:
                        for c in r if r.tag.endswith("}tr") else ():
                            a = next((x for x in c if x.tag.endswith("}cellAddr")), None)
                            if a is not None:
                                g[int(a.get("rowAddr")), int(a.get("colAddr"))] = words(c).strip()
                    out.append(g)
    return out


def tables(path):
    head = Path(path).read_bytes()[:4]
    return tablesx(path) if head[:2] == b"PK" else tables5(path)


def extract(path):
    head = Path(path).read_bytes()[:4]
    return hwpx(path) if head[:2] == b"PK" else hwp5(path)


if __name__ == "__main__":
    print(extract(sys.argv[1]))
