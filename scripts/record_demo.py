"""실행 중인 서버(127.0.0.1:8765)를 실제 브라우저로 조작해 화면 캡처와 시연 영상을 만든다. 가상 문서만 쓴다.

python scripts/record_demo.py shots   # docs/images/*.png
python scripts/record_demo.py video   # docs/demo.mp4
"""

import io
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8765/"
IMG = ROOT / "docs/images"
FONT = str(ROOT / "assets/fonts/NanumGothic-Bold.ttf")
CURSOR = """(() => { const a = document.createElement('div'); a.id = '__cur'; a.style.cssText = 'position:fixed;left:0;top:0;width:22px;height:22px;border-radius:50%;background:rgba(15,118,110,.35);border:2px solid #0f766e;z-index:99999;pointer-events:none;transform:translate(-50%,-50%)';
const add = () => { const d = [...document.querySelectorAll('dialog[open]')].pop() || document.documentElement; if (a.parentNode !== d) d.appendChild(a); }; setInterval(add, 60); addEventListener('mousemove', (e) => { a.style.left = e.clientX + 'px'; a.style.top = e.clientY + 'px'; }, true); })()"""


def browser(p):
    return p.chromium.launch(channel="chrome")


def shots():
    IMG.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = browser(p)
        c = b.new_context(viewport={"width": 1280, "height": 860}, locale="ko-KR")
        g = c.new_page()
        g.goto(BASE)
        g.wait_for_selector(".samples button")
        g.screenshot(path=IMG / "home.png")
        g.click("text=전세·월세 계약서")
        g.wait_for_selector(".split", timeout=90000)
        url = g.url
        g.click(".mark >> nth=1")
        g.wait_for_timeout(700)
        g.screenshot(path=IMG / "review.png")
        g.click("role=tab[name='추출값']")
        g.click("button[aria-pressed]:has-text('개인정보')")
        g.wait_for_timeout(300)
        g.screenshot(path=IMG / "fields.png")
        g.click("role=tab[name='질문']")
        g.fill("input[aria-label='질문']", "보증금은 언제 돌려받나요?")
        g.keyboard.press("Enter")
        g.wait_for_selector(".turn .a")
        g.wait_for_timeout(500)
        g.screenshot(path=IMG / "ask.png")
        g.goto(BASE + "#/compare")
        g.click("text=가상 문서로 비교해 보기")
        g.wait_for_selector(".changes", timeout=90000)
        g.wait_for_timeout(300)
        g.screenshot(path=IMG / "compare.png")
        m = c.new_page()
        m.set_viewport_size({"width": 390, "height": 844})
        fr = []
        for go in (
            lambda: (m.goto(BASE), m.wait_for_selector(".samples button")),
            lambda: (m.goto(url), m.wait_for_selector(".split"), m.click(".card-head >> nth=0")),
            lambda: m.click("text=쪽에서 보기 >> nth=0"),
            lambda: (m.click("text=검토 내용"), m.click("role=tab[name='직접 확인']"), m.evaluate("scrollTo(0, 330)")),
        ):
            go()
            m.wait_for_timeout(900)
            fr.append(Image.open(io.BytesIO(m.screenshot())))
        w = Image.new("RGB", (sum(f.width for f in fr) + 24 * 5, fr[0].height + 48), "#dfe6ec")
        x = 24
        for f in fr:
            w.paste(f, (x, 24))
            x += f.width + 24
        w.save(IMG / "mobile.png")
        b.close()


class Rec:
    """자막을 얹은 화면을 일정한 간격으로 저장해 mp4로 묶는다."""

    def __init__(self, page, out, fps=10):
        import imageio_ffmpeg

        self.g, self.fps, self.cap, self.n = page, fps, "", 0
        self.f = ImageFont.truetype(FONT, 25)
        self.p = subprocess.Popen(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-y",
                "-loglevel",
                "error",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "-r",
                str(fps),
                "-i",
                "-",
                "-vf",
                "format=yuv420p",
                "-c:v",
                "libx264",
                "-crf",
                "23",
                "-preset",
                "medium",
                "-movflags",
                "+faststart",
                str(out),
            ],
            stdin=subprocess.PIPE,
        )

    def frame(self, k=1):
        im = Image.open(io.BytesIO(self.g.screenshot(type="jpeg", quality=92))).convert("RGB")
        w = Image.new("RGB", (im.width, im.height + 60), "#14304a")
        w.paste(im, (0, 0))
        d = ImageDraw.Draw(w)
        d.text(((im.width - d.textlength(self.cap, font=self.f)) / 2, im.height + 14), self.cap, font=self.f, fill="white")
        b = io.BytesIO()
        w.save(b, "JPEG", quality=92)
        for _ in range(k):
            self.p.stdin.write(b.getvalue())
            self.n += 1

    def hold(self, s):
        """움직임이 끝날 때까지 몇 장 찍고 나머지는 같은 장면을 유지한다."""
        k = round(s * self.fps)
        for _ in range(min(6, k)):
            self.frame()
            self.g.wait_for_timeout(90)
        if k > 6:
            self.frame(k - 6)

    def move(self, sel):
        q = self.g.locator(sel).first
        q.scroll_into_view_if_needed()
        b = q.bounding_box()
        self.to(b["x"] + min(b["width"] / 2, 140), b["y"] + b["height"] / 2)

    pos = (640, 420)

    def to(self, x, y):
        a = self.pos
        for i in range(1, 8):
            t = i / 7
            t = t * t * (3 - 2 * t)
            self.g.mouse.move(a[0] + (x - a[0]) * t, a[1] + (y - a[1]) * t)
            self.frame()
        self.pos = (x, y)

    def click(self, sel, after=1.0):
        self.move(sel)
        self.g.mouse.down()
        self.g.mouse.up()
        self.hold(after)


