"""계약서와 보조 서류(등기사항증명서 등) 대조.

두 문서에 적힌 글자가 서로 나타나는지만 확인한다. 서류의 진위, 현재 권리관계, 소유 여부는 판정하지 않는다.
"""

import re

from rapidfuzz.fuzz import partial_ratio

RIGHTS = [
    ("근저당권설정", "근저당권"),
    ("가압류", "가압류"),
    ("(?<!가)압류", "압류"),
    ("가처분", "가처분"),
    ("가등기", "가등기"),
    ("경매개시결정", "경매개시결정"),
    ("임차권등기|주택임차권", "임차권등기"),
    ("신탁", "신탁"),
]


def flat(s):
    return re.sub(r"[\s.,·:()\[\]\-]", "", s)


def crosscheck(contract, aux):
    fields = {f["key"]: f for f in contract["fields"]}
    segs = [s for s in aux["segments"] if s["text"].strip()]
    whole = flat("".join(s["text"] for s in segs))
    out, warn = [], []

    def ev(f):
        return {"page": f["page"], "quote": f["raw"], "boxes": f["boxes"], "label": "계약서 " + f["label"]}

    def quote(s):
        return {"page": s["page"], "quote": s["text"][:200], "boxes": s["boxes"], "label": "보조 서류"}

    def add(i, status, title, why, step, evidence):
        out.append({"id": i, "status": status, "title": title, "explanation": why, "next_step": step, "evidence": evidence})

    if not re.search(r"등기사항|등기부|갑구|을구|소유권|표제부", whole):
        warn.append("보조 서류에서 등기사항증명서의 표제를 찾지 못했습니다. 올린 파일을 확인하세요.")
    owner = fields.get("PARTY_A")
    if owner:
        name = flat(owner["raw"])
        hit = [s for s in segs if name in flat(s["text"])]
        if hit:
            add(
                "owner",
                "consistent",
                "계약서의 임대인·매도인 이름이 보조 서류에도 있습니다",
                f"‘{owner['raw']}’을(를) 찾았습니다. 현재 소유자인지는 이름이 적힌 위치와 말소 여부를 함께 봐야 합니다.",
                "소유자란의 마지막 순위 이름과 신분증을 확인하세요.",
                [ev(owner), quote(hit[0])],
            )
        else:
            add(
                "owner",
                "needs_confirmation",
                "계약서의 임대인·매도인 이름을 보조 서류에서 찾지 못했습니다",
                "대리 계약, 공동 소유, 판독 오류, 다른 서류일 수 있습니다.",
                "소유자 이름을 직접 비교하고, 대리인이면 위임장을 확인하세요.",
                [ev(owner)],
            )
    else:
        add(
            "owner",
            "missing",
            "계약서에서 임대인·매도인 이름을 읽지 못했습니다",
            "비교할 이름이 없습니다.",
            "추출값에서 이름을 입력한 뒤 다시 비교하세요.",
            [],
        )
    place = fields.get("OBJECT")
    if place:
        score = partial_ratio(flat(place["raw"]), whole) if whole else 0
        nums = re.findall(r"\d+", place["raw"])
        same = all(n in re.findall(r"\d+", " ".join(s["text"] for s in segs)) for n in nums)
        if score >= 85 and same:
            best = max(segs, key=lambda s: partial_ratio(flat(place["raw"]), flat(s["text"])))
            add(
                "address",
                "consistent",
                "계약서의 주소가 보조 서류에도 있습니다",
                "주소의 글자와 숫자가 보조 서류의 내용과 맞습니다.",
                "동·호수까지 눈으로 한 번 더 확인하세요.",
                [ev(place), quote(best)],
            )
        else:
            add(
                "address",
                "needs_confirmation",
                "계약서의 주소와 보조 서류의 주소가 같은지 확인하세요",
                "일부 글자나 숫자를 보조 서류에서 찾지 못했습니다. 지번 주소와 도로명 주소의 차이일 수도 있습니다.",
                "지번·도로명·동·호수를 나란히 비교하세요.",
                [ev(place)],
            )
    else:
        add(
            "address",
            "missing",
            "계약서에서 주소를 읽지 못했습니다",
            "비교할 주소가 없습니다.",
            "추출값에서 주소를 입력한 뒤 다시 비교하세요.",
            [],
        )
    for rx, name in RIGHTS:
        hit = [s for s in segs if re.search(rx, flat(s["text"]))]
        if hit:
            add(
                "right-" + name,
                "needs_confirmation",
                f"보조 서류에 ‘{name}’ 표시가 있습니다",
                "이미 말소된 기록일 수도 있습니다. 말소 여부와 금액은 이 비교로 알 수 없습니다.",
                "말소 표시(빨간 줄)와 채권최고액을 확인하고 기관이나 전문가에게 문의하세요.",
                [quote(s) for s in hit[:3]],
            )
    return {"checks": out, "warnings": warn}
