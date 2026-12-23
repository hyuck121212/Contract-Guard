import { useEffect, useRef } from "react";
import { MapPin } from "lucide-react";
import type { Doc, Finding, Highlight, Status } from "../types";
import { Badge, STATUS, Sources, sure } from "../ui";

const GROUPS: { s: Status; title: string; empty?: string }[] = [
  {
    s: "needs_confirmation",
    title: "확인이 필요한 내용",
    empty:
      "검사한 항목에서 확인이 필요한 문구를 찾지 못했습니다. 계약이 안전하다는 뜻은 아니므로 아래 ‘직접 확인’ 목록도 살펴보세요.",
  },
  { s: "missing", title: "문서에서 찾지 못했거나 읽지 못한 내용" },
  { s: "external_required", title: "문서 밖에서 확인할 내용" },
  { s: "consistent", title: "문서 안에서 서로 맞는 내용" },
];
export const hl = (id: string, e: { page: number; boxes: Highlight["boxes"]; label: string }): Highlight => ({
  id,
  page: e.page,
  boxes: e.boxes,
  label: e.label,
});

function Card({
  f,
  n,
  open,
  onOpen,
  show,
}: {
  f: Finding;
  n?: number;
  open: boolean;
  onOpen: () => void;
  show: (h: Highlight) => void;
}) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    if (open && ref.current) {
      const r = ref.current.getBoundingClientRect();
      if (r.top < 60 || r.top > innerHeight - 160) ref.current.scrollIntoView({ block: "nearest" });
    }
  }, [open]);
  return (
    <article ref={ref} className={`card ${STATUS[f.status].cls}${open ? " open" : ""}`}>
      <button className="card-head" aria-expanded={open} onClick={onOpen}>
        {n && <em className="num">{n}</em>}
        <span>
          <b>{f.title}</b>
          {f.evidence[0] && <q>{f.evidence[0].quote}</q>}
        </span>
      </button>
      {open && (
        <div className="card-body">
          <div className="row">
            <Badge s={f.status} />
            {f.detected_by === "rule" && <span className="tag">규칙으로 찾음</span>}
            {f.detected_by === "model" && f.confidence != null && (
              <span className="tag">모델 확신도 {sure(f.confidence)}%</span>
            )}
          </div>
          <p>{f.explanation}</p>
          {f.evidence.map((e, i) => (
            <div className="quote" key={i}>
              <q>{e.quote}</q>
              <button className="link" onClick={() => show(hl(f.id, e))}>
                <MapPin size={14} aria-hidden />
                {e.label} · {e.page}쪽에서 보기
              </button>
            </div>
          ))}
          <dl>
            <dt>다음에 할 일</dt>
            <dd>{f.next_step}</dd>
            {f.question && (
              <>
                <dt>상대방에게 물어볼 말</dt>
                <dd>“{f.question}”</dd>
              </>
            )}
            {f.applies_when && (
              <>
                <dt>적용 조건</dt>
                <dd>{f.applies_when}</dd>
              </>
            )}
          </dl>
          <Sources items={f.sources} />
        </div>
      )}
    </article>
  );
}

export default function Findings({
  doc,
  numbers,
  open,
  setOpen,
  show,
}: {
  doc: Doc;
  numbers: Record<string, number>;
  open: string | null;
  setOpen: (id: string | null) => void;
  show: (h: Highlight | null) => void;
}) {
  const unread = doc.summary.unread_pages ?? [],
    none = unread.length > 0 && unread.length === doc.pages.length;
  return (
    <>
      {unread.length > 0 && (
        <p className="page-note" role="alert">
          {none
            ? "글자를 읽지 못해 이 문서는 검토하지 못했습니다."
            : `${unread.join(", ")}쪽은 글자를 거의 읽지 못해 검토에서 빠졌습니다.`}{" "}
          밝은 곳에서 종이 전체가 나오게 다시 촬영하거나 원본 PDF를 올려 주세요.
        </p>
      )}
      {GROUPS.map(({ s, title, empty }) => {
        if (none && s === "needs_confirmation") return null;
        const xs = doc.findings.filter((f) => f.status === s);
        if (!xs.length && !empty) return null;
        return (
          <section key={s} className="group">
            <h3>
              {title} <span>{xs.length}</span>
            </h3>
            {!xs.length && <p className="empty">{empty}</p>}
            {xs.map((f) => (
              <Card
                key={f.id}
                f={f}
                n={numbers[f.id]}
                open={open === f.id}
                onOpen={() => {
                  const o = open === f.id ? null : f.id;
                  setOpen(o);
                  show(o && f.evidence[0] ? hl(f.id, f.evidence[0]) : null);
                }}
                show={show}
              />
            ))}
          </section>
        );
      })}
    </>
  );
}
