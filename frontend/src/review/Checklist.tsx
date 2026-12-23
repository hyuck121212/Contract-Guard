import { ExternalLink } from "lucide-react";
import type { Doc } from "../types";
import { Sources } from "../ui";

export default function Checklist({ doc, toggle }: { doc: Doc; toggle: (id: string, v: boolean) => void }) {
  const qs = doc.findings.filter((f) => f.status === "needs_confirmation" && f.question);
  const n = doc.checklist.filter((c) => c.done).length;
  return (
    <>
      <p className="sub">계약서만으로 알 수 없는 내용입니다. 기관 누리집에서 직접 확인한 뒤 표시하세요.</p>
      <p className="progress-text">
        {doc.checklist.length}개 중 {n}개 확인
      </p>
      <ul className="checks">
        {doc.checklist.map((c) => (
          <li key={c.id}>
            <label className="check">
              <input type="checkbox" checked={c.done} onChange={(e) => toggle(c.id, e.target.checked)} />
              <span>{c.text}</span>
            </label>
            {c.link && (
              <a href={c.link.url} target="_blank" rel="noreferrer">
                {c.link.name}
                <ExternalLink size={13} aria-hidden />
              </a>
            )}
            <Sources items={c.sources} />
          </li>
        ))}
      </ul>
      {qs.length > 0 && (
        <section className="group">
          <h3>
            계약 전에 물어볼 질문 <span>{qs.length}</span>
          </h3>
          <ul className="questions">
            {qs.map((f) => (
              <li key={f.id}>
                {f.question}
                <small>{f.title}</small>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
