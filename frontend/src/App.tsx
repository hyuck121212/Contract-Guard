import { useEffect, useRef, useState } from "react";
import { FileText, GitCompare, BookOpen, Archive } from "lucide-react";
import { DEMO } from "./api";
import Home from "./pages/Home";
import Upload from "./pages/Upload";
import Review from "./review/Review";
import Compare from "./pages/Compare";
import Info from "./pages/Info";
import SavedPage from "./pages/Saved";

const parse = () => location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
const NAV = [
  ["", "검토하기", FileText],
  ["compare", "비교", GitCompare],
  ["saved", "저장한 결과", Archive],
  ["info", "근거와 성능", BookOpen],
] as const;

export default function App() {
  const [route, setRoute] = useState(parse);
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    const f = () => {
      setRoute(parse());
      window.scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    };
    addEventListener("hashchange", f);
    return () => removeEventListener("hashchange", f);
  }, []);
  const [a = "", b = "", c = ""] = route;
  const cur = a === "upload" || a === "doc" ? "" : a;
  return (
    <>
      <a
        className="skip"
        href="#main"
        onClick={(e) => {
          e.preventDefault();
          main.current?.focus();
        }}
      >
        본문으로 건너뛰기
      </a>
      <header className="top">
        <a className="brand" href="#/">
          <img src={`${import.meta.env.BASE_URL}icon.svg`} alt="" width="30" height="30" />
          Contract Guard
        </a>
        <nav aria-label="주요 메뉴">
          {NAV.map(([k, t, I]) => (
            <a key={k} href={`#/${k}`} aria-current={cur === k ? "page" : undefined}>
              <I size={18} aria-hidden />
              {t}
            </a>
          ))}
        </nav>
      </header>
      {DEMO && (
        <p className="demo-bar" role="note">
          <b>정적 체험판</b> 미리 분석한 가상 문서만 보여 줍니다. 파일을 올리거나 실제 분석을 실행하지 않습니다.
        </p>
      )}
      <main id="main" ref={main} tabIndex={-1}>
        {(a === "" || (DEMO && a === "upload")) && <Home />}
        {a === "upload" && !DEMO && <Upload type={b} />}
        {a === "doc" && <Review key={b} id={b} />}
        {a === "compare" && <Compare a={b} b={c} />}
        {a === "saved" && <SavedPage />}
        {a === "info" && <Info />}
      </main>
      <footer>
        계약서 검토를 돕는 참고 도구이며 법률 자문이 아닙니다. 사기 여부, 안전성, 법적 효력을 판정하지 않습니다.
      </footer>
    </>
  );
}
