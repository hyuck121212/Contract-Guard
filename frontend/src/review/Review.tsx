import { useCallback, useEffect, useMemo, useState } from "react";
import { Download, GitCompare, Save, Trash2 } from "lucide-react";
import { DEMO, api, forget, go } from "../api";
import type { Doc, Highlight, TypeItem } from "../types";
import { Dialog, ErrorBox, sure } from "../ui";
import Viewer from "./Viewer";
import Findings, { hl } from "./Findings";
import Fields from "./Fields";
import Lines from "./Lines";
import Ask, { type Turn } from "./Ask";
import Checklist from "./Checklist";

const TABS = [
  ["findings", "검토 결과"],
  ["fields", "추출값"],
  ["ask", "질문"],
  ["check", "직접 확인"],
  ["lines", "읽은 글자"],
] as const;
type Tab = (typeof TABS)[number][0];

function Report({ doc, close }: { doc: Doc; close: () => void }) {
  const [mask, setMask] = useState(true);
  const [inc, setInc] = useState(["fields", "findings", "checklist"]);
  const [name, setName] = useState("");
  const [msg, setMsg] = useState(""),
    [err, setErr] = useState("");
  const opt = [
    ["fields", "추출한 내용"],
    ["findings", "검토 결과와 근거"],
    ["checklist", "직접 확인할 항목"],
  ];
  return (
    <Dialog title="보고서와 저장" onClose={close}>
      {!DEMO && (
        <fieldset>
          <legend>보고서에 넣을 내용</legend>
          {opt.map(([k, t]) => (
            <label className="check" key={k}>
              <input
                type="checkbox"
                checked={inc.includes(k)}
                onChange={(e) => setInc(e.target.checked ? [...inc, k] : inc.filter((x) => x !== k))}
              />
              {t}
            </label>
          ))}
        </fieldset>
      )}
      <label className="check">
        <input type="checkbox" checked={mask} disabled={DEMO} onChange={(e) => setMask(e.target.checked)} />
        이름, 전화번호, 주민등록번호, 계좌번호, 동·호수 가리기
      </label>
      {!mask && <p className="page-note">개인정보가 그대로 들어갑니다. 다른 사람에게 보내기 전에 내용을 확인하세요.</p>}
      <div className="row">
        <a
          className={`btn${inc.length ? "" : " off"}`}
          href={api.reportUrl(doc.id, "pdf", mask, inc)}
          download="계약서-검토-보고서.pdf"
        >
          <Download size={18} aria-hidden />
          PDF 받기
        </a>
        <a
          className={`btn ghost${inc.length ? "" : " off"}`}
          href={api.reportUrl(doc.id, "json", mask, inc)}
          download="계약서-검토-보고서.json"
        >
          JSON 받기
        </a>
      </div>
      {!DEMO && (
        <form
          className="save"
          onSubmit={async (e) => {
            e.preventDefault();
            setErr("");
            try {
              await api.save(doc.id, name.trim(), mask);
              setMsg("이 컴퓨터에 저장했습니다. ‘저장한 결과’에서 볼 수 있습니다.");
            } catch (x: any) {
              setErr(x.message);
            }
          }}
        >
          <h3>이 컴퓨터에 저장</h3>
          <p className="sub">
            기본으로는 아무것도 저장하지 않습니다. 저장해도 계약서 사진은 남기지 않고 검토 결과만 보관합니다.
          </p>
          <div className="row">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="저장할 이름"
              aria-label="저장할 이름"
              maxLength={60}
            />
            <button className="btn ghost" disabled={!name.trim()}>
              <Save size={18} aria-hidden />
              저장
            </button>
          </div>
        </form>
      )}
      <p role="status">{msg}</p>
      {err && <ErrorBox>{err}</ErrorBox>}
    </Dialog>
  );
}

