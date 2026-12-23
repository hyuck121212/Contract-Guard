import { useState } from "react";
import { DEMO } from "../api";
import type { Doc, Highlight, Line } from "../types";

const why = (l: Line) =>
  [
    l.digit_conflict && "숫자를 다시 확인하세요",
    l.conf < 0.85 && !l.edited && "흐리게 읽힌 줄",
    l.separator_fixed && !l.edited && "금액 구분 기호 보정",
    l.edited && "직접 수정",
  ]
    .filter(Boolean)
    .join(" · ");

export default function Lines({
  doc,
  save,
  show,
  busy,
}: {
  doc: Doc;
  save: (id: number, t: string) => Promise<boolean>;
  show: (h: Highlight) => void;
  busy: boolean;
}) {
  const [low, setLow] = useState(false);
  const [edit, setEdit] = useState<number | null>(null);
  const [v, setV] = useState("");
  const xs = doc.lines.filter((l) => !low || l.digit_conflict || (l.conf < 0.85 && !l.edited));
  return (
    <>
      <p className="sub">문서에서 읽은 글자입니다. 줄을 누르면 원본 위치가 표시됩니다.</p>
      <label className="check">
        <input type="checkbox" checked={low} onChange={(e) => setLow(e.target.checked)} />
        확인이 필요한 줄만 보기
      </label>
      {!xs.length && <p className="empty">해당하는 줄이 없습니다.</p>}
      <ol className="lines">
        {xs.map((l) => (
          <li key={l.id} className={why(l) && !l.edited ? "need" : ""}>
            {edit === l.id ? (
              <form
                className="f-edit"
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (await save(l.id, v)) setEdit(null);
                }}
              >
                <input
                  autoFocus
                  value={v}
                  onChange={(e) => setV(e.target.value)}
                  aria-label="줄 내용"
                  maxLength={500}
                />
                <button className="btn small" disabled={busy}>
                  적용
                </button>
                <button type="button" className="btn small ghost" onClick={() => setEdit(null)}>
                  취소
                </button>
              </form>
            ) : (
              <div className="f-val">
                <button
                  className="line-text"
                  onClick={() => show({ id: `line-${l.id}`, page: l.page, boxes: l.boxes, label: l.text })}
                >
                  {l.text}
                </button>
                {!DEMO && (
                  <button
                    className="link"
                    onClick={() => {
                      setEdit(l.id);
                      setV(l.text);
                    }}
                    aria-label={`${l.text} 고치기`}
                  >
                    고치기
                  </button>
                )}
              </div>
            )}
            {why(l) && <small>{why(l)}</small>}
          </li>
        ))}
      </ol>
    </>
  );
}
