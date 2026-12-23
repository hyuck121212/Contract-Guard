import { useEffect, useState } from "react";
import { DEMO, api, go, opened, remember } from "../api";
import type { Comparison, Cross, Doc } from "../types";
import { Badge, ErrorBox } from "../ui";
import Upload from "./Upload";

const KIND = { changed: "바뀜", added: "추가됨", removed: "빠짐" };

async function wait(id: string, tick: (s: string) => void) {
  for (;;) {
    const d: Doc = await api.doc(id);
    if (d.state === "done") return;
    if (d.state === "failed") throw new Error(d.error ?? "문서를 읽지 못했습니다.");
    tick(`문서를 읽는 중입니다 (${d.progress[0]}/${d.progress[1]}쪽)`);
    await new Promise((r) => setTimeout(r, 700));
  }
}

export default function Compare({ a: a0, b: b0 }: { a: string; b: string }) {
  const [list, setList] = useState(opened);
  const [a, setA] = useState(a0),
    [b, setB] = useState(b0);
  const [mode, setMode] = useState<"version" | "cross">("version");
  const [add, setAdd] = useState<"a" | "b" | null>(null);
  const [state, setState] = useState(""),
    [err, setErr] = useState("");
  const [res, setRes] = useState<Comparison | null>(null),
    [cross, setCross] = useState<Cross | null>(null);
  useEffect(() => {
    setA(a0);
    setB(b0);
  }, [a0, b0]);
  const items = DEMO
    ? [
        { id: "lease", name: "전세·월세 계약서 (가상)" },
        { id: "lease_v2", name: "전세·월세 수정본 (가상)" },
      ]
    : list;
  const run = async (x = a, y = b, m = mode) => {
    setErr("");
    setRes(null);
    setCross(null);
    setState("비교하는 중입니다");
    try {
      await wait(x, setState);
      await wait(y, setState);
      m === "version" ? setRes(await api.compare(x, y)) : setCross(await api.cross(x, y));
    } catch (e: any) {
      setErr(e.message);
    }
    setState("");
  };
  const sample = async () => {
    setErr("");
    setState("가상 문서를 여는 중입니다");
    try {
      const x = await api.openSample("lease"),
        y = await api.openSample("lease_v2");
      remember({ id: y.id, name: "전세·월세 수정본 (가상)" });
      remember({ id: x.id, name: "전세·월세 계약서 (가상)" });
      setList(opened());
      setA(x.id);
      setB(y.id);
      setMode("version");
      await run(x.id, y.id, "version");
    } catch (e: any) {
      setErr(e.message);
      setState("");
    }
  };
  const pick = (which: "a" | "b", label: string, v: string, set: (s: string) => void) => (
    <div className="pick">
      <label>
        {label}
        <select
          value={v}
          onChange={(e) => {
            set(e.target.value);
            setRes(null);
            setCross(null);
          }}
        >
          <option value="">문서를 고르세요</option>
          {items.map((i) => (
            <option key={i.id} value={i.id}>
              {i.name}
            </option>
          ))}
        </select>
      </label>
      {!DEMO && (
        <button className="link" onClick={() => setAdd(add === which ? null : which)}>
          {add === which ? "올리기 닫기" : "새 파일 올리기"}
        </button>
      )}
      {add === which && (
        <Upload
          type=""
          onReady={(id) => {
            setList(opened());
            set(id);
            setAdd(null);
          }}
        />
      )}
    </div>
  );
  return (
    <div className="page compare">
      <h1>문서 비교</h1>
      {!DEMO && (
        <div className="switch always" role="group" aria-label="비교 방식">
          <button
            aria-pressed={mode === "version"}
            onClick={() => {
              setMode("version");
              setRes(null);
              setCross(null);
            }}
          >
            처음 계약서와 수정본
          </button>
          <button
            aria-pressed={mode === "cross"}
            onClick={() => {
              setMode("cross");
              setRes(null);
              setCross(null);
            }}
          >
            계약서와 등기사항증명서
          </button>
        </div>
      )}
      <p className="sub">
        {mode === "version"
          ? "두 버전을 조항별로 짝지어 바뀐 글자를 표시합니다. 띄어쓰기와 마침표 차이는 제외합니다."
          : "직접 발급한 등기사항증명서 등을 올리면 계약서의 임대인·매도인 이름과 주소가 있는지 찾아봅니다. 서류의 진위나 권리관계를 판정하지 않습니다."}
      </p>
      <div className="picks">
        {pick("a", mode === "version" ? "처음 계약서" : "계약서", a, setA)}
        {pick("b", mode === "version" ? "수정본" : "보조 서류", b, setB)}
      </div>
      <div className="row">
        <button className="btn" disabled={!a || !b || a === b || !!state} onClick={() => run()}>
          비교하기
        </button>
        <button className="btn ghost" disabled={!!state} onClick={sample}>
          가상 문서로 비교해 보기
        </button>
      </div>
      {a && a === b && <p className="f-why">서로 다른 문서를 골라 주세요.</p>}
      <p role="status">{state && `${state}…`}</p>
      {err && <ErrorBox>{err}</ErrorBox>}
      {res && (
        <>
          {res.warnings.map((w) => (
            <p className="page-note" key={w}>
              {w}
            </p>
          ))}
          <h2>
            핵심 값의 차이 <span className="count">{res.fields.length}</span>
          </h2>
          {res.fields.length ? (
            <div className="table">
              <table>
                <thead>
                  <tr>
                    <th scope="col">항목</th>
                    <th scope="col">처음 계약서</th>
                    <th scope="col">수정본</th>
                  </tr>
                </thead>
                <tbody>
                  {res.fields.map((f) => (
                    <tr key={f.key}>
                      <th scope="row">{f.label}</th>
                      <td>{f.before ?? <span className="muted">찾지 못함</span>}</td>
                      <td>{f.after ?? <span className="muted">찾지 못함</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="empty">추출한 금액, 날짜, 당사자는 같습니다.</p>
          )}
          <h2>
            문장별 차이 <span className="count">{res.changes.length}</span>
          </h2>
          {!res.changes.length && <p className="empty">바뀐 문장을 찾지 못했습니다.</p>}
          <ol className="changes">
            {res.changes.map((c, i) => (
              <li key={i} className={c.kind}>
                <div className="row">
                  <b>{KIND[c.kind]}</b>
                  {c.numbers_changed && <span className="tag strong">숫자 변경</span>}
                  <small>
                    {[c.before && `처음 ${c.before.page}쪽`, c.after && `수정본 ${c.after.page}쪽`]
                      .filter(Boolean)
                      .join(" → ")}
                  </small>
                </div>
                <p>
                  {c.diff.map(([op, t], k) =>
                    op === "=" ? (
                      <span key={k}>{t}</span>
                    ) : op === "-" ? (
                      <del key={k}>{t}</del>
                    ) : (
                      <ins key={k}>{t}</ins>
                    ),
                  )}
                </p>
              </li>
            ))}
          </ol>
          <div className="row">
            <button className="link" onClick={() => go(`/doc/${a}`)}>
              처음 계약서 검토 보기
            </button>
            <button className="link" onClick={() => go(`/doc/${b}`)}>
              수정본 검토 보기
            </button>
          </div>
        </>
      )}
      {cross && (
        <>
          {cross.warnings.map((w) => (
            <p className="page-note" key={w}>
              {w}
            </p>
          ))}
          <ul className="cross">
            {cross.checks.map((c) => (
              <li key={c.id}>
                <Badge s={c.status} />
                <b>{c.title}</b>
                <p>{c.explanation}</p>
                {c.evidence.map((e, i) => (
                  <div className="quote" key={i}>
                    <q>{e.quote}</q>
                    <small>
                      {e.label} · {e.page}쪽
                    </small>
                  </div>
                ))}
                <p className="sub">{c.next_step}</p>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
