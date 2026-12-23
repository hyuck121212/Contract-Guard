import { useEffect, useRef, useState } from "react";
import { MapPin, Send } from "lucide-react";
import { DEMO, api } from "../api";
import type { Answer, Highlight } from "../types";
import { ErrorBox, Sources } from "../ui";

export type Turn = { q: string; a?: Answer; err?: string };
const KIND: Record<string, string> = {
  limited: "판정하지 않는 질문",
  law_only: "문서에서 찾지 못함",
  not_found: "답변 보류",
  refused: "답변하지 않음",
};
const FIRST: Record<string, string[]> = {
  lease: ["보증금은 언제 돌려받나요?", "수리비는 누가 내나요?", "이 계약 안전한가요?"],
  sale: ["잔금은 얼마인가요?", "계약을 해제하면 계약금은 어떻게 되나요?"],
  labor: ["휴게시간은 얼마나 되나요?", "퇴사하면 위약금이 있나요?"],
  service: ["저작권은 누구에게 있나요?", "대금은 언제 받나요?"],
  consumer: ["환불받을 수 있나요?", "자동 결제되나요?"],
  goods: ["하자가 있으면 어떻게 하나요?"],
  loan: ["이자율은 얼마인가요?", "언제까지 갚아야 하나요?"],
  other: ["계약 기간은 언제까지인가요?"],
};

export default function Ask({
  id,
  type,
  first,
  turns,
  setTurns,
  show,
}: {
  id: string;
  type: string;
  first?: string[];
  turns: Turn[];
  setTurns: (f: (t: Turn[]) => Turn[]) => void;
  show: (h: Highlight) => void;
}) {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (turns.length) end.current?.scrollIntoView({ block: "nearest" });
  }, [turns]);
  const ask = async (text: string) => {
    text = text.trim();
    if (!text || busy) return;
    setQ("");
    setBusy(true);
    setTurns((t) => [...t, { q: text }]);
    const put = (x: Partial<Turn>) => setTurns((t) => t.map((y, i) => (i === t.length - 1 ? { ...y, ...x } : y)));
    try {
      put({ a: await api.ask(id, text) });
    } catch (e: any) {
      put({ err: e.message });
    }
    setBusy(false);
  };
  const sug = turns.at(-1)?.a?.suggestions ?? first ?? FIRST[type] ?? FIRST.other;
  return (
    <div className="ask">
      <p className="sub">올린 계약서의 문장과 보관 중인 법령에서 답을 찾습니다. 근거가 없으면 답하지 않습니다.</p>
      <div className="turns" aria-live="polite">
        {turns.map((t, i) => (
          <div key={i} className="turn">
            <p className="q">{t.q}</p>
            {!t.a && !t.err && <p className="muted">찾는 중…</p>}
            {t.err && <ErrorBox>{t.err}</ErrorBox>}
            {t.a && (
              <div className="a">
                {KIND[t.a.kind] && <span className="tag">{KIND[t.a.kind]}</span>}
                <p>{t.a.answer}</p>
                {t.a.citations.map((c, k) => (
                  <div className="quote" key={k}>
                    <q>{c.quote}</q>
                    <button
                      className="link"
                      onClick={() => show({ id: `ask-${i}-${k}`, page: c.page, boxes: c.boxes, label: c.label })}
                    >
                      <MapPin size={14} aria-hidden />
                      {c.label} · {c.page}쪽에서 보기
                    </button>
                  </div>
                ))}
                <Sources items={t.a.sources} />
                {t.a.notice && <p className="meta">{t.a.notice}</p>}
              </div>
            )}
          </div>
        ))}
        <div ref={end} />
      </div>
      <div className="chips">
        {sug.map((s) => (
          <button key={s} onClick={() => ask(s)} disabled={busy}>
            {s}
          </button>
        ))}
      </div>
      {!DEMO && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(q);
          }}
        >
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            maxLength={300}
            placeholder="계약 내용을 물어보세요"
            aria-label="질문"
          />
          <button className="btn" disabled={busy || !q.trim()} aria-label="질문 보내기">
            <Send size={18} />
          </button>
        </form>
      )}
    </div>
  );
}