export default function Review({ id }: { id: string }) {
  const [doc, setDoc] = useState<Doc | null>(null);
  const [types, setTypes] = useState<TypeItem[]>([]);
  const [err, setErr] = useState("");
  const [tab, setTab] = useState<Tab>("findings");
  const [side, setSide] = useState<"panel" | "doc">("panel");
  const [active, setActive] = useState<Highlight | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const [report, setReport] = useState(false),
    [del, setDel] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);

  const poll = useCallback(async () => {
    try {
      const d = await api.doc(id);
      setDoc(d);
      setErr("");
      return d.state === "running";
    } catch (e: any) {
      setErr(e.message);
      if (e.status === 404) forget(id);
      return false;
    }
  }, [id]);
  useEffect(() => {
    let stop = false,
      t = 0;
    const loop = async () => {
      if ((await poll()) && !stop) t = window.setTimeout(loop, 700);
    };
    loop();
    api
      .types()
      .then(setTypes)
      .catch(() => {});
    return () => {
      stop = true;
      clearTimeout(t);
    };
  }, [poll]);

  const { marks, numbers } = useMemo(() => {
    const fs = (doc?.findings ?? []).filter((f) => f.status === "needs_confirmation");
    const numbers: Record<string, number> = {};
    fs.forEach((f, i) => {
      numbers[f.id] = i + 1;
    });
    return {
      numbers,
      marks: fs
        .filter((f) => f.evidence[0]?.boxes.length)
        .map((f) => ({ ...hl(f.id, f.evidence[0]), label: f.title, n: numbers[f.id] })),
    };
  }, [doc]);
  const show = (h: Highlight | null, jump = true) => {
    setActive(h);
    if (h && jump && matchMedia("(max-width: 899px)").matches) setSide("doc");
  };
  const patch = async (body: any) => {
    setBusy(true);
    setErr("");
    try {
      setDoc(await api.patch(id, body));
      if (body.order || body.rotate) {
        setVersion((v) => v + 1);
        setActive(null);
      }
      return true;
    } catch (e: any) {
      setErr(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  if (!doc || doc.state !== "done") {
    const [a, n] = doc?.progress ?? [0, 1];
    return (
      <div className="page wait">
        {err || doc?.state === "failed" ? (
          <>
            <h1>문서를 열지 못했습니다</h1>
            <ErrorBox>{err || doc?.error}</ErrorBox>
            <a className="btn" href="#/">
              처음으로
            </a>
          </>
        ) : (
          <>
            <h1>계약서를 읽고 있습니다</h1>
            <progress max={n} value={a} aria-label="분석 진행" />
            <p role="status">
              {n > 1 ? `${n}쪽 중 ${Math.min(a + 1, n)}쪽을 읽는 중입니다.` : "글자를 읽고 조항을 나누는 중입니다."}
            </p>
            <p className="sub">한 쪽에 보통 몇 초가 걸립니다. 이 작업은 모두 이 컴퓨터에서 처리합니다.</p>
          </>
        )}
      </div>
    );
  }
  const s = doc.summary,
    label = (k: string) => types.find((t) => t.key === k)?.label ?? k;
  return (
    <div className={`work show-${side}`}>
      <div className="work-head">
        <div>
          <h1>
            {doc.title ?? doc.files[0]}
            {!doc.title && doc.files.length > 1 && ` 외 ${doc.files.length - 1}개`}
            {doc.synthetic && <span className="tag">가상 문서</span>}
          </h1>
          <label className="type-pick">
            계약 유형
            <select
              value={doc.type_confirmed ? doc.type : ""}
              disabled={busy || DEMO}
              onChange={(e) => patch({ type: e.target.value })}
            >
              <option value="">
                자동: {label(doc.auto_type)}
                {doc.auto_confidence > 0 && ` (확신도 ${sure(doc.auto_confidence)}%)`}
              </option>
              {types.map((t) => (
                <option key={t.key} value={t.key}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="row">
          <a className="btn ghost" href={`#/compare/${doc.id}`}>
            <GitCompare size={17} aria-hidden />
            비교
          </a>
          <button className="btn ghost" onClick={() => setReport(true)}>
            <Download size={17} aria-hidden />
            보고서
          </button>
          {!DEMO && (
            <button className="btn ghost" onClick={() => setDel(true)}>
              <Trash2 size={17} aria-hidden />
              삭제
            </button>
          )}
        </div>
      </div>
      <dl className="stats">
        <div className="warn">
          <dt>확인 필요</dt>
          <dd>{s.needs_confirmation}</dd>
        </div>
        <div className="gray">
          <dt>정보 부족</dt>
          <dd>{s.missing}</dd>
        </div>
        <div className="teal">
          <dt>문서 내 일치</dt>
          <dd>{s.consistent}</dd>
        </div>
        <div>
          <dt>검사한 항목</dt>
          <dd>{s.checks_run}</dd>
        </div>
      </dl>
      {err && <ErrorBox>{err}</ErrorBox>}
      <div className="switch" role="group" aria-label="보기 전환">
        <button aria-pressed={side === "panel"} onClick={() => setSide("panel")}>
          검토 내용
        </button>
        <button aria-pressed={side === "doc"} onClick={() => setSide("doc")}>
          계약서 원본
        </button>
      </div>
      <div className="split">
        <Viewer
          doc={doc}
          version={version}
          marks={marks}
          active={active}
          busy={busy}
          onPages={patch}
          onMark={(m) => {
            setTab("findings");
            setOpen(m);
            setSide("panel");
            const f = doc.findings.find((x) => x.id === m)!;
            setActive(hl(m, f.evidence[0]));
          }}
        />
        <section className="panel" aria-label="검토 내용">
          <div
            role="tablist"
            aria-label="검토 내용"
            onKeyDown={(e) => {
              const i = TABS.findIndex(([k]) => k === tab),
                d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
              if (d) {
                const k = TABS[(i + d + TABS.length) % TABS.length][0];
                setTab(k);
                document.getElementById(`tab-${k}`)?.focus();
              }
            }}
          >
            {TABS.map(([k, t]) => (
              <button
                key={k}
                id={`tab-${k}`}
                role="tab"
                aria-selected={tab === k}
                aria-controls="tabpanel"
                tabIndex={tab === k ? 0 : -1}
                onClick={() => setTab(k)}
              >
                {t}
              </button>
            ))}
          </div>
          <div id="tabpanel" role="tabpanel" aria-labelledby={`tab-${tab}`} aria-busy={busy}>
            {tab === "findings" && (
              <Findings
                doc={doc}
                numbers={numbers}
                open={open}
                setOpen={setOpen}
                show={(h) => show(h, h?.id === open)}
              />
            )}
            {tab === "fields" && (
              <Fields doc={doc} busy={busy} show={show} save={(k, v) => patch({ fields: { [k]: v } })} />
            )}
            {tab === "ask" && (
              <Ask
                id={doc.id}
                type={doc.type}
                first={doc.demo_questions}
                turns={turns}
                setTurns={setTurns}
                show={show}
              />
            )}
            {tab === "check" && (
              <Checklist
                doc={doc}
                toggle={(k, v) =>
                  DEMO
                    ? setDoc({ ...doc, checklist: doc.checklist.map((c) => (c.id === k ? { ...c, done: v } : c)) })
                    : patch({ checklist: { [k]: v } })
                }
              />
            )}
            {tab === "lines" && (
              <Lines doc={doc} busy={busy} show={show} save={(k, v) => patch({ lines: { [k]: v } })} />
            )}
          </div>
        </section>
      </div>
      {report && <Report doc={doc} close={() => setReport(false)} />}
      {del && (
        <Dialog title="이 문서를 지울까요?" onClose={() => setDel(false)}>
          <p>올린 계약서와 분석 결과를 메모리에서 지웁니다. 되돌릴 수 없습니다.</p>
          <div className="row">
            <button
              className="btn danger"
              onClick={async () => {
                await api.remove(doc.id).catch(() => {});
                forget(doc.id);
                go("/");
              }}
            >
              지우기
            </button>
            <button className="btn ghost" onClick={() => setDel(false)}>
              취소
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
