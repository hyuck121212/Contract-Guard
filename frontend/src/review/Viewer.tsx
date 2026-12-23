import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, EyeOff, Eye, RotateCw, Trash2, ZoomIn, ZoomOut } from "lucide-react";
import { DEMO, api } from "../api";
import type { Box, Doc, Highlight, Line } from "../types";

type Props = {
  doc: Doc;
  version: number;
  marks: (Highlight & { n: number })[];
  active: Highlight | null;
  onMark: (id: string) => void;
  onPages: (p: { order?: number[]; rotate?: Record<number, number> }) => void;
  busy: boolean;
};
const ZOOM = [100, 140, 190, 250];
const pct = (v: number) => `${v * 100}%`;
/** 번호가 본문을 가리지 않게 그 줄의 왼쪽 끝으로 옮긴다. */
const edge = (lines: Line[], page: number, b: Box) => {
  const y = b.y + b.h / 2;
  const xs = lines
    .filter((l) => l.page === page)
    .flatMap((l) => l.boxes)
    .filter((q) => q.y <= y && y <= q.y + q.h && q.x <= b.x);
  return pct(1 + (b.x - Math.min(b.x, ...xs.map((q) => q.x))) / b.w);
};

export default function Viewer({ doc, version, marks, active, onMark, onPages, busy }: Props) {
  const [z, setZ] = useState(0);
  const [mask, setMask] = useState(false);
  const act = useRef<HTMLSpanElement>(null),
    scroll = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = act.current,
      s = scroll.current;
    if (!el || !s) return;
    const a = el.getBoundingClientRect(),
      b = s.getBoundingClientRect();
    const smooth = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
    if (s.scrollHeight > s.clientHeight + 4)
      s.scrollBy({ top: a.top - b.top - s.clientHeight / 3, left: a.left - b.left - 40, behavior: smooth });
    else el.scrollIntoView({ block: "center", behavior: smooth });
  }, [active, z]);
  const order = doc.pages.map((_, i) => i);
  const swap = (i: number, d: number) => {
    const o = [...order];
    [o[i], o[i + d]] = [o[i + d], o[i]];
    onPages({ order: o });
  };
  return (
    <section className="viewer" aria-label="계약서 원본">
      <div className="viewer-bar">
        <span>{doc.pages.length}쪽</span>
        <button onClick={() => setMask(!mask)} aria-pressed={mask}>
          {mask ? <EyeOff size={16} aria-hidden /> : <Eye size={16} aria-hidden />}개인정보 {mask ? "가림" : "보임"}
        </button>
        <span className="row tight">
          <button className="icon" onClick={() => setZ(z - 1)} disabled={z === 0} aria-label="축소">
            <ZoomOut size={18} />
          </button>
          <output>{ZOOM[z]}%</output>
          <button className="icon" onClick={() => setZ(z + 1)} disabled={z === ZOOM.length - 1} aria-label="확대">
            <ZoomIn size={18} />
          </button>
        </span>
      </div>
      <div className="pages" ref={scroll} tabIndex={0} aria-label="문서 쪽 보기">
        {doc.pages.map((p, i) => (
          <figure key={`${p.page}-${version}`} style={{ width: `${ZOOM[z]}%` }}>
            <figcaption>
              <span>
                {p.page}쪽 ·{" "}
                {p.source === "text_layer" ? "PDF 글자 사용" : `판독 신뢰도 ${Math.round(p.quality.mean_conf * 100)}%`}
              </span>
              {!DEMO && (
                <span className="row tight">
                  {doc.pages.length > 1 && (
                    <>
                      <button
                        className="icon"
                        disabled={busy || i === 0}
                        onClick={() => swap(i, -1)}
                        aria-label={`${p.page}쪽 앞으로`}
                      >
                        <ArrowUp size={16} />
                      </button>
                      <button
                        className="icon"
                        disabled={busy || i === order.length - 1}
                        onClick={() => swap(i, 1)}
                        aria-label={`${p.page}쪽 뒤로`}
                      >
                        <ArrowDown size={16} />
                      </button>
                    </>
                  )}
                  <button
                    className="icon"
                    disabled={busy}
                    onClick={() => onPages({ rotate: { [i]: 90 } })}
                    aria-label={`${p.page}쪽 오른쪽으로 돌리기`}
                  >
                    <RotateCw size={16} />
                  </button>
                  {doc.pages.length > 1 && (
                    <button
                      className="icon"
                      disabled={busy}
                      onClick={() => onPages({ order: order.filter((x) => x !== i) })}
                      aria-label={`${p.page}쪽 빼기`}
                    >
                      <Trash2 size={16} />
                    </button>
                  )}
                </span>
              )}
            </figcaption>
            {(p.quality.warnings.length > 0 || p.quality.note) && (
              <p className="page-note">{[p.quality.note, ...p.quality.warnings].filter(Boolean).join(" ")}</p>
            )}
            <div className="sheet" style={{ aspectRatio: `${p.width}/${p.height}` }}>
              <img src={api.pageUrl(doc.id, p.page, version)} alt={`${p.page}쪽 원본`} draggable={false} />
              {marks
                .filter((m) => m.page === p.page)
                .map((m) =>
                  m.boxes.map((b, k) => (
                    <button
                      key={`${m.id}-${k}`}
                      className={`mark${active?.id === m.id ? " on" : ""}`}
                      style={{ left: pct(b.x), top: pct(b.y), width: pct(b.w), height: pct(b.h) }}
                      onClick={() => onMark(m.id)}
                      tabIndex={k ? -1 : 0}
                      aria-label={`확인 필요 ${m.n}: ${m.label}`}
                    >
                      {k === 0 && <em style={{ right: edge(doc.lines, p.page, b) }}>{m.n}</em>}
                    </button>
                  )),
                )}
              {active?.page === p.page &&
                active.boxes.map((b, k) => (
                  <span
                    key={k}
                    ref={k === 0 ? act : undefined}
                    className="focus"
                    style={{ left: pct(b.x), top: pct(b.y), width: pct(b.w), height: pct(b.h) }}
                  />
                ))}
              {mask &&
                doc.pii
                  .filter((x) => x.page === p.page)
                  .flatMap((x) => x.boxes)
                  .map((b, k) => (
                    <span
                      key={k}
                      className="redact"
                      style={{ left: pct(b.x - 0.004), top: pct(b.y), width: pct(b.w + 0.008), height: pct(b.h) }}
                    />
                  ))}
            </div>
          </figure>
        ))}
      </div>
    </section>
  );
}
