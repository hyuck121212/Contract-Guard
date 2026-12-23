import { useState } from "react";
import { MapPin, Pencil } from "lucide-react";
import { DEMO } from "../api";
import type { Doc, Field, Highlight } from "../types";

const won = (f: Field) =>
  typeof f.value === "number" && /원|₩/.test(f.raw) ? `${f.value.toLocaleString("ko-KR")}원` : null;

function Row({
  k,
  label,
  f,
  save,
  show,
  busy,
}: {
  k: string;
  label: string;
  f?: Field;
  save: (k: string, v: string | null) => Promise<boolean>;
  show: (h: Highlight) => void;
  busy: boolean;
}) {
  const [edit, setEdit] = useState(false);
  const [v, setV] = useState("");
  const n = f && won(f);
  return (
    <li className={f ? (f.status === "needs_confirmation" ? "need" : "") : "none"}>
      <div className="f-head">
        <span>{label}</span>
        {f?.edited && <i className="tag">직접 수정</i>}
      </div>
      {edit ? (
        <form
          className="f-edit"
          onSubmit={async (e) => {
            e.preventDefault();
            if (await save(k, v.trim() || null)) setEdit(false);
          }}
        >
          <input
            autoFocus
            value={v}
            onChange={(e) => setV(e.target.value)}
            aria-label={`${label} 값`}
            maxLength={200}
            placeholder="문서에 적힌 그대로 입력"
          />
          <button className="btn small" disabled={busy}>
            적용
          </button>
          <button type="button" className="btn small ghost" onClick={() => setEdit(false)}>
            취소
          </button>
        </form>
      ) : (
        <div className="f-val">
          <p>
            {f ? (
              <>
                {f.raw}
                {n && f.raw.replace(/\s|^금/g, "") !== n && <small>{n}</small>}
              </>
            ) : (
              <span className="muted">찾지 못함</span>
            )}
          </p>
          <span className="row tight">
            {f && f.boxes.length > 0 && (
              <button
                className="icon"
                onClick={() => show({ id: `field-${k}`, page: f.page, boxes: f.boxes, label })}
                aria-label={`${label} 원문 위치 보기`}
              >
                <MapPin size={17} />
              </button>
            )}
            {!DEMO && (
              <button
                className="icon"
                onClick={() => {
                  setV(f?.raw ?? "");
                  setEdit(true);
                }}
                aria-label={`${label} 고치기`}
              >
                <Pencil size={16} />
              </button>
            )}
          </span>
        </div>
      )}
      {f?.mismatch && <p className="f-why">한글 금액과 숫자 금액이 다릅니다.</p>}
      {f?.review.map((r) => (
        <p className="f-why" key={r}>
          {r}
        </p>
      ))}
    </li>
  );
}

export default function Fields({
  doc,
  save,
  show,
  busy,
}: {
  doc: Doc;
  save: (k: string, v: string | null) => Promise<boolean>;
  show: (h: Highlight) => void;
  busy: boolean;
}) {
  const have = new Set(doc.fields.map((f) => f.key));
  const lost = doc.expected_fields.filter((f) => !have.has(f.key));
  return (
    <>
      <p className="sub">원문과 다르게 읽힌 값은 고칠 수 있습니다. 고치면 금액·날짜 검사를 다시 합니다.</p>
      <ul className="fields">
        {doc.fields.map((f) => (
          <Row key={f.key} k={f.key} label={f.label} f={f} {...{ save, show, busy }} />
        ))}
        {lost.map((f) => (
          <Row key={f.key} k={f.key} label={f.label} {...{ save, show, busy }} />
        ))}
      </ul>
    </>
  );
}