def video():
    out = ROOT / "docs/demo.mp4"
    with sync_playwright() as p:
        b = browser(p)
        g = b.new_context(viewport={"width": 1280, "height": 720}, locale="ko-KR", accept_downloads=True).new_page()
        g.add_init_script(CURSOR)
        g.goto(BASE)
        g.wait_for_selector(".samples button")
        r = Rec(g, out)
        r.cap = "Contract Guard: 내 컴퓨터에서 읽는 계약서 검토 도구"
        r.hold(3)
        r.cap = "계약 유형을 고르고 사진이나 PDF를 올립니다 (화면의 문서는 모두 가상입니다)"
        r.click(".types a", 1)
        g.set_input_files("input[type=file] >> nth=0", str(ROOT / "data/samples/lease_1.jpg"))
        r.hold(1.5)
        r.click(".btn.big", 0.4)
        r.cap = "OCR과 직접 학습한 모델이 문서를 밖으로 보내지 않고 읽습니다"
        t = time.time()
        while not g.locator(".split").count() and time.time() - t < 120:
            r.frame()
            g.wait_for_timeout(300)
        r.hold(2)
        r.cap = "확인이 필요한 문구를 원문 위치에 표시합니다"
        r.click(".card-head >> nth=1", 2.5)
        r.cap = "왜 확인하는지, 무엇을 물어볼지, 어떤 조문과 관련되는지 보여 줍니다"
        r.click(".card.open .sources summary", 3)
        r.cap = "추출한 값은 원문과 비교하고 직접 고칠 수 있습니다"
        r.click("role=tab[name='추출값']", 1.5)
        r.click("button[aria-label='잔금 고치기']", 0.8)
        g.fill("input[aria-label='잔금 값']", "금 45,000,000원")
        r.hold(0.8)
        r.click(".f-edit .btn", 1.5)
        r.cap = "값을 고치면 금액 합계와 날짜 검사를 다시 합니다"
        r.click("role=tab[name='검토 결과']", 2.5)
        r.cap = "계약서 문장과 법령에서 근거를 찾아 답합니다"
        r.click("role=tab[name='질문']", 0.8)
        r.move("input[aria-label='질문']")
        g.click("input[aria-label='질문']")
        for ch in "보증금은 언제 돌려받나요?":
            g.keyboard.type(ch)
            r.frame()
        g.keyboard.press("Enter")
        r.hold(3.5)
        r.cap = "사기 여부나 안전성은 판정하지 않고 확인할 항목을 안내합니다"
        g.fill("input[aria-label='질문']", "이 계약 안전한가요?")
        g.keyboard.press("Enter")
        r.hold(3.5)
        r.cap = "계약서로 알 수 없는 내용은 직접 확인할 목록으로 정리합니다"
        r.click("role=tab[name='직접 확인']", 1)
        r.click(".checks input", 1.5)
        r.cap = "개인정보를 가린 보고서를 PDF로 받을 수 있습니다"
        r.click("text=보고서", 2.5)
        r.click("button[aria-label='닫기']", 0.5)
        r.cap = "처음 계약서와 수정본을 조항별로 비교합니다"
        r.click("nav a:has-text('비교')", 0.8)
        r.click("text=가상 문서로 비교해 보기", 0.2)
        t = time.time()
        while not g.locator(".changes").count() and time.time() - t < 120:
            r.frame()
            g.wait_for_timeout(500)
        g.locator(".changes").first.scroll_into_view_if_needed()
        r.hold(3.5)
        g.mouse.wheel(0, 330)
        r.hold(3)
        r.cap = "모델을 비교한 실제 측정값과 공식 자료 출처를 공개합니다"
        r.click("nav a:has-text('근거와 성능')", 3.5)
        r.p.stdin.close()
        r.p.wait()
        b.close()
        print(out, f"{r.n / r.fps:.0f}s", out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    {"shots": shots, "video": video}[sys.argv[1]]()
